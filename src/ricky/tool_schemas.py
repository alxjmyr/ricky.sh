"""Bounded reuse of ordinary Pydantic schemas, never live tool instances."""

from __future__ import annotations

import json
from copy import deepcopy
from functools import lru_cache
from types import MethodType
from typing import Any, cast

from pydantic import BaseModel, RootModel

_GENERATOR = BaseModel.model_json_schema.__func__
_JSON_HOOK = BaseModel.__get_pydantic_json_schema__.__func__
_MAX_SCHEMA_CHARS = 262_144


class _Uncacheable(Exception):
    pass


class _UncachedSchema(Exception):
    def __init__(self, schema: dict[str, Any]) -> None:
        self.schema = schema


def _snapshot(model: type[BaseModel]) -> object:
    """Observe mutable schema inputs; opaque behavior cannot be cached safely."""
    nodes = 0
    characters = 0
    active: set[int] = set()

    def freeze(value: object) -> object:
        nonlocal nodes, characters
        nodes += 1
        if nodes > 10_000:
            raise _Uncacheable
        if value is None or type(value) in (bool, int, float):
            return (type(value), value)
        if type(value) is str:
            characters += len(value)
            if characters > _MAX_SCHEMA_CHARS:
                raise _Uncacheable
            return value
        identity = id(value)
        if identity in active:
            raise _Uncacheable
        active.add(identity)
        try:
            if type(value) is dict:
                return (dict, tuple((freeze(key), freeze(item)) for key, item in value.items()))
            if type(value) in (list, tuple):
                sequence = cast(list[object] | tuple[object, ...], value)
                return (type(value), tuple(freeze(item) for item in sequence))
            if isinstance(value, type) and issubclass(value, BaseModel):
                # RootModel reads live FieldInfo extras outside its core schema.
                # Custom metaclasses/generators/hooks can depend on arbitrary state.
                if (
                    type(value) is not type(BaseModel)
                    or issubclass(value, RootModel)
                    or getattr(value.model_json_schema, "__func__", None) is not _GENERATOR
                    or getattr(value.__get_pydantic_json_schema__, "__func__", None)
                    is not _JSON_HOOK
                ):
                    raise _Uncacheable
                return (
                    value,
                    value.__name__,
                    value.__qualname__,
                    value.__doc__,
                    hasattr(value, "__deprecated__"),
                    freeze(value.model_config),
                )
            if isinstance(value, MethodType) and value.__func__ is _JSON_HOOK:
                return ("pydantic_json_hook", freeze(value.__self__))
            # Callable extras, validators/serializers, custom types, or defaults
            # may hide mutable state. Use ordinary generation for those models.
            raise _Uncacheable
        finally:
            active.remove(identity)

    return (freeze(model), freeze(model.__pydantic_core_schema__))


@lru_cache(maxsize=128)
def _schema_text(model: type[BaseModel], snapshot: object) -> str:
    schema = model.model_json_schema()
    text = json.dumps(schema, allow_nan=False)
    if len(text) > _MAX_SCHEMA_CHARS:
        raise _UncachedSchema(schema)
    # A declaration edited while generation runs must not publish its new
    # schema under an earlier fingerprint. This does not make arbitrary
    # concurrent Pydantic class mutation an atomic operation.
    try:
        unchanged = _snapshot(model) == snapshot
    except (_Uncacheable, RecursionError):
        unchanged = False
    if not unchanged:
        raise _UncachedSchema(schema)
    return text


def tool_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Return an owned schema with fresh configs and custom behavior preserved."""
    try:
        snapshot = _snapshot(model)
    except (_Uncacheable, RecursionError):
        return deepcopy(model.model_json_schema())
    try:
        return json.loads(_schema_text(model, snapshot))
    except _UncachedSchema as exc:
        return deepcopy(exc.schema)
