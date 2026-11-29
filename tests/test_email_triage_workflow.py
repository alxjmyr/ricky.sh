"""Bundled triage preserves responsibilities and processes thread evidence once."""

from __future__ import annotations

import json
import tomllib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import cast

import pytest
from pydantic import BaseModel, JsonValue

from ricky.agent.events import AgentEvent
from ricky.agent.session import AgentSession
from ricky.agent.workflow import WorkflowRunner
from ricky.builtins import bundled_workflows_dir
from ricky.config import RickySettings
from ricky.durable_tasks.artifacts import TaskArtifactStore
from ricky.durable_tasks.store import DurableTaskStore
from ricky.durable_tasks.tools import ParkForReviewTool
from ricky.llm import CompletionRequest, Message, MessageDone, StreamEvent, TextPart
from ricky.memory.tools import RecallParams, RememberParams
from ricky.permissions import PermissionResponse
from ricky.profiles import ProfileResourceRef
from ricky.tools import (
    EffectIdentity,
    EffectReceipt,
    Risk,
    Tool,
    ToolContext,
    ToolRegistry,
    ToolResult,
)
from ricky.tools.integrations.gmail.tools import (
    GmailModifyLabelsParams,
    GmailReadThreadParams,
    GmailSearchParams,
    GmailTrashParams,
)
from ricky.tools.integrations.gmail.types import (
    GmailModifyLabelsResult,
    GmailSearchResult,
    GmailThreadResult,
    GmailTrashResult,
)
from ricky.workflows.compile import compile_workflow
from ricky.workflows.run import WorkflowSourceIdentity
from ricky.workflows.spec import parse_workflow_toml

pytestmark = pytest.mark.real_bundled_resources


class RecordedTool:
    capability_id = None
    unattended = "allowed"
    state_guard_id = None

    def __init__(
        self,
        name: str,
        params: type[BaseModel],
        result: type[BaseModel] | None,
        *,
        risk: Risk = "read_only",
        fail: bool = False,
    ) -> None:
        self.name = name
        self.description = f"Synthetic {name} boundary."
        self.Params = params
        self.Result = result
        self.risk = risk
        self.effect_kind = "external" if risk == "mutating" else "none"
        self.calls: list[dict[str, JsonValue]] = []
        self.fail = fail

    def effect_identity(self, args: dict[str, object], ctx: ToolContext) -> EffectIdentity:
        del ctx
        return EffectIdentity(
            operation=self.name,
            target=str(args.get("message_id", "memory")),
            occurrence="test",
            summary="Synthetic effect",
            action_key="a" * 64,
        )

    async def run(self, params: BaseModel, ctx: ToolContext) -> ToolResult:
        del ctx
        values = params.model_dump(mode="json")
        self.calls.append(values)
        if self.fail:
            return ToolResult(
                content="injected operation failure",
                is_error=True,
                effect_receipt=EffectReceipt(disposition="not_performed"),
            )
        if self.name == "remember":
            return ToolResult(
                content="remembered", effect_receipt=EffectReceipt(disposition="performed")
            )
        assert self.name in {"gmail_modify_labels", "gmail_trash"}, self.name
        data = {
            "account": values["account"],
            "target_kind": "message",
            "target_id": values["message_id"],
        }
        if self.name == "gmail_modify_labels":
            data.update(added_label_ids=[], removed_label_ids=["UNREAD"])
        return ToolResult(
            content="done", data=data, effect_receipt=EffectReceipt(disposition="performed")
        )


class SummaryProvider:
    name = "scripted"

    def __init__(self) -> None:
        self.requests: list[CompletionRequest] = []

    async def stream(self, request: CompletionRequest) -> AsyncIterator[StreamEvent]:
        self.requests.append(request)
        yield MessageDone(message=Message.text("assistant", '{"text":"Triage summary"}'))

    async def aclose(self) -> None:
        pass


async def _run_triage(tmp_path: Path, failure: str | None):
    settings = RickySettings(user_data_dir=str(tmp_path / "user"))
    store = await DurableTaskStore.create(settings, profile="personal")
    park = ParkForReviewTool(store, TaskArtifactStore(store))
    tools = [
        RecordedTool("gmail_search", GmailSearchParams, GmailSearchResult),
        RecordedTool("gmail_read_thread", GmailReadThreadParams, GmailThreadResult),
        RecordedTool(
            "gmail_modify_labels", GmailModifyLabelsParams, GmailModifyLabelsResult, risk="mutating"
        ),
        RecordedTool("gmail_trash", GmailTrashParams, GmailTrashResult, risk="mutating"),
        RecordedTool("recall", RecallParams, None),
        RecordedTool("remember", RememberParams, None, risk="mutating", fail=failure == "memory"),
    ]
    if failure == "park":
        park_tool = RecordedTool(
            "park_for_review", park.Params, park.Result, risk="mutating", fail=True
        )
    else:
        park_tool = park
    registry = ToolRegistry([*cast(list[Tool], tools), cast(Tool, park_tool)])
    bundle = bundled_workflows_dir() / "email-triage"
    spec = parse_workflow_toml((bundle / "workflow.toml").read_text(), source="email-triage")
    compiled = compile_workflow(spec, tool_registry=registry, settings=settings.workflow)
    assert compiled.graph is not None, compiled.errors
    fixture_file = tomllib.loads((bundle / "smoke-fixtures.toml").read_text())
    fixtures = {key: value["output"] for key, value in fixture_file["fixtures"].items()}
    del fixtures["compose-summary"]
    # Two unread messages in one thread must share investigation/drafting, but
    # each original message remains a distinct label effect.
    fixtures["search"]["messages"].append(
        {
            "id": "m-response-new",
            "thread_id": "t-response",
            "from_addr": "person@example.com",
            "subject": "Please reply",
        }
    )
    if failure in {"context", "draft"}:
        step = "gather-context" if failure == "context" else "draft-response"
        fixtures[f'process/"m-response"/{step}'] = {"invalid": True}
    provider = SummaryProvider()
    events: list[AgentEvent] = []

    async def emit(event: AgentEvent) -> None:
        events.append(event)

    async def allow(_event) -> PermissionResponse:
        return PermissionResponse(decision="allow")

    runner = WorkflowRunner(
        graph=compiled.graph,
        provider=provider,
        tool_registry=registry,
        settings=settings,
        session=AgentSession.create(
            settings,
            profile_scope=settings.resolve_profile_scope(),
            provider="openrouter",
            model="synthetic",
        ),
        source=WorkflowSourceIdentity(
            resource=ProfileResourceRef(profile="personal", name="triage"),
            path=str(bundle / "workflow.toml"),
            scope="fixture",
            content_digest="test",
        ),
        fixtures=fixtures,
        permission_responder=allow,
        emit_event=emit,
    )
    run = await runner.start({"account": "work/work"})
    return run, provider, tools, store, events


@pytest.mark.parametrize("failure", [None, "context", "draft", "park", "memory"])
async def test_triage_keeps_failed_action_work_unread_and_reports_actual_effects(
    tmp_path: Path, failure: str | None
) -> None:
    run, provider, tools, store, events = await _run_triage(tmp_path, failure)
    assert len(run.item_runs["process"]) == 4
    assert len(run.item_runs["apply-labels"]) == 5
    modified = {
        cast(str, call["message_id"])
        for tool in tools
        if tool.name == "gmail_modify_labels"
        for call in tool.calls
    }
    trashed = {
        cast(str, call["message_id"])
        for tool in tools
        if tool.name == "gmail_trash"
        for call in tool.calls
    }
    assert trashed == {"m-ignore"}
    assert "m-inform" in modified
    if failure in {"context", "draft", "park"}:
        assert not {"m-response", "m-response-new"} & modified
    else:
        assert {"m-response", "m-response-new"} <= modified
    tasks = await store.search()
    assert len(tasks) == (0 if failure == "park" else 1 if failure in {"context", "draft"} else 2)
    assert all(task.lease is None and task.waiting_on == "user" for task in tasks)
    assert len(provider.requests) == 1
    user = next(message for message in provider.requests[0].messages if message.role == "user")
    payload = json.loads("".join(part.text for part in user.content if isinstance(part, TextPart)))
    inputs = payload["inputs"]
    assert set(inputs) == {"account", "query", "processed", "actions"}
    response = next(item for item in inputs["processed"] if item["key"] == "m-response")
    assert set(response["output"]) == {
        "thread_id",
        "classification",
        "reply",
        "attention",
        "information",
        "memory",
    }
    assert response["output"]["memory"]["status"] == (
        "failed" if failure == "memory" else "blocked" if failure == "context" else "completed"
    )
    # Successful parking precedes removal of unread status in the event stream.
    if failure not in {"context", "draft", "park"}:
        finished = [
            getattr(event, "tool_name", None)
            for event in events
            if event.kind == "tool_call_finished"
        ]
        assert finished.index("park_for_review") < finished.index("gmail_modify_labels")
