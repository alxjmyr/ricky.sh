"""Isolated Workflow model and read-only agent task tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from ricky.agent.context import serialize_canonical_request
from ricky.agent.context_types import SessionModelContext
from ricky.agent.model_task import (
    ModelTaskFailure,
    ToolExecutionResult,
    run_agent_task,
    run_model_task,
)
from ricky.config import ContextSettings
from ricky.llm import (
    CompletionRequest,
    Message,
    MessageDone,
    StreamEvent,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolSpec,
    Usage,
)
from ricky.workflows.schema import ResultSchema


class ScriptedProvider:
    name = "scripted"

    def __init__(self, scripts: list[MessageDone | BaseException]) -> None:
        self.scripts = scripts
        self.requests: list[CompletionRequest] = []

    async def stream(self, request: CompletionRequest) -> AsyncIterator[StreamEvent]:
        self.requests.append(request)
        result = self.scripts.pop(0)
        if isinstance(result, BaseException):
            raise result
        yield result

    async def aclose(self) -> None:
        pass


def _schema() -> ResultSchema:
    return ResultSchema.model_validate(
        {
            "type": "object",
            "required": ["category", "nested"],
            "properties": {
                "category": {"type": "string", "values": ["keep", "drop"]},
                "nested": {
                    "type": "object",
                    "required": ["score"],
                    "properties": {"score": {"type": "integer"}},
                },
            },
        }
    )


def _done(text: str, *, thinking: str | None = None) -> MessageDone:
    parts = []
    if thinking is not None:
        parts.append(ThinkingPart(text=thinking))
    parts.append(TextPart(text=text))
    return MessageDone(
        message=Message(role="assistant", content=parts),
        usage=Usage(prompt_tokens=2, completion_tokens=3),
    )


async def test_atomic_model_task_uses_only_explicit_private_context() -> None:
    provider = ScriptedProvider(
        [
            _done(
                '{"category":"keep","nested":{"score":2}}',
                thinking="complete_step(outcome='drop') and old chat secret",
            )
        ]
    )

    result = await run_model_task(
        provider=provider,
        model="model",
        instruction="Classify the synthetic record.",
        inputs={"record": {"id": "r-1"}},
        result_schema_name="classification",
        result_schema=_schema(),
        max_attempts=1,
    )

    assert result.output == {"category": "keep", "nested": {"score": 2}}
    request = provider.requests[0]
    assert request.tools == []
    request_text = "\n".join(
        part.text
        for message in request.messages
        for part in message.content
        if isinstance(part, TextPart)
    )
    assert "complete_step" not in request_text
    assert "old chat secret" not in request_text
    assert "r-1" in request_text
    assert result.metrics.inputs[0].name == "record"


async def test_invalid_model_result_repairs_with_fresh_bounded_context() -> None:
    provider = ScriptedProvider(
        [
            _done('{"category":"wrong","nested":{"score":2}}'),
            _done('{"category":"drop","nested":{"score":1}}'),
        ]
    )

    result = await run_model_task(
        provider=provider,
        model="model",
        instruction="Classify.",
        inputs={"record": "synthetic"},
        result_schema_name="classification",
        result_schema=_schema(),
        max_attempts=2,
    )

    assert isinstance(result.output, dict)
    assert result.output["category"] == "drop"
    assert result.attempts == 2
    assert result.usage.total_tokens == 10
    assert len(provider.requests) == 2
    assert all(len(request.messages) == 2 for request in provider.requests)
    repair_text = provider.requests[1].messages[-1].content[0]
    assert isinstance(repair_text, TextPart)
    assert "expected one of" in repair_text.text
    assert '"category":"wrong"' not in repair_text.text


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        'before {"category":"keep","nested":{"score":1}}',
        '```json\n{"category":"keep","nested":{"score":1}}\n```',
        '[{"category":"keep"}]',
        '{"category":"keep","nested":{"score":1},"extra":true}',
        '{"category":"keep","nested":{}}',
    ],
)
async def test_strict_model_result_failures_stop_at_attempt_limit(text: str) -> None:
    provider = ScriptedProvider([_done(text)])

    with pytest.raises(ModelTaskFailure) as failure:
        await run_model_task(
            provider=provider,
            model="model",
            instruction="Return data.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            max_attempts=1,
        )

    assert failure.value.category == "invalid_output"
    assert failure.value.attempts == 1


async def test_reasoning_only_control_syntax_cannot_complete_model_task() -> None:
    provider = ScriptedProvider(
        [
            MessageDone(
                message=Message(
                    role="assistant",
                    content=[ThinkingPart(text="<complete_step>{}</complete_step>")],
                )
            )
        ]
    )

    with pytest.raises(ModelTaskFailure, match="empty"):
        await run_model_task(
            provider=provider,
            model="model",
            instruction="Return data.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            max_attempts=1,
        )


async def test_read_only_agent_uses_private_tool_transcript_and_validates_final_json() -> None:
    provider = ScriptedProvider(
        [
            MessageDone(
                message=Message(
                    role="assistant",
                    content=[
                        ToolCallPart(
                            id="read-1",
                            name="reader",
                            args={"key": "synthetic"},
                        )
                    ],
                )
            ),
            _done('{"category":"keep","nested":{"score":4}}'),
        ]
    )
    calls: list[ToolCallPart] = []

    async def execute(call: ToolCallPart) -> ToolExecutionResult:
        calls.append(call)
        return ToolExecutionResult(content="safe value")

    result = await run_agent_task(
        provider=provider,
        model="model",
        instruction="Investigate the record.",
        inputs={"record": "synthetic"},
        result_schema_name="classification",
        result_schema=_schema(),
        tools=[ToolSpec(name="reader", description="Read.", parameters={})],
        execute_tool=execute,
        max_iterations=3,
        max_attempts=1,
    )

    assert isinstance(result.output, dict)
    assert result.output["nested"] == {"score": 4}
    assert [call.name for call in calls] == ["reader"]
    assert [spec.name for spec in provider.requests[0].tools] == ["reader"]
    assert provider.requests[1].tools == provider.requests[0].tools
    assert len(provider.requests[0].messages) == 2
    assert any(message.role == "tool" for message in provider.requests[1].messages)
    assert all(spec.name != "complete_step" for spec in provider.requests[0].tools)


@pytest.mark.parametrize("cancel_owner", [False, True])
async def test_agent_tool_batch_joins_children_on_failure_or_cancellation(
    cancel_owner: bool,
) -> None:
    started = asyncio.Event()
    cleaned = asyncio.Event()
    children: list[asyncio.Task[object]] = []
    provider = ScriptedProvider(
        [
            MessageDone(
                message=Message(
                    role="assistant",
                    content=[
                        ToolCallPart(id="blocked", name="reader", args={}),
                        ToolCallPart(id="failure", name="reader", args={}),
                    ],
                )
            )
        ]
    )

    async def execute(call: ToolCallPart) -> ToolExecutionResult:
        task = asyncio.current_task()
        assert task is not None
        children.append(task)
        if call.id == "failure":
            await started.wait()
            if not cancel_owner:
                raise RuntimeError("tool failed")
            await asyncio.Event().wait()
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            cleaned.set()
        raise AssertionError("blocked tool unexpectedly finished")

    owner = asyncio.create_task(
        run_agent_task(
            provider=provider,
            model="model",
            instruction="Read.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            tools=[ToolSpec(name="reader", description="Read.", parameters={})],
            execute_tool=execute,
            max_iterations=1,
            max_attempts=1,
        )
    )
    try:
        await asyncio.wait_for(started.wait(), timeout=2)
        if cancel_owner:
            owner.cancel()
        with pytest.raises(asyncio.CancelledError if cancel_owner else RuntimeError):
            await asyncio.wait_for(owner, timeout=2)
        assert cleaned.is_set()
        assert len(children) == 2
        assert all(child.done() for child in children)
    finally:
        owner.cancel()
        for child in children:
            child.cancel()
        await asyncio.gather(owner, *children, return_exceptions=True)


async def test_model_task_cancellation_propagates() -> None:
    provider = ScriptedProvider([asyncio.CancelledError()])

    with pytest.raises(asyncio.CancelledError):
        await run_model_task(
            provider=provider,
            model="model",
            instruction="Return data.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            max_attempts=1,
        )


async def test_agent_task_cancellation_awaits_active_tool_call() -> None:
    provider = ScriptedProvider(
        [
            MessageDone(
                message=Message(
                    role="assistant",
                    content=[ToolCallPart(id="read-1", name="reader", args={})],
                )
            )
        ]
    )
    tool_started = asyncio.Event()
    tool_finished = asyncio.Event()

    async def execute(_call: ToolCallPart) -> ToolExecutionResult:
        tool_started.set()
        try:
            await asyncio.Event().wait()
        finally:
            tool_finished.set()
        raise AssertionError("unreachable")

    task = asyncio.create_task(
        run_agent_task(
            provider=provider,
            model="model",
            instruction="Read one record.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            tools=[ToolSpec(name="reader", description="Read.", parameters={})],
            execute_tool=execute,
            max_iterations=3,
            max_attempts=1,
        )
    )
    await tool_started.wait()

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert tool_finished.is_set()


async def test_agent_task_does_not_retry_an_excluded_failure_category() -> None:
    provider = ScriptedProvider(
        [
            _done('{"category":"wrong","nested":{"score":2}}'),
            _done('{"category":"keep","nested":{"score":2}}'),
        ]
    )

    async def no_tool(_call: ToolCallPart) -> ToolExecutionResult:
        raise AssertionError("no tool call expected")

    with pytest.raises(ModelTaskFailure) as failure:
        await run_agent_task(
            provider=provider,
            model="model",
            instruction="Return data.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            tools=[],
            execute_tool=no_tool,
            max_iterations=3,
            max_attempts=2,
            retry_on=[],
        )

    assert failure.value.category == "invalid_output"
    assert failure.value.attempts == 1
    assert len(provider.requests) == 1


async def test_agent_task_retries_timeout_only_when_declared() -> None:
    provider = ScriptedProvider(
        [
            TimeoutError("synthetic timeout"),
            _done('{"category":"keep","nested":{"score":2}}'),
        ]
    )

    async def no_tool(_call: ToolCallPart) -> ToolExecutionResult:
        raise AssertionError("no tool call expected")

    result = await run_agent_task(
        provider=provider,
        model="model",
        instruction="Return data.",
        inputs={},
        result_schema_name="classification",
        result_schema=_schema(),
        tools=[],
        execute_tool=no_tool,
        max_iterations=3,
        max_attempts=2,
        retry_on=["timeout"],
    )

    assert result.output == {"category": "keep", "nested": {"score": 2}}
    assert result.attempts == 2
    assert len(provider.requests) == 2


@pytest.mark.parametrize("agent", [False, True])
async def test_truncated_private_result_fails_without_retry_and_retains_usage(agent: bool) -> None:
    response = _done('{"category":"keep","nested":{"score":2}}').model_copy(
        update={"stop_reason": "length"}
    )
    provider = ScriptedProvider([response, _done('{"category":"drop","nested":{"score":1}}')])

    async def unexpected_tool(_call: ToolCallPart) -> ToolExecutionResult:
        raise AssertionError("truncated result must not dispatch")

    with pytest.raises(ModelTaskFailure, match="token limit") as failed:
        if agent:
            await run_agent_task(
                provider=provider,
                model="model",
                instruction="Return data.",
                inputs={},
                result_schema_name="classification",
                result_schema=_schema(),
                tools=[],
                execute_tool=unexpected_tool,
                max_iterations=3,
                max_attempts=3,
            )
        else:
            await run_model_task(
                provider=provider,
                model="model",
                instruction="Return data.",
                inputs={},
                result_schema_name="classification",
                result_schema=_schema(),
                max_attempts=3,
            )
    assert failed.value.category == "invalid_output"
    assert failed.value.usage.total_tokens == 5
    assert failed.value.metrics is not None
    assert len(failed.value.metrics.requests) == 1
    assert len(provider.requests) == 1


@pytest.mark.parametrize("tool_schema", [False, True])
async def test_private_context_limit_accounts_for_tools_before_dispatch(tool_schema: bool) -> None:
    provider = ScriptedProvider([])

    async def no_tool(_call: ToolCallPart) -> ToolExecutionResult:
        raise AssertionError("request must be rejected before tool use")

    with pytest.raises(ModelTaskFailure, match="before dispatch") as failed:
        if tool_schema:
            await run_agent_task(
                provider=provider,
                model="model",
                instruction="Read.",
                inputs={},
                result_schema_name="classification",
                result_schema=_schema(),
                tools=[
                    ToolSpec(
                        name="reader",
                        description="Read.",
                        parameters={
                            "type": "object",
                            "description": "schema detail " * 200,
                        },
                    )
                ],
                execute_tool=no_tool,
                max_iterations=2,
                max_attempts=3,
                context_char_limit=1500,
            )
        else:
            await run_model_task(
                provider=provider,
                model="model",
                instruction="Read.",
                inputs={"text": "input " * 400},
                result_schema_name="classification",
                result_schema=_schema(),
                max_attempts=3,
                context_char_limit=1500,
            )
    assert provider.requests == []
    assert failed.value.metrics is not None
    metric = failed.value.metrics.requests[0]
    assert not metric.admitted and metric.serialized_chars > 1500
    assert failed.value.metrics.total_request_chars == 0


async def test_agent_context_growth_is_rejected_before_second_provider_request() -> None:
    provider = ScriptedProvider(
        [
            MessageDone(
                message=Message(
                    role="assistant",
                    content=[
                        ToolCallPart(id="read", name="reader", args={}),
                    ],
                ),
                usage=Usage(prompt_tokens=2, completion_tokens=3),
            )
        ]
    )
    calls: list[str] = []

    async def execute(call: ToolCallPart) -> ToolExecutionResult:
        calls.append(call.id)
        return ToolExecutionResult(content="evidence " * 1000)

    with pytest.raises(ModelTaskFailure, match="input budget") as failed:
        await run_agent_task(
            provider=provider,
            model="model",
            instruction="Investigate.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            tools=[ToolSpec(name="reader", description="Read.", parameters={})],
            execute_tool=execute,
            max_iterations=4,
            max_attempts=3,
            context_settings=ContextSettings(
                chars_per_token=1, response_reserve_tokens=100, safety_margin_tokens=100
            ),
            model_context=SessionModelContext(context_window_tokens=2500),
        )
    assert calls == ["read"] and len(provider.requests) == 1
    assert failed.value.usage.total_tokens == 5
    metrics = failed.value.metrics
    assert metrics is not None
    assert [item.admitted for item in metrics.requests] == [True, False]
    assert metrics.requests[1].hard_input_tokens == 2300
    assert metrics.requests[1].message_count == 4
    assert metrics.total_request_chars == len(serialize_canonical_request(provider.requests[0]))


async def test_private_metrics_measure_every_actual_request_including_repair() -> None:
    provider = ScriptedProvider(
        [_done("not JSON"), _done('{"category":"keep","nested":{"score":2}}')]
    )
    result = await run_model_task(
        provider=provider,
        model="model",
        instruction="Classify.",
        inputs={"record": "one"},
        result_schema_name="classification",
        result_schema=_schema(),
        max_attempts=2,
    )
    sizes = [len(serialize_canonical_request(request)) for request in provider.requests]
    assert [metric.serialized_chars for metric in result.metrics.requests] == sizes
    assert [metric.iteration for metric in result.metrics.requests] == [1, 2]
    assert result.metrics.total_request_chars == sum(sizes)
    assert result.metrics.message_count == len(provider.requests[-1].messages)
    assert sizes[1] > sizes[0]


async def test_truncated_agent_tool_request_never_dispatches_or_retries() -> None:
    provider = ScriptedProvider(
        [
            MessageDone(
                message=Message(
                    role="assistant",
                    content=[
                        ToolCallPart(id="truncated", name="reader", args={}),
                    ],
                ),
                stop_reason="length",
            )
        ]
    )

    async def no_tool(_call: ToolCallPart) -> ToolExecutionResult:
        raise AssertionError("truncated tool calls must not execute")

    with pytest.raises(ModelTaskFailure, match="token limit"):
        await run_agent_task(
            provider=provider,
            model="model",
            instruction="Read.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            tools=[ToolSpec(name="reader", description="Read.", parameters={})],
            execute_tool=no_tool,
            max_iterations=3,
            max_attempts=3,
        )
    assert len(provider.requests) == 1


async def test_agent_repair_history_must_fit_before_dispatch() -> None:
    provider = ScriptedProvider([_done("invalid result " * 1000)])

    async def no_tool(_call: ToolCallPart) -> ToolExecutionResult:
        raise AssertionError("no tools expected")

    with pytest.raises(ModelTaskFailure, match="character limit") as failed:
        await run_agent_task(
            provider=provider,
            model="model",
            instruction="Classify.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            tools=[],
            execute_tool=no_tool,
            max_iterations=3,
            max_attempts=3,
            context_char_limit=3000,
        )
    assert len(provider.requests) == 1
    assert failed.value.metrics is not None
    assert [metric.admitted for metric in failed.value.metrics.requests] == [True, False]
    assert failed.value.metrics.requests[-1].message_count == 4


@pytest.mark.parametrize("agent", [False, True])
async def test_private_task_rejects_eof_without_terminal_event_without_retry(agent: bool) -> None:
    from ricky.llm import TextDelta

    class UnterminatedProvider(ScriptedProvider):
        async def stream(self, request: CompletionRequest) -> AsyncIterator[StreamEvent]:
            self.requests.append(request)
            yield TextDelta(delta='{"category":"keep","nested":{"score":2}}')

    provider = UnterminatedProvider([])

    async def no_tool(_call: ToolCallPart) -> ToolExecutionResult:
        raise AssertionError("no tool request expected")

    with pytest.raises(ModelTaskFailure, match="terminal") as failure:
        if agent:
            await run_agent_task(
                provider=provider,
                model="model",
                instruction="Classify.",
                inputs={},
                result_schema_name="classification",
                result_schema=_schema(),
                tools=[],
                execute_tool=no_tool,
                max_iterations=3,
                max_attempts=3,
            )
        else:
            await run_model_task(
                provider=provider,
                model="model",
                instruction="Classify.",
                inputs={},
                result_schema_name="classification",
                result_schema=_schema(),
                max_attempts=3,
            )
    assert failure.value.category == "invalid_output"
    assert len(provider.requests) == 1


async def test_private_tool_batch_repeated_cancellation_joins_child_cleanup() -> None:
    started, cleaning, release, finished = (
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
    )
    provider = ScriptedProvider(
        [
            MessageDone(
                message=Message(
                    role="assistant",
                    content=[
                        ToolCallPart(id="blocked", name="reader", args={}),
                    ],
                )
            )
        ]
    )

    async def execute(_call: ToolCallPart) -> ToolExecutionResult:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cleaning.set()
            await release.wait()
            finished.set()
        raise AssertionError("blocked reader returned")

    owner = asyncio.create_task(
        run_agent_task(
            provider=provider,
            model="model",
            instruction="Read.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            tools=[ToolSpec(name="reader", description="Read.", parameters={})],
            execute_tool=execute,
            max_iterations=2,
            max_attempts=1,
        )
    )
    try:
        await asyncio.wait_for(started.wait(), 2)
        owner.cancel()
        await asyncio.wait_for(cleaning.wait(), 2)
        owner.cancel()
        await asyncio.sleep(0)
        assert not owner.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(owner, 2)
        assert finished.is_set()
    finally:
        release.set()
        owner.cancel()
        await asyncio.gather(owner, return_exceptions=True)


async def test_unterminated_agent_response_does_not_replay_completed_reads() -> None:
    from ricky.llm import TextDelta

    class UnterminatedAfterRead(ScriptedProvider):
        async def stream(self, request: CompletionRequest) -> AsyncIterator[StreamEvent]:
            self.requests.append(request)
            if len(self.requests) == 1:
                yield MessageDone(
                    message=Message(
                        role="assistant",
                        content=[
                            ToolCallPart(id="read", name="reader", args={}),
                        ],
                    ),
                    usage=Usage(prompt_tokens=3, completion_tokens=2),
                )
            else:
                yield TextDelta(delta='{"category":"keep","nested":{"score":2}}')

    provider = UnterminatedAfterRead([])
    calls: list[str] = []

    async def execute(call: ToolCallPart) -> ToolExecutionResult:
        calls.append(call.id)
        return ToolExecutionResult(content="observed evidence")

    with pytest.raises(ModelTaskFailure, match="terminal") as failed:
        await run_agent_task(
            provider=provider,
            model="model",
            instruction="Read then classify.",
            inputs={},
            result_schema_name="classification",
            result_schema=_schema(),
            tools=[ToolSpec(name="reader", description="Read.", parameters={})],
            execute_tool=execute,
            max_iterations=5,
            max_attempts=3,
        )
    assert calls == ["read"]
    assert len(provider.requests) == 2
    assert failed.value.category == "invalid_output"
    assert failed.value.usage.total_tokens == 5
