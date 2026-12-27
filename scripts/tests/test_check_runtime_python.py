"""The runtime gate (``scripts/check_runtime_python.py``) bites: negative controls on seeded plugin trees.

A gate that never fails proves nothing, so each failure class it claims is planted in a scratch tree and must be
reported: a lazy third-party import inside a function, a module that fails to import, an entry point that raises, a
floor guard that prints a traceback instead of one line, and an interpreter below the floor. The real tree passing is
``make empirica-runtime-check`` itself. Stdlib only.
"""
from __future__ import annotations

import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import check_runtime_python as gate  # noqa: E402

REAL_CORE = (gate.PLUGIN / "core" / "__init__.py").read_text(encoding="utf-8")
GUARD = REAL_CORE[:REAL_CORE.index("from .ports import")]


def seed(root: Path, files: dict[str, str]) -> Path:
    plugin = root / "plugins" / "empirica"
    for relative, text in {"core/__init__.py": GUARD, "hooks/ok.py": "print('{}')\n", **files}.items():
        path = plugin / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return plugin


class Gate(unittest.TestCase):
    def failures(self, files: dict[str, str], entry_points=("hooks/ok.py",)) -> list[str]:
        with tempfile.TemporaryDirectory() as scratch, tempfile.TemporaryDirectory() as home:
            plugin = seed(Path(scratch), files)
            with mock.patch.multiple(gate, ROOT=Path(scratch), PLUGIN=plugin, SEARCH=(plugin, plugin / "adapters"),
                                     ENTRY_POINTS=tuple(entry_points)):
                return gate.check(sys.executable, home)

    def test_a_clean_seeded_tree_passes(self):
        self.assertEqual(self.failures({"core/util.py": "import json\nfrom core import util\n"}), [])

    def test_a_lazy_third_party_import_is_reported_with_where_it_is(self):
        failures = self.failures({"adapters/x.py": "def later():\n    import jsonschema_not_here\n"})
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("'jsonschema_not_here' is not in its standard library", failures[0])
        self.assertIn("plugins/empirica/adapters/x.py:2", failures[0])

    def test_a_module_that_cannot_import_is_reported(self):
        failures = self.failures({"core/bad.py": "Read = int | 'x'\n"})
        self.assertTrue(any("import core.bad: TypeError" in line for line in failures), failures)

    def test_an_entry_point_that_raises_is_reported(self):
        failures = self.failures({"hooks/boom.py": "raise RuntimeError('boom')\n"}, ("hooks/ok.py", "hooks/boom.py"))
        self.assertTrue(any("hooks/boom.py raised: RuntimeError: boom" in line for line in failures), failures)

    def test_a_floor_guard_that_tracebacks_or_says_nothing_is_reported(self):
        for guard in ("PYTHON_FLOOR = (3, 9)\nimport sys\nif sys.version_info < PYTHON_FLOOR:\n    raise RuntimeError('old')\n",
                      "PYTHON_FLOOR = (3, 9)\n"):
            failures = self.failures({"core/__init__.py": guard})
            self.assertTrue(any("below the floor, the message is not one line" in line for line in failures),
                            (guard, failures))

    def test_an_interpreter_below_the_floor_is_refused(self):
        with mock.patch.object(gate, "_floor", return_value=(sys.version_info[0], sys.version_info[1] + 1)):
            failures = self.failures({})
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("below the floor", failures[0])

    def test_require_floor_fails_without_an_interpreter_at_the_floor(self):
        with mock.patch.object(gate, "_floor", return_value=(3, 0)), mock.patch.object(gate, "check", return_value=[]), \
                mock.patch("builtins.print"):
            self.assertEqual(gate.main([sys.executable, "--require-floor"]), 1)
            self.assertEqual(gate.main([sys.executable]), 0)

    def test_the_floor_is_read_from_the_plugin(self):
        self.assertEqual(gate._floor(), (3, 9))


if __name__ == "__main__":
    unittest.main()
