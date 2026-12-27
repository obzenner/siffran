"""A standard-library JSON Schema (Draft 2020-12) validator for exactly the keywords Empirica's runtime schemas use.

Empirica runs as a bare ``python3`` on every host (hooks, bridges and the tool server), and nothing installs
third-party packages for its users, so the runtime may import the standard library only (ADR-0074).
This module replaces the ``jsonschema`` distribution at run time; ``jsonschema`` stays a pinned dev tool, the reference
implementation the tests compare this one against (``tests/test_json_schema.py``).

The supported vocabulary is closed. A schema that uses any other keyword, a ``$ref`` that is not a local JSON pointer,
or a nested ``$id`` is refused when the validator is built (``SchemaError``), never silently ignored: a keyword this
module did not enforce would otherwise pass every instance. Semantics follow Draft 2020-12 as ``jsonschema`` implements
it: ``pattern`` is a Python ``re.search``; ``integer`` admits a float with an integral value; ``true``/``false`` are
never equal to ``1``/``0`` in ``enum``, ``const`` and ``uniqueItems``; arrays are ``list`` and objects ``dict``.

Python 3.9 compatible: the floor is stock macOS ``/usr/bin/python3``.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"

_TYPES = ("null", "boolean", "integer", "number", "string", "array", "object")
# Keywords that carry no assertion. ``$schema`` is checked, ``$id`` is allowed at the root only.
_ANNOTATIONS = frozenset({"$schema", "$id", "$comment", "$defs", "title", "description", "default", "examples",
                          "deprecated", "readOnly", "writeOnly"})
_SCHEMA_MAPS = ("properties", "patternProperties", "$defs")
_SCHEMA_LISTS = ("allOf", "anyOf", "oneOf", "prefixItems")
_SCHEMA_ONE = ("items", "additionalProperties", "unevaluatedProperties", "propertyNames", "not", "if", "then", "else")
_COUNTS = ("minLength", "maxLength", "minItems", "maxItems", "minProperties", "maxProperties")
_BOUNDS = ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum")
SUPPORTED_KEYWORDS = frozenset(_ANNOTATIONS | set(_SCHEMA_MAPS) | set(_SCHEMA_LISTS) | set(_SCHEMA_ONE)
                               | set(_COUNTS) | set(_BOUNDS)
                               | {"$ref", "type", "enum", "const", "required", "dependentRequired", "pattern",
                                  "uniqueItems"})


class SchemaError(ValueError):
    """The schema itself is outside the supported, well-formed vocabulary."""


class ValidationError(ValueError):
    """An instance does not satisfy the schema.

    ``message`` is the reason; ``path`` (also ``absolute_path``) locates the failing value from the instance root;
    ``validator`` is the keyword that failed; ``context`` holds, for a failed ``anyOf``/``oneOf``, the first error of
    each alternative (the attributes ``jsonschema`` exposes, so a caller can name the deepest failure).
    """

    def __init__(self, message: str, path: Sequence[Any] = (), *, validator: str = "",
                 context: Sequence["ValidationError"] = ()) -> None:
        super().__init__(message)
        self.message = message
        self.path = tuple(path)
        self.validator = validator
        self.context = list(context)

    @property
    def absolute_path(self) -> Tuple[Any, ...]:
        return self.path


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_type(value: Any, name: str) -> bool:
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "number":
        return _is_number(value)
    if name == "integer":
        if isinstance(value, bool):
            return False
        return isinstance(value, int) or (isinstance(value, float) and value.is_integer())
    if name == "boolean":
        return isinstance(value, bool)
    return value is None  # "null"


def equal(one: Any, two: Any) -> bool:
    """JSON equality: booleans equal only booleans, ``1 == 1.0``, containers compare element-wise."""
    if isinstance(one, bool) or isinstance(two, bool):
        return isinstance(one, bool) and isinstance(two, bool) and one == two
    if isinstance(one, str) or isinstance(two, str):
        return one == two
    if isinstance(one, list) and isinstance(two, list):
        return len(one) == len(two) and all(equal(a, b) for a, b in zip(one, two))
    if isinstance(one, dict) and isinstance(two, dict):
        return one.keys() == two.keys() and all(equal(one[key], two[key]) for key in one)
    if isinstance(one, (list, dict)) or isinstance(two, (list, dict)):
        return False
    return one == two


def _unique(items: List[Any]) -> bool:
    for index, item in enumerate(items):
        if any(equal(item, other) for other in items[index + 1:]):
            return False
    return True


def _pointer(root: Any, ref: str) -> Any:
    """Resolve a local ``#/...`` JSON pointer (RFC 6901) inside ``root``."""
    if ref == "#":
        return root
    if not ref.startswith("#/"):
        raise SchemaError(f"only local JSON-pointer $ref values are supported, not {ref!r}")
    node = root
    for raw in ref[2:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and token.isdigit() and int(token) < len(node):
            node = node[int(token)]
        else:
            raise SchemaError(f"unresolvable $ref {ref!r}")
    return node


def _check(schema: Any, root: Any, at: str, is_root: bool) -> None:
    """Refuse a schema outside the supported vocabulary, or one whose keyword values are malformed."""
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        raise SchemaError(f"{at}: a schema must be an object or a boolean")
    unknown = sorted(set(schema) - SUPPORTED_KEYWORDS)
    if unknown:
        raise SchemaError(f"{at}: unsupported JSON Schema keyword(s) {', '.join(map(repr, unknown))}")
    if "$schema" in schema and schema["$schema"] != DRAFT_2020_12:
        raise SchemaError(f"{at}: only {DRAFT_2020_12} is supported")
    if "$id" in schema and not (is_root and isinstance(schema["$id"], str)):
        raise SchemaError(f"{at}: $id is supported on the root schema only")
    if "$ref" in schema:
        if not isinstance(schema["$ref"], str):
            raise SchemaError(f"{at}: $ref must be a string")
        _pointer(root, schema["$ref"])
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not names or any(name not in _TYPES for name in names) or len(set(names)) != len(names):
            raise SchemaError(f"{at}: malformed type {schema['type']!r}")
    for key in _COUNTS:
        if key in schema and (isinstance(schema[key], bool) or not isinstance(schema[key], int) or schema[key] < 0):
            raise SchemaError(f"{at}: {key} must be a non-negative integer")
    for key in _BOUNDS:
        if key in schema and not _is_number(schema[key]):
            raise SchemaError(f"{at}: {key} must be a number")
    if "enum" in schema and not isinstance(schema["enum"], list):
        raise SchemaError(f"{at}: enum must be an array")
    if "uniqueItems" in schema and not isinstance(schema["uniqueItems"], bool):
        raise SchemaError(f"{at}: uniqueItems must be a boolean")
    if "required" in schema:
        required = schema["required"]
        if not isinstance(required, list) or not all(isinstance(k, str) for k in required) \
                or len(set(required)) != len(required):
            raise SchemaError(f"{at}: required must be an array of unique strings")
    if "dependentRequired" in schema:
        rows = schema["dependentRequired"]
        if not isinstance(rows, dict) or not all(
                isinstance(v, list) and all(isinstance(k, str) for k in v) for v in rows.values()):
            raise SchemaError(f"{at}: dependentRequired must map names to arrays of strings")
    patterns = [schema["pattern"]] if "pattern" in schema else []
    patterns += list(schema.get("patternProperties", {}) or {})
    for pattern in patterns:
        try:
            _regex(pattern)
        except (TypeError, re.error) as exc:
            raise SchemaError(f"{at}: invalid pattern {pattern!r}: {exc}") from None
    for key in _SCHEMA_MAPS:
        if key in schema:
            if not isinstance(schema[key], dict):
                raise SchemaError(f"{at}: {key} must be an object")
            for name, sub in schema[key].items():
                _check(sub, root, f"{at}/{key}/{name}", False)
    for key in _SCHEMA_LISTS:
        if key in schema:
            if not isinstance(schema[key], list) or (key != "prefixItems" and not schema[key]):
                raise SchemaError(f"{at}: {key} must be a non-empty array")
            for index, sub in enumerate(schema[key]):
                _check(sub, root, f"{at}/{key}/{index}", False)
    for key in _SCHEMA_ONE:
        if key in schema:
            _check(schema[key], root, f"{at}/{key}", False)


_REGEX_CACHE: Dict[str, "re.Pattern[str]"] = {}


def _regex(pattern: str) -> "re.Pattern[str]":
    compiled = _REGEX_CACHE.get(pattern)
    if compiled is None:
        compiled = _REGEX_CACHE[pattern] = re.compile(pattern)
    return compiled


def _types_text(names: List[str]) -> str:
    return ", ".join(repr(name) for name in names)


def _unexpected(keys: List[str]) -> str:
    return f"({', '.join(map(repr, keys))} {'was' if len(keys) == 1 else 'were'} unexpected)"


class Validator:
    """A validator for one static schema. The schema is checked once, when the validator is built."""

    def __init__(self, schema: Any) -> None:
        if isinstance(schema, Mapping) and not isinstance(schema, dict):
            schema = _thaw(schema)
        _check(schema, schema, "#", True)
        self.schema = schema

    @classmethod
    def check_schema(cls, schema: Any) -> None:
        """Raise ``SchemaError`` when ``schema`` is outside the supported vocabulary."""
        schema = _thaw(schema)
        _check(schema, schema, "#", True)

    def iter_errors(self, instance: Any) -> Iterator[ValidationError]:
        return self._errors(self.schema, instance, ())

    def validate(self, instance: Any) -> None:
        """Raise the first ``ValidationError`` in schema keyword order, if any."""
        for error in self._errors(self.schema, instance, ()):
            raise error

    def is_valid(self, instance: Any) -> bool:
        return next(self._errors(self.schema, instance, ()), None) is None

    # -- assertions -------------------------------------------------------------------------------------------------

    def _valid(self, schema: Any, instance: Any) -> bool:
        return next(self._errors(schema, instance, ()), None) is None

    def _errors(self, schema: Any, instance: Any, path: Tuple[Any, ...]) -> Iterator[ValidationError]:
        if schema is True:
            return
        if schema is False:
            yield ValidationError(f"False schema does not allow {instance!r}", path, validator="false")
            return
        for key, value in schema.items():
            check = _KEYWORDS.get(key)
            if check is not None:
                for error in check(self, value, instance, schema, path):
                    if not error.validator:
                        error.validator = key
                    yield error

    def _ref(self, ref, instance, schema, path):
        yield from self._errors(_pointer(self.schema, ref), instance, path)

    def _type(self, value, instance, schema, path):
        names = value if isinstance(value, list) else [value]
        if not any(_is_type(instance, name) for name in names):
            yield ValidationError(f"{instance!r} is not of type {_types_text(names)}", path)

    def _enum(self, value, instance, schema, path):
        if not any(equal(instance, item) for item in value):
            yield ValidationError(f"{instance!r} is not one of {value!r}", path)

    def _const(self, value, instance, schema, path):
        if not equal(instance, value):
            yield ValidationError(f"{value!r} was expected", path)

    def _min_length(self, value, instance, schema, path):
        if isinstance(instance, str) and len(instance) < value:
            yield ValidationError(f"{instance!r} is too short", path)

    def _max_length(self, value, instance, schema, path):
        if isinstance(instance, str) and len(instance) > value:
            yield ValidationError(f"{instance!r} is too long", path)

    def _pattern(self, value, instance, schema, path):
        if isinstance(instance, str) and not _regex(value).search(instance):
            yield ValidationError(f"{instance!r} does not match {value!r}", path)

    def _minimum(self, value, instance, schema, path):
        if _is_number(instance) and instance < value:
            yield ValidationError(f"{instance!r} is less than the minimum of {value!r}", path)

    def _maximum(self, value, instance, schema, path):
        if _is_number(instance) and instance > value:
            yield ValidationError(f"{instance!r} is greater than the maximum of {value!r}", path)

    def _exclusive_minimum(self, value, instance, schema, path):
        if _is_number(instance) and instance <= value:
            yield ValidationError(f"{instance!r} is less than or equal to the minimum of {value!r}", path)

    def _exclusive_maximum(self, value, instance, schema, path):
        if _is_number(instance) and instance >= value:
            yield ValidationError(f"{instance!r} is greater than or equal to the maximum of {value!r}", path)

    def _min_items(self, value, instance, schema, path):
        if isinstance(instance, list) and len(instance) < value:
            yield ValidationError(f"{instance!r} is too short", path)

    def _max_items(self, value, instance, schema, path):
        if isinstance(instance, list) and len(instance) > value:
            yield ValidationError(f"{instance!r} is too long", path)

    def _unique_items(self, value, instance, schema, path):
        if value and isinstance(instance, list) and not _unique(instance):
            yield ValidationError(f"{instance!r} has non-unique elements", path)

    def _prefix_items(self, value, instance, schema, path):
        if isinstance(instance, list):
            for index, (sub, item) in enumerate(zip(value, instance)):
                yield from self._errors(sub, item, path + (index,))

    def _items(self, value, instance, schema, path):
        if isinstance(instance, list):
            start = len(schema.get("prefixItems", ()))
            for index in range(start, len(instance)):
                yield from self._errors(value, instance[index], path + (index,))

    def _required(self, value, instance, schema, path):
        if isinstance(instance, dict):
            for name in value:
                if name not in instance:
                    yield ValidationError(f"{name!r} is a required property", path)

    def _dependent_required(self, value, instance, schema, path):
        if isinstance(instance, dict):
            for name, needed in value.items():
                if name in instance:
                    for each in needed:
                        if each not in instance:
                            yield ValidationError(f"{each!r} is a dependency of {name!r}", path)

    def _min_properties(self, value, instance, schema, path):
        if isinstance(instance, dict) and len(instance) < value:
            yield ValidationError(f"{instance!r} does not have enough properties", path)

    def _max_properties(self, value, instance, schema, path):
        if isinstance(instance, dict) and len(instance) > value:
            yield ValidationError(f"{instance!r} has too many properties", path)

    def _properties(self, value, instance, schema, path):
        if isinstance(instance, dict):
            for name, sub in value.items():
                if name in instance:
                    yield from self._errors(sub, instance[name], path + (name,))

    def _pattern_properties(self, value, instance, schema, path):
        if isinstance(instance, dict):
            for pattern, sub in value.items():
                regex = _regex(pattern)
                for name, item in instance.items():
                    if regex.search(name):
                        yield from self._errors(sub, item, path + (name,))

    def _additional_properties(self, value, instance, schema, path):
        if not isinstance(instance, dict):
            return
        extras = [name for name in instance if not _covered(schema, name)]
        if value is False:
            if extras:
                yield ValidationError(f"Additional properties are not allowed {_unexpected(extras)}", path)
            return
        for name in extras:
            yield from self._errors(value, instance[name], path + (name,))

    def _property_names(self, value, instance, schema, path):
        if isinstance(instance, dict):
            for name in instance:
                yield from self._errors(value, name, path)

    def _unevaluated_properties(self, value, instance, schema, path):
        if not isinstance(instance, dict):
            return
        evaluated = self._evaluated(schema, instance, top=True)
        rest = [name for name in instance if name not in evaluated]
        if value is False:
            if rest:
                yield ValidationError(f"Unevaluated properties are not allowed {_unexpected(rest)}", path)
            return
        for name in rest:
            yield from self._errors(value, instance[name], path + (name,))

    def _evaluated(self, schema: Any, instance: Dict[str, Any], top: bool = False) -> set:
        """The property names ``schema`` evaluates in ``instance`` (Draft 2020-12 annotation collection).

        Only applicators whose subschema is valid contribute, as the specification requires. ``top`` marks the schema
        that holds the ``unevaluatedProperties`` being computed: its own ``unevaluatedProperties`` is what is asked.
        A boolean schema evaluates nothing: ``true`` is valid but produces no annotations, so
        ``{"anyOf": [true], "unevaluatedProperties": false}`` still refuses every property.
        """
        if not isinstance(schema, dict):
            return set()
        names = {name for name in schema.get("properties", {}) if name in instance}
        names |= {name for name in instance if any(_regex(p).search(name) for p in schema.get("patternProperties", {}))}
        if "additionalProperties" in schema:
            names |= {name for name in instance if not _covered(schema, name)}
        if "unevaluatedProperties" in schema and not top:
            names |= set(instance)
        if "$ref" in schema:
            names |= self._evaluated(_pointer(self.schema, schema["$ref"]), instance)
        for key in ("allOf", "anyOf", "oneOf"):
            for sub in schema.get(key, ()):
                if self._valid(sub, instance):
                    names |= self._evaluated(sub, instance)
        if "if" in schema:
            if self._valid(schema["if"], instance):
                names |= self._evaluated(schema["if"], instance)
                if "then" in schema:
                    names |= self._evaluated(schema["then"], instance)
            elif "else" in schema:
                names |= self._evaluated(schema["else"], instance)
        return names

    def _all_of(self, value, instance, schema, path):
        for sub in value:
            yield from self._errors(sub, instance, path)

    def _first_errors(self, value, instance, path) -> List[Optional[ValidationError]]:
        return [next(self._errors(sub, instance, path), None) for sub in value]

    def _any_of(self, value, instance, schema, path):
        errors = self._first_errors(value, instance, path)
        if all(error is not None for error in errors):
            yield ValidationError(f"{instance!r} is not valid under any of the given schemas", path,
                                  context=errors)

    def _one_of(self, value, instance, schema, path):
        errors = self._first_errors(value, instance, path)
        matches = [index for index, error in enumerate(errors) if error is None]
        if not matches:
            yield ValidationError(f"{instance!r} is not valid under any of the given schemas", path,
                                  context=errors)
        elif len(matches) > 1:
            yield ValidationError(f"{instance!r} is valid under more than one of the given schemas", path)

    def _not(self, value, instance, schema, path):
        if self._valid(value, instance):
            yield ValidationError(f"{instance!r} should not be valid under {value!r}", path)

    def _if(self, value, instance, schema, path):
        if self._valid(value, instance):
            if "then" in schema:
                yield from self._errors(schema["then"], instance, path)
        elif "else" in schema:
            yield from self._errors(schema["else"], instance, path)


def _covered(schema: Mapping[str, Any], name: str) -> bool:
    """Whether ``properties`` or ``patternProperties`` of ``schema`` already apply to ``name``."""
    return name in schema.get("properties", {}) or any(
        _regex(pattern).search(name) for pattern in schema.get("patternProperties", {}))


def _thaw(value: Any) -> Any:
    """A plain ``dict``/``list`` copy of a read-only schema view (``MappingProxyType``, tuples)."""
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw(item) for item in value]
    return value


_KEYWORDS = {
    "$ref": Validator._ref,
    "type": Validator._type,
    "enum": Validator._enum,
    "const": Validator._const,
    "minLength": Validator._min_length,
    "maxLength": Validator._max_length,
    "pattern": Validator._pattern,
    "minimum": Validator._minimum,
    "maximum": Validator._maximum,
    "exclusiveMinimum": Validator._exclusive_minimum,
    "exclusiveMaximum": Validator._exclusive_maximum,
    "minItems": Validator._min_items,
    "maxItems": Validator._max_items,
    "uniqueItems": Validator._unique_items,
    "prefixItems": Validator._prefix_items,
    "items": Validator._items,
    "required": Validator._required,
    "dependentRequired": Validator._dependent_required,
    "minProperties": Validator._min_properties,
    "maxProperties": Validator._max_properties,
    "properties": Validator._properties,
    "patternProperties": Validator._pattern_properties,
    "additionalProperties": Validator._additional_properties,
    "propertyNames": Validator._property_names,
    "unevaluatedProperties": Validator._unevaluated_properties,
    "allOf": Validator._all_of,
    "anyOf": Validator._any_of,
    "oneOf": Validator._one_of,
    "not": Validator._not,
    "if": Validator._if,
}
# then/else are applied by ``if``; the annotations and $defs assert nothing.
assert set(_KEYWORDS) | _ANNOTATIONS | {"then", "else"} == SUPPORTED_KEYWORDS


def validate(instance: Any, schema: Any) -> None:
    """Check ``schema`` and validate ``instance`` against it (raises ``SchemaError`` or ``ValidationError``)."""
    Validator(schema).validate(instance)


__all__ = ["DRAFT_2020_12", "SUPPORTED_KEYWORDS", "SchemaError", "ValidationError", "Validator", "equal", "validate"]
