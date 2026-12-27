"""The standard-library validator (``core/json_schema.py``) agrees with the reference ``jsonschema`` (ADR-0074).

The runtime may import the standard library only, so ``jsonschema`` is a pinned dev tool here: the oracle. Every schema the
runtime validates against (the vendored v2 schemas and the public-tool schemas), every definition in it, and every JSON
fixture in the repository are validated by both, together with fixed-seed
mutations of each instance one of them accepts; any disagreement fails. The unit cases pin each supported keyword, and
the refusals pin that an unsupported keyword, a non-local ``$ref`` or a nested ``$id`` is refused when the validator is
built, never ignored.

Run: make check-core (or directly: PYTHONPATH=plugins/empirica .venv/bin/python plugins/empirica/tests/test_json_schema.py)
"""
from __future__ import annotations

import copy
import json
import random
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
REPO = PLUGIN.parents[1]
sys.path.insert(0, str(PLUGIN))

import jsonschema  # noqa: E402 - the reference implementation (the dev group in pyproject.toml)

from application import protocol  # noqa: E402
from core import json_schema  # noqa: E402

V2 = PLUGIN / "vendor/contracts/empirica/v2"
DOCUMENTS = ("request", "response", "state")
SEED = 20261227
MUTATIONS = 4
_VALUES = (None, True, False, 0, 1, 1.0, 1.5, -1, 10 ** 6, "", "x", "a" * 600, "sha256:" + "0" * 64, [], {}, [1], {"k": 1})


def _schemas() -> dict[str, dict]:
    return {name: json.loads((V2 / f"{name}.schema.json").read_text(encoding="utf-8")) for name in DOCUMENTS}


def _rooted(schema: dict, definition: str) -> dict:
    return {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": f"#/$defs/{definition}"}


def _instances() -> list:
    """Every object reachable (to depth 3) from every JSON fixture and golden in the repository, digest-substituted."""
    found: list = []

    def walk(node, depth):
        if depth > 3:
            return
        if isinstance(node, dict):
            found.append(node)
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)

    roots = [REPO / "contracts", PLUGIN / "tests", PLUGIN / "adapters"]
    for root in roots:
        for path in sorted(root.rglob("*.json")):
            if "node_modules" in path.parts:
                continue
            try:
                walk(protocol.stored(json.loads(path.read_text(encoding="utf-8"))), 0)
            except (UnicodeDecodeError, ValueError):
                continue
    unique = {json.dumps(item, sort_keys=True): item for item in found}
    return [unique[key] for key in sorted(unique)]


def _names(schema, defs, seen=()) -> set:
    """The property names a definition can declare, through ``$ref`` and applicators (to pick relevant instances)."""
    if not isinstance(schema, dict):
        return set()
    names = set(schema.get("properties", {}))
    ref = schema.get("$ref", "")
    if ref.startswith("#/$defs/") and ref not in seen:
        names |= _names(defs.get(ref[len("#/$defs/"):]), defs, seen + (ref,))
    for key in ("allOf", "anyOf", "oneOf"):
        for sub in schema.get(key, ()):
            names |= _names(sub, defs, seen)
    for key in ("if", "then", "else"):
        names |= _names(schema.get(key), defs, seen)
    return names


def _mutate(rng: random.Random, value):
    """One structural edit somewhere in ``value``: drop, replace or add a member or an item."""
    value = copy.deepcopy(value)
    nodes: list = []

    def collect(node):
        if isinstance(node, (dict, list)):
            nodes.append(node)
            for child in (node.values() if isinstance(node, dict) else node):
                collect(child)

    collect(value)
    node = rng.choice(nodes)
    if isinstance(node, dict) and node:
        key = rng.choice(sorted(node))
        choice = rng.randrange(3)
        if choice == 0:
            del node[key]
        elif choice == 1:
            node[key] = copy.deepcopy(rng.choice(_VALUES))
        else:
            node[rng.choice(("extra", "type", "kind", key + "_"))] = copy.deepcopy(rng.choice(_VALUES))
    elif isinstance(node, list) and node:
        index = rng.randrange(len(node))
        choice = rng.randrange(3)
        if choice == 0:
            del node[index]
        elif choice == 1:
            node[index] = copy.deepcopy(rng.choice(_VALUES))
        else:
            node.append(copy.deepcopy(node[index]))
    elif isinstance(node, dict):
        node["extra"] = 1
    else:
        node.append(None)
    return value


class AgreesWithReference(unittest.TestCase):
    """Accept/reject agreement with ``jsonschema.Draft202012Validator`` on the shipped schemas."""

    @classmethod
    def setUpClass(cls):
        instances = _instances()
        cls.instances = instances
        # Each document against every instance; each definition against the instances that share a property name
        # with it (an unrelated object is rejected trivially, and checking all of them only costs time).
        cls.pairs = []
        for name, schema in _schemas().items():
            cls.pairs.append((name, jsonschema.Draft202012Validator(schema), json_schema.Validator(schema), instances))
            for definition, body in schema["$defs"].items():
                rooted = _rooted(schema, definition)
                names = _names(body, schema["$defs"])
                relevant = [item for item in instances if not names or names & set(item)]
                cls.pairs.append((f"{name}#{definition}", jsonschema.Draft202012Validator(rooted),
                                  json_schema.Validator(rooted), relevant))

    def test_every_fixture_and_its_mutations_get_the_same_verdict(self):
        self.assertGreater(len(self.instances), 1000)
        rng = random.Random(SEED)
        disagreements, accepted = [], 0
        for label, reference, ours, instances in self.pairs:
            for item in instances:
                expected = reference.is_valid(item)
                accepted += expected
                if ours.is_valid(item) != expected:
                    disagreements.append((label, expected, item))
                if not expected:
                    continue
                for _ in range(MUTATIONS):
                    mutated = _mutate(rng, item)
                    expected_mutated = reference.is_valid(mutated)
                    if ours.is_valid(mutated) != expected_mutated:
                        disagreements.append((label, expected_mutated, mutated))
        self.assertEqual([(label, verdict, json.dumps(item)[:300]) for label, verdict, item in disagreements[:5]], [])
        self.assertGreater(accepted, 1000, "the fixtures must reach valid documents, or the mutations prove little")

    def test_the_first_error_names_the_same_keyword_and_path_for_single_failures(self):
        schema = {"type": "object", "required": ["a"], "additionalProperties": False,
                  "properties": {"a": {"type": "array", "items": {"type": "integer", "minimum": 0}}}}
        for instance in ({}, {"a": [1, -1]}, {"a": [1, "x"]}, {"a": [], "b": 1}, []):
            ours = next(json_schema.Validator(schema).iter_errors(instance))
            reference = next(jsonschema.Draft202012Validator(schema).iter_errors(instance))
            self.assertEqual((ours.validator, list(ours.absolute_path)),
                             (reference.validator, list(reference.absolute_path)), instance)


class ShippedSchemas(unittest.TestCase):
    def test_every_runtime_schema_builds(self):
        for name, schema in _schemas().items():
            json_schema.Validator(schema)
            for definition in schema["$defs"]:
                json_schema.Validator(_rooted(schema, definition))
        tools = json.loads((V2 / "public-tools.json").read_text(encoding="utf-8"))["schemas"]
        for group in tools.values():
            for schema in group.values():
                json_schema.Validator(schema)
                jsonschema.Draft202012Validator.check_schema(schema)

    def test_the_vocabulary_is_exactly_what_the_shipped_schemas_use_plus_their_neighbours(self):
        used: set[str] = set()

        def walk(node):
            if isinstance(node, dict):
                used.update(key for key in node if key in json_schema.SUPPORTED_KEYWORDS)
                for key, value in node.items():
                    if key in ("properties", "patternProperties", "$defs", "dependentRequired"):
                        for child in (value.values() if isinstance(value, dict) else ()):
                            walk(child)
                    elif key not in ("enum", "const", "required", "examples", "default"):
                        walk(value)
            elif isinstance(node, list):
                for child in node:
                    walk(child)

        for schema in _schemas().values():
            walk(schema)
        for group in json.loads((V2 / "public-tools.json").read_text(encoding="utf-8"))["schemas"].values():
            for schema in group.values():
                walk(schema)
        # Supported but unused by the runtime schemas today: neighbours of used keywords (the obligations and UI-view
        # contracts use the object ones), each pinned against the reference by a unit case below.
        spare = {"exclusiveMinimum", "exclusiveMaximum", "patternProperties", "minProperties", "dependentRequired",
                 "$comment", "default", "deprecated", "readOnly", "writeOnly"}
        self.assertEqual(json_schema.SUPPORTED_KEYWORDS - used, spare)


class Keywords(unittest.TestCase):
    """Each supported keyword, with the edge cases that differ between naive Python and JSON semantics."""

    def assertVerdicts(self, schema, cases):
        ours, reference = json_schema.Validator(schema), jsonschema.Draft202012Validator(schema)
        for instance, expected in cases:
            self.assertEqual(reference.is_valid(instance), expected, ("reference", schema, instance))
            self.assertEqual(ours.is_valid(instance), expected, (schema, instance))

    def test_types_treat_bool_as_not_a_number_and_integral_floats_as_integers(self):
        self.assertVerdicts({"type": "integer"}, [(1, True), (1.0, True), (1.5, False), (True, False), ("1", False)])
        self.assertVerdicts({"type": "number"}, [(1, True), (1.5, True), (False, False), (None, False)])
        self.assertVerdicts({"type": ["string", "null"]}, [("", True), (None, True), (0, False)])
        self.assertVerdicts({"type": "array"}, [([], True), ((), False), ({}, False)])
        self.assertVerdicts({"type": "object"}, [({}, True), ([], False)])
        self.assertVerdicts({"type": "boolean"}, [(True, True), (0, False)])

    def test_enum_const_and_unique_items_never_equate_booleans_with_numbers(self):
        self.assertVerdicts({"enum": [1, "a", [True]]}, [(1, True), (1.0, True), (True, False), ([1], False),
                                                         ([True], True), ("a", True)])
        self.assertVerdicts({"const": False}, [(False, True), (0, False)])
        self.assertVerdicts({"const": {"a": [1, 2]}}, [({"a": [1, 2]}, True), ({"a": [2, 1]}, False)])
        self.assertVerdicts({"uniqueItems": True}, [([1, True], True), ([1, 1.0], False), ([{"a": 1}, {"a": 1}], False),
                                                    ([[0], [False]], True)])

    def test_strings_count_code_points_and_patterns_search(self):
        self.assertVerdicts({"minLength": 2, "maxLength": 3}, [("é" * 2, True), ("a", False), ("abcd", False), (5, True)])
        self.assertVerdicts({"pattern": "b"}, [("abc", True), ("ac", False), (1, True)])
        self.assertVerdicts({"pattern": "^[a-z]+$"}, [("abc\n", True), ("ab1", False)])

    def test_numeric_bounds(self):
        self.assertVerdicts({"minimum": 1, "maximum": 3}, [(1, True), (3.0, True), (0.5, False), (4, False), ("9", True)])
        self.assertVerdicts({"exclusiveMinimum": 1, "exclusiveMaximum": 3}, [(1, False), (2, True), (3, False)])

    def test_arrays(self):
        self.assertVerdicts({"prefixItems": [{"type": "string"}, {"type": "integer"}], "items": False},
                            [(["a", 1], True), (["a"], True), (["a", 1, 2], False), ([1], False)])
        self.assertVerdicts({"items": {"type": "integer"}, "minItems": 1, "maxItems": 2},
                            [([1], True), ([], False), ([1, 2, 3], False), ([1, "x"], False)])

    def test_objects(self):
        self.assertVerdicts({"properties": {"a": {"type": "integer"}}, "patternProperties": {"^x-": {"type": "string"}},
                             "additionalProperties": {"type": "boolean"}, "required": ["a"],
                             "minProperties": 1, "maxProperties": 3},
                            [({"a": 1}, True), ({"a": 1, "x-k": "v", "z": True}, True), ({"a": 1, "x-k": 1}, False),
                             ({"a": 1, "z": 1}, False), ({}, False), ({"a": 1, "b": True, "c": True, "d": True}, False)])
        self.assertVerdicts({"propertyNames": {"pattern": "^[a-z]+$"}}, [({"ab": 1}, True), ({"A": 1}, False)])
        self.assertVerdicts({"dependentRequired": {"a": ["b"]}}, [({"a": 1, "b": 2}, True), ({"a": 1}, False),
                                                                  ({"b": 1}, True)])

    def test_applicators(self):
        self.assertVerdicts({"allOf": [{"minimum": 1}, {"maximum": 2}]}, [(1, True), (3, False)])
        self.assertVerdicts({"anyOf": [{"type": "string"}, {"minimum": 5}]}, [("a", True), (5, True), (1, False)])
        self.assertVerdicts({"oneOf": [{"type": "integer"}, {"minimum": 2}]}, [(1, True), (2.5, True), (3, False)])
        self.assertVerdicts({"not": {"type": "null"}}, [(None, False), (0, True)])
        self.assertVerdicts({"if": {"properties": {"k": {"const": "a"}}}, "then": {"required": ["a"]},
                             "else": {"required": ["b"]}},
                            [({"k": "a", "a": 1}, True), ({"k": "a"}, False), ({"k": "z", "b": 1}, True), ({}, False)])
        self.assertVerdicts(True, [(1, True)])
        self.assertVerdicts(False, [(1, False)])

    def test_unevaluated_properties_see_through_ref_all_of_and_valid_branches_only(self):
        defs = {"open": {"type": "object", "properties": {"a": {"type": "integer"}}}}
        self.assertVerdicts({"$defs": defs, "$ref": "#/$defs/open", "unevaluatedProperties": False},
                            [({"a": 1}, True), ({"a": 1, "b": 2}, False)])
        self.assertVerdicts({"$defs": defs, "allOf": [{"$ref": "#/$defs/open"}, {"properties": {"b": True}}],
                             "unevaluatedProperties": False},
                            [({"a": 1, "b": 2}, True), ({"a": 1, "c": 2}, False)])
        self.assertVerdicts({"anyOf": [{"properties": {"a": {"type": "integer"}}, "required": ["a"]},
                                       {"properties": {"b": True}, "required": ["b"]}],
                             "unevaluatedProperties": False},
                            [({"a": 1}, True), ({"b": 1}, True), ({"a": "x", "b": 1}, False)])
        self.assertVerdicts({"if": {"properties": {"k": {"const": 1}}}, "then": {"properties": {"t": True}},
                             "else": {"properties": {"e": True}}, "unevaluatedProperties": False},
                            # a failed ``if`` evaluates nothing, so ``k`` itself is then unevaluated; an absent ``k``
                            # passes ``if`` vacuously, so ``then`` applies and ``e`` is unevaluated
                            [({"k": 1, "t": 0}, True), ({"k": 1, "e": 0}, False), ({"k": 2, "e": 0}, False),
                             ({"t": 0}, True), ({"e": 0}, False)])
        self.assertVerdicts({"patternProperties": {"^p": True}, "unevaluatedProperties": {"type": "integer"}},
                            [({"px": "s", "q": 1}, True), ({"q": "s"}, False)])

    def test_a_read_only_schema_view_is_accepted(self):
        self.assertFalse(json_schema.Validator(protocol.request_schema()).is_valid({}))


class BooleanSubschemas(unittest.TestCase):
    """A ``true`` subschema is valid but evaluates no property, so it never satisfies ``unevaluatedProperties``."""

    def test_true_in_an_applicator_evaluates_nothing(self):
        for schema in ({"anyOf": [True], "unevaluatedProperties": False},
                       {"oneOf": [{"type": "string"}, True], "unevaluatedProperties": False},
                       {"allOf": [True], "unevaluatedProperties": False},
                       {"if": {"type": "object"}, "then": True, "unevaluatedProperties": False},
                       {"$defs": {"t": True}, "$ref": "#/$defs/t", "unevaluatedProperties": False}):
            ours, reference = json_schema.Validator(schema), jsonschema.Draft202012Validator(schema)
            for instance in ({}, {"a": 1}):
                with self.subTest(schema=schema, instance=instance):
                    self.assertEqual(ours.is_valid(instance), reference.is_valid(instance))


def _random_schema(rng: random.Random, depth: int = 0):
    """A schema over the supported vocabulary, nested up to three applicators deep."""
    values = _RANDOM_VALUES
    if depth > 2 or rng.randrange(12) == 11:
        return rng.choice([
            {"type": rng.choice(["null", "boolean", "integer", "number", "string", "array", "object"])},
            {"enum": rng.sample(values[:12], 3)}, {"const": rng.choice(values)}, {"minimum": 1},
            {"exclusiveMaximum": 1}, {"minLength": 1}, {"pattern": "^a"}, {"required": ["a"]}, {"minItems": 1},
            {"uniqueItems": True}, {"maxProperties": 1}, {"dependentRequired": {"a": ["b"]}}, True, False])
    sub = lambda: _random_schema(rng, depth + 1)  # noqa: E731
    return rng.choice([
        lambda: {"allOf": [sub(), sub()]}, lambda: {"anyOf": [sub(), sub()]}, lambda: {"oneOf": [sub(), sub()]},
        lambda: {"not": sub()}, lambda: {"if": sub(), "then": sub(), "else": sub()},
        lambda: {"properties": {"a": sub(), "b": sub()}, "additionalProperties": rng.choice([False, sub()])},
        lambda: {"properties": {"a": sub()}, "anyOf": [sub(), {"properties": {"b": True}}],
                 "unevaluatedProperties": rng.choice([False, sub()])},
        lambda: {"patternProperties": {"^x": sub()}, "unevaluatedProperties": False, "allOf": [sub()]},
        lambda: {"prefixItems": [sub()], "items": sub()}, lambda: {"propertyNames": sub()},
        lambda: ({"$defs": {"x": sub()}, "$ref": "#/$defs/x", "unevaluatedProperties": False} if depth == 0
                 else sub()),
    ])()


_RANDOM_VALUES = [None, True, False, 0, 1, 1.0, 2, -1, 1.5, "", "a", "ab", "B", [], [1], [1, 1], [1, "a"], {},
                  {"a": 1}, {"b": "x"}, {"a": 1, "b": 2}, {"x-1": True}]


class RandomSchemas(unittest.TestCase):
    """The shipped schemas exercise only the combinations they contain; random schemas over the whole supported
    vocabulary (fixed seed) find the rest. This is how the boolean-subschema divergence above was found."""

    def test_random_schemas_agree_with_the_reference(self):
        rng = random.Random(SEED)
        disagreements = []
        for _ in range(1500):
            schema = _random_schema(rng)
            try:
                ours = json_schema.Validator(schema)
            except json_schema.SchemaError:
                continue
            reference = jsonschema.Draft202012Validator(schema)
            disagreements += [(schema, value) for value in _RANDOM_VALUES
                              if ours.is_valid(value) != reference.is_valid(value)]
        self.assertEqual(disagreements[:3], [])


class Errors(unittest.TestCase):
    def test_a_failed_alternative_keeps_each_branch_first_error_for_diagnosis(self):
        schema = {"oneOf": [{"properties": {"t": {"const": "a"}, "n": {"type": "integer"}}},
                            {"properties": {"t": {"const": "b"}}}]}
        with self.assertRaises(json_schema.ValidationError) as caught:
            json_schema.Validator(schema).validate({"t": "a", "n": "x"})
        error = caught.exception
        self.assertEqual(error.validator, "oneOf")
        self.assertEqual([(sub.validator, sub.absolute_path) for sub in error.context],
                         [("type", ("n",)), ("const", ("t",))])

    def test_the_messages_name_the_failure(self):
        cases = [({"required": ["run_id"]}, {}, "'run_id' is a required property"),
                 ({"additionalProperties": False}, {"x": 1}, "Additional properties are not allowed ('x' was unexpected)"),
                 ({"type": "string"}, 1, "1 is not of type 'string'"),
                 ({"enum": ["a"]}, "b", "'b' is not one of ['a']")]
        for schema, instance, message in cases:
            with self.assertRaises(json_schema.ValidationError) as caught:
                json_schema.validate(instance, schema)
            self.assertEqual(caught.exception.message, message)
            self.assertEqual(str(caught.exception), message)


class Refusals(unittest.TestCase):
    """What the validator does not implement is refused when it is built, so it can never pass silently."""

    def assertRefused(self, schema, text):
        with self.assertRaises(json_schema.SchemaError) as caught:
            json_schema.Validator(schema)
        self.assertIn(text, str(caught.exception))

    def test_unsupported_keywords_are_refused_wherever_they_appear(self):
        for keyword, value in (("format", "date-time"), ("contains", {}), ("multipleOf", 2), ("$anchor", "a"),
                               ("dependentSchemas", {}), ("$dynamicRef", "#a"), ("unevaluatedItems", False)):
            self.assertRefused({keyword: value}, repr(keyword))
            self.assertRefused({"properties": {"a": {"items": {keyword: value}}}}, repr(keyword))
            self.assertRefused({"$defs": {"d": {"anyOf": [{keyword: value}]}}}, repr(keyword))

    def test_non_local_references_nested_ids_and_other_drafts_are_refused(self):
        self.assertRefused({"$ref": "https://example.com/s.json#/$defs/a"}, "local JSON-pointer")
        self.assertRefused({"$ref": "#/$defs/missing"}, "unresolvable")
        self.assertRefused({"properties": {"a": {"$id": "https://example.com/a"}}}, "$id")
        self.assertRefused({"$schema": "http://json-schema.org/draft-07/schema#"}, "2020-12")

    def test_malformed_keyword_values_are_refused(self):
        for schema in ({"type": "text"}, {"type": []}, {"minLength": -1}, {"minLength": True}, {"maximum": "1"},
                       {"required": ["a", "a"]}, {"enum": "a"}, {"pattern": "("}, {"anyOf": []}, {"properties": []},
                       {"uniqueItems": 1}, {"dependentRequired": {"a": "b"}}, 7):
            with self.assertRaises(json_schema.SchemaError, msg=schema):
                json_schema.Validator(schema)
            with self.assertRaises(jsonschema.SchemaError, msg=("reference", schema)):
                jsonschema.Draft202012Validator.check_schema(schema)


if __name__ == "__main__":
    unittest.main()
