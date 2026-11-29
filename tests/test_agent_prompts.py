"""Regression tests for Ricky's system-level operating guidance."""

import json

import pytest

from ricky.agent import AgentSession, assemble_context
from ricky.agent.prompts import (
    BROWSER_GUIDANCE_V1,
    PROTECTED_VALUE_GUIDANCE_V1,
    SYSTEM_PROMPT_V1,
    capability_guidance,
)
from ricky.browser.tools import browser_tool_descriptors
from ricky.config import RickySettings
from ricky.llm import TextPart
from ricky.tools import ToolRegistry


def test_system_prompt_requires_persistence_and_verified_completion() -> None:
    assert "Continue until the user's requested outcome is complete" in SYSTEM_PROMPT_V1
    assert "Do not end a turn with a promise of future work" in SYSTEM_PROMPT_V1
    assert "If work remains, perform the next" in SYSTEM_PROMPT_V1
    assert "action in this turn" in SYSTEM_PROMPT_V1
    assert "verify the requested outcome" in SYSTEM_PROMPT_V1


def test_system_prompt_keeps_multi_step_tasks_open_until_done_or_blocked() -> None:
    assert "create and maintain a task list with update_tasks" in SYSTEM_PROMPT_V1
    assert "exactly one task in progress" in SYSTEM_PROMPT_V1
    assert "include requested validation" in SYSTEM_PROMPT_V1
    assert "unless you are reporting a blocker" in SYSTEM_PROMPT_V1


@pytest.mark.parametrize(
    ("tools", "sections"),
    [
        ([], []),
        (["read_file", "read_tool_artifact", "delegate_task"], []),
        (["browser_snapshot"], ["browser_guidance"]),
        (["protected_values_catalog"], ["protected_value_guidance"]),
        (["browser_fill_protected"], ["browser_guidance", "protected_value_guidance"]),
    ],
)
def test_instructions_follow_eligible_capabilities(tools, sections) -> None:
    assert [name for name, _ in capability_guidance(tools)] == sections
    assert "Browser task guidance:" not in SYSTEM_PROMPT_V1
    assert "Protected-value guidance:" not in SYSTEM_PROMPT_V1


def test_context_discloses_eligible_instructions_without_exposing_tool_schemas() -> None:
    settings = RickySettings()
    session = AgentSession.create(settings, profile_scope=settings.resolve_profile_scope())
    eligible = ToolRegistry(browser_tool_descriptors())
    advertised = ToolRegistry([])
    selected = assemble_context(
        session,
        advertised,
        eligible_registry=eligible,
        turn_id="selected",
        iteration=1,
        extra_system_sections={"live_policy": "Approval still required."},
    )
    assert selected.request.tools == []
    assert selected.request.messages[1].content == [TextPart(text=BROWSER_GUIDANCE_V1)]
    assert selected.request.messages[2].content == [TextPart(text=PROTECTED_VALUE_GUIDANCE_V1)]
    assert "Approval still required." in selected.request.model_dump_json()
    sections = {section.name: section for section in selected.report.sections}
    for name, text in (
        ("browser_guidance", BROWSER_GUIDANCE_V1),
        ("protected_value_guidance", PROTECTED_VALUE_GUIDANCE_V1),
    ):
        assert sections[name].chars == len(
            json.dumps(TextPart(text=text).model_dump(), sort_keys=True, separators=(",", ":"))
        )
    assert sum(section.chars for section in sections.values()) == selected.report.serialized_chars

    # New requests follow current eligibility; neither history nor earlier
    # disclosure can retain direct browser guidance after its surface is removed.
    reduced = assemble_context(
        session,
        advertised,
        eligible_registry=advertised,
        turn_id="reduced",
        iteration=1,
        extra_system_sections={"live_policy": "Use is now denied."},
    )
    assert selected.request.messages[0] == reduced.request.messages[0]
    assert "Browser task guidance:" not in reduced.request.model_dump_json()
    assert "Protected-value guidance:" not in reduced.request.model_dump_json()
    assert "Use is now denied." in reduced.request.model_dump_json()
    assert reduced.report.serialized_chars < selected.report.serialized_chars

    # Existing direct callers select instructions from their registry by default.
    eager = assemble_context(session, eligible, turn_id="eager", iteration=1)
    assert eager.request.messages[1:3] == selected.request.messages[1:3]
