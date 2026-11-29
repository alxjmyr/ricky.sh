"""Safe metadata reuse without retaining tool instances or mutable results."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import ClassVar, cast

import pytest
from pydantic import BaseModel, ConfigDict, Field, RootModel, create_model
from pydantic.json_schema import GenerateJsonSchema, JsonSchemaMode

from ricky.capabilities.registry import tool_contract_digest
from ricky.tool_contracts import ToolContractError
from ricky.tool_schemas import _schema_text, tool_json_schema
from ricky.tools.base import ToolContext, ToolResult
from ricky.tools.builtin import builtin_tools
from ricky.tools.registry import ToolRegistry


@pytest.fixture(autouse=True)
def isolated_schema_cache():
    _schema_text.cache_clear()
    yield
    _schema_text.cache_clear()


@pytest.fixture
def probe():
    class Child(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        value: str = Field(description="Original field", examples=["sample"])

    class Params(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        children: list[Child] = []

    class Probe:
        Params: ClassVar[type[BaseModel]]
        name = "probe"
        description = "Read profile information."
        risk = "read_only"
        capability_id = "test.probe"
        effect_kind = "none"
        unattended = "allowed"
        state_guard_id = None
        review_mode = "policy"

        def __init__(self, profile="personal"):
            self.profile = profile
            self.calls = 0

        def normalize_permission_args(self, args, ctx):
            return {**args, "profile": self.profile}

        async def run(self, params: BaseModel, ctx: ToolContext) -> ToolResult:
            self.calls += 1
            return ToolResult(content=self.profile)

    Probe.Params = Params
    return Probe, Params, Child


def test_builtin_construction_and_specs_reuse_only_eight_parameter_schemas():
    registry = ToolRegistry(builtin_tools())
    assert _schema_text.cache_info().misses == 8
    first = registry.specs()
    for _ in range(5):
        other = ToolRegistry(builtin_tools())
        assert other.specs() == first
    assert _schema_text.cache_info().misses == 8
    assert _schema_text.cache_info().hits > 8


def test_returned_nested_specs_and_defaults_are_mutation_isolated(probe):
    Probe, _, _ = probe
    registry = ToolRegistry([Probe()])
    original = registry.specs()
    poisoned = registry.specs()
    poisoned[0].description = "poison"
    poisoned[0].parameters["$defs"]["Child"]["properties"]["value"]["examples"].append("poison")
    poisoned[0].parameters["properties"]["children"]["default"].append({"value": "poison"})
    assert registry.specs() == original
    assert ToolRegistry([Probe()]).specs() == original


def test_live_metadata_params_replacement_and_digest_are_not_cached(probe):
    Probe, _, _ = probe
    tool = Probe()
    registry = ToolRegistry([tool])
    before = tool_contract_digest(tool)
    tool.description = "Changed purpose."
    assert registry.specs()[0].description == "Changed purpose."
    assert tool_contract_digest(tool) != before
    before = tool_contract_digest(tool)

    class Replacement(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        label: int

    tool.Params = Replacement
    assert registry.specs()[0].parameters["properties"]["label"]["type"] == "integer"
    assert tool_contract_digest(tool) != before
    tool.review_mode = "fresh"
    assert ToolRegistry([tool]).review_mode("probe") == "fresh"
    tool.description = ""
    with pytest.raises(ToolContractError, match="non-empty description"):
        ToolRegistry([tool])


def test_schema_rebuild_and_live_nested_configs_invalidate(probe):
    Probe, Params, Child = probe
    registry = ToolRegistry([Probe()])
    original = registry.specs()[0].parameters
    Child.model_config["json_schema_extra"] = {"examples": [{"value": "one"}]}
    changed = registry.specs()[0].parameters
    assert changed != original
    assert changed["$defs"]["Child"]["examples"] == [{"value": "one"}]
    Child.model_config["json_schema_extra"]["examples"][0]["value"] = "two"
    assert registry.specs()[0].parameters["$defs"]["Child"]["examples"] == [{"value": "two"}]
    Params.model_fields["children"].description = "Rebuilt field"
    Params.model_rebuild(force=True)
    assert (
        registry.specs()[0].parameters["properties"]["children"]["description"] == "Rebuilt field"
    )
    Params.model_config["strict"] = False
    with pytest.raises(ToolContractError, match="strict=True"):
        ToolRegistry([Probe()])


def test_in_place_core_schema_changes_remain_visible(probe):
    _, Params, _ = probe
    before = tool_json_schema(Params)
    core = Params.__pydantic_core_schema__
    core["schema"]["fields"]["children"]["metadata"]["pydantic_js_updates"] = {
        "description": "Updated core schema"
    }
    after = tool_json_schema(Params)
    assert after != before
    assert after["properties"]["children"]["description"] == "Updated core schema"


@pytest.mark.parametrize("nested", [False, True])
def test_callable_json_extras_are_always_regenerated(nested):
    state = {"description": "first"}

    def extra(schema):
        schema["description"] = state["description"]

    class Dynamic(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True, json_schema_extra=extra)
        label: str

    class Outer(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        item: Dynamic

    model = Outer if nested else Dynamic
    first = tool_json_schema(model)
    state["description"] = "second"
    second = tool_json_schema(model)
    assert first != second
    assert _schema_text.cache_info().currsize == 0


@pytest.mark.parametrize("nested", [False, True])
def test_custom_json_hooks_are_always_regenerated(nested):
    state = {"description": "first"}

    class Dynamic(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        label: str

        @classmethod
        def __get_pydantic_json_schema__(cls, core_schema, handler):
            schema = handler(core_schema)
            schema["description"] = state["description"]
            return schema

    class Outer(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        item: Dynamic

    model = Outer if nested else Dynamic
    first = tool_json_schema(model)
    state["description"] = "second"
    assert tool_json_schema(model) != first
    assert _schema_text.cache_info().currsize == 0


def test_generator_override_and_root_model_extras_bypass_cache():
    state = {"description": "first"}

    class Dynamic(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        label: str

        @classmethod
        def model_json_schema(cls, *args, **kwargs):
            return {"type": "object", **state}

    first = tool_json_schema(Dynamic)
    state["description"] = "second"
    assert tool_json_schema(Dynamic) != first

    class Root(RootModel[dict[str, str]]):
        pass

    first = tool_json_schema(Root)
    Root.model_fields["root"].json_schema_extra = {"description": "changed"}
    assert tool_json_schema(Root) != first
    assert _schema_text.cache_info().currsize == 0


def test_cache_is_bounded_and_thread_results_do_not_share_mutable_data(probe):
    _, Params, _ = probe

    def mutate(index):
        schema = tool_json_schema(Params)
        schema["$defs"]["Child"]["properties"]["value"]["examples"].append(str(index))
        return schema

    with ThreadPoolExecutor(max_workers=8) as workers:
        schemas = list(workers.map(mutate, range(40)))
    assert len({id(schema) for schema in schemas}) == 40
    assert tool_json_schema(Params)["$defs"]["Child"]["properties"]["value"]["examples"] == [
        "sample"
    ]
    for index in range(140):
        model = create_model(
            f"Params{index}", __config__=ConfigDict(strict=True, extra="forbid"), x=(int, ...)
        )
        tool_json_schema(model)
    assert _schema_text.cache_info().currsize == 128


async def test_registry_reuse_preserves_original_instances_and_permission_context(probe):
    Probe, _, _ = probe
    personal, work = Probe("personal"), Probe("work")
    left, right = ToolRegistry([personal]), ToolRegistry([work])
    assert left.specs() == right.specs()
    assert left.get("probe") is personal and right.get("probe") is work
    ctx = cast(ToolContext, object())  # The profile binder never inspects runtime context.
    assert left.permission_args("probe", {}, ctx) == {"profile": "personal"}
    assert right.permission_args("probe", {}, ctx) == {"profile": "work"}
    # Parameters are validated using each registry's original instance, without
    # constructing a real runtime or accessing any user profile.
    assert left.prepare_args("probe", {"children": []}).error is None
    result = await work.run(work.Params(children=[]), None)
    assert result.content == "work" and work.calls == 1 and personal.calls == 0


def test_edit_during_generation_cannot_publish_schema_under_old_snapshot(probe, monkeypatch):
    _, Params, _ = probe
    entered, release = Event(), Event()
    generate = GenerateJsonSchema.generate

    def blocked(self, schema, mode: JsonSchemaMode = "validation"):
        entered.set()
        assert release.wait(5)
        return generate(self, schema, mode=mode)

    monkeypatch.setattr(GenerateJsonSchema, "generate", blocked)
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(tool_json_schema, Params)
        try:
            assert entered.wait(5)
            Params.model_config["title"] = "Concurrent update"
        finally:
            release.set()
        observed = pending.result(timeout=5)
    assert observed["title"] == "Concurrent update"
    Params.model_config.pop("title")
    assert tool_json_schema(Params)["title"] == "Params"
