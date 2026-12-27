#!/usr/bin/env python3
"""The workflow validator: the committed .github passes, and each rule fails on a seeded tree that breaks only it."""
from __future__ import annotations

import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_workflows  # noqa: E402

SHA = "0123456789abcdef0123456789abcdef01234567"
GOOD = f"""\
name: t
on: [push]
permissions:
  contents: read
jobs:
  build:
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@{SHA} # v7.0.1
      - uses: ./.github/actions/local
      - name: prose that says make nothing is not a call
        run: make check DIR="$(command -v x)" | tee out
      - run: |
          set -eu
          .github/scripts/tool.sh
          if true; then make -C . lint; fi  # make ghost
  call:
    uses: ./.github/workflows/other.yml
"""


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        (self.root / "Makefile").write_text("check: lint ## x\n\t@true\nlint:\n\t@true\n.PHONY: check\n")
        (self.root / ".github" / "workflows").mkdir(parents=True)
        (self.root / ".github" / "actions" / "local").mkdir(parents=True)
        (self.root / ".github" / "actions" / "local" / "action.yml").write_text("runs:\n  using: composite\n")
        (self.root / ".github" / "workflows" / "other.yml").write_text(
            "on: workflow_call\npermissions: {}\njobs:\n  a:\n    runs-on: x\n    timeout-minutes: 1\n")
        script = self.root / ".github" / "scripts" / "tool.sh"
        script.parent.mkdir()
        script.write_text("#!/bin/sh\n")
        script.chmod(0o755)

    def problems(self, workflow: str) -> list[str]:
        (self.root / ".github" / "workflows" / "t.yml").write_text(textwrap.dedent(workflow))
        return check_workflows.check(self.root)

    def test_the_committed_workflows_pass(self):
        self.assertEqual(check_workflows.check(ROOT), [])

    def test_a_well_formed_tree_passes(self):
        self.assertEqual(self.problems(GOOD), [])

    def test_an_action_by_tag_or_without_its_release_comment_fails(self):
        for bad in ("actions/checkout@v7", f"actions/checkout@{SHA}", f"actions/checkout@{SHA[:7]} # v7"):
            with self.subTest(uses=bad):
                found = self.problems(GOOD.replace(f"actions/checkout@{SHA} # v7.0.1", bad))
                self.assertEqual(len(found), 1, found)
                self.assertIn("must pin a 40-hex commit", found[0])

    def test_a_missing_local_action_fails(self):
        found = self.problems(GOOD.replace("./.github/actions/local", "./.github/actions/gone"))
        self.assertEqual(len(found), 1, found)
        self.assertIn("local action ./.github/actions/gone does not exist", found[0])

    def test_an_undefined_make_target_fails_but_prose_and_comments_do_not(self):
        found = self.problems(GOOD.replace("make -C . lint", "make -C . lint-renamed"))
        self.assertEqual(found, [f"{Path('.github/workflows/t.yml')}: runs `make lint-renamed`, which the Makefile "
                                 "does not define"])

    def test_a_missing_or_non_executable_script_fails(self):
        (self.root / ".github" / "scripts" / "tool.sh").chmod(0o644)
        found = self.problems(GOOD)
        self.assertEqual(len(found), 1, found)
        self.assertIn(".github/scripts/tool.sh, which is missing or not executable", found[0])

    def test_a_job_without_a_time_limit_fails_unless_it_calls_a_workflow(self):
        found = self.problems(GOOD.replace("    timeout-minutes: 5\n", ""))
        self.assertEqual(found, [f"{Path('.github/workflows/t.yml')}: job build has no timeout-minutes:"])

    def test_a_workflow_without_permissions_fails(self):
        found = self.problems(GOOD.replace("permissions:\n  contents: read\n", ""))
        self.assertEqual(found, [f"{Path('.github/workflows/t.yml')}: declares no top-level permissions:"])


class MakeCallTests(unittest.TestCase):
    def test_targets_are_the_words_that_are_not_options_or_assignments(self):
        text = 'make a B=1 | tee y\nfoo && make -C d b c # make z\necho make q\n(make r)\nmake "$X"\nmake --no-print-directory s'
        self.assertEqual(check_workflows.make_targets_called(text), ["a", "b", "c", "r", "s"])


if __name__ == "__main__":
    unittest.main()
