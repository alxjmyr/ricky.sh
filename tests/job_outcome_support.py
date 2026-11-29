"""Explicit outcome-report steps for scripted successful job completions."""

from ricky.llm import (
    CompletionRequest,
    Message,
    MessageDone,
    TextPart,
    ToolCallPart,
    ToolResultPart,
    Usage,
)


def completed_outcome(
    *,
    summary: str,
    evidence: list[str],
    call_id: str = "call_task_outcome",
    usage: Usage | None = None,
) -> MessageDone:
    return MessageDone(
        message=Message(
            role="assistant",
            content=[
                ToolCallPart(
                    id=call_id,
                    name="report_task_outcome",
                    args={"status": "completed", "summary": summary, "evidence": evidence},
                )
            ],
        ),
        stop_reason="tool_calls",
        usage=usage or Usage(),
    )


def reported_job_completion(
    request: CompletionRequest, final: MessageDone, *, evidence: list[str]
) -> MessageDone:
    """Explicit terminal responder branch: report, consume its result, then finish."""
    last = request.messages[-1]
    if last.role == "tool" and any(
        isinstance(part, ToolResultPart)
        and part.call_id == "call_task_outcome"
        and not part.is_error
        for part in last.content
    ):
        return final
    summary = "\n".join(part.text for part in final.message.content if isinstance(part, TextPart))
    return completed_outcome(summary=summary, evidence=evidence)
