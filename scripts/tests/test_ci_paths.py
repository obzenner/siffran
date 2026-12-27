#!/usr/bin/env python3
"""The CI path classifier: which extra jobs a change selects, failing closed, and its output through ``make ci-paths``."""
from __future__ import annotations

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import ci_paths  # noqa: E402

ALL = {job: True for job in ci_paths.JOBS}
NONE = {job: False for job in ci_paths.JOBS}


def chosen(*paths: str) -> dict[str, bool]:
    return ci_paths.select(list(paths))[0]


class SelectionTests(unittest.TestCase):
    def test_no_paths_selects_every_job(self):
        self.assertEqual(chosen(), ALL)

    def test_documentation_selects_no_extra_job(self):
        self.assertEqual(chosen("doc/testing.md", "README.md", "IDEA.md", "LICENSE", "doc/images/run-dark.png"), NONE)

    def test_markdown_below_the_root_is_not_documentation(self):
        # a skill or agent definition is code the suites read
        self.assertEqual(chosen("plugins/empirica/skills/empirica/SKILL.md"),
                         {"platforms": True, "pi": True, "ui": True, "docker": False})

    def test_the_ui_selects_only_the_ui_suite(self):
        self.assertEqual(chosen("plugins/empirica/ui/app/geometry.js", "doc/hosts.md"), {**NONE, "ui": True})

    def test_other_code_selects_platforms_pi_and_ui_but_not_docker(self):
        self.assertEqual(chosen("plugins/empirica/core/observer.py"),
                         {"platforms": True, "pi": True, "ui": True, "docker": False})

    def test_an_unknown_path_fails_closed_to_the_code_jobs(self):
        self.assertEqual(chosen("somewhere/new.txt"), {"platforms": True, "pi": True, "ui": True, "docker": False})

    def test_the_sandbox_selects_docker_too(self):
        for path in ("plugins/empirica/adapters/sandbox/generic_authority.py", "scripts/generic_docker_qualify.py",
                     "contracts/empirica-docker-spike/v1/support-contract.json",
                     "plugins/empirica/skills/empirica-preflight/scripts/preflight.py"):
            with self.subTest(path=path):
                self.assertEqual(chosen(path), ALL)

    def test_what_defines_the_checks_selects_every_job(self):
        for path in ("Makefile", "uv.lock", ".python-version", ".node-version", ".github/workflows/pr.yml",
                     "scripts/run_suites.py", "scripts/ci_paths.py", "scripts/tools.json"):
            with self.subTest(path=path):
                self.assertEqual(chosen(path), ALL)

    def test_selection_is_the_union_over_paths(self):
        self.assertEqual(chosen("doc/x.md", "plugins/empirica/ui/a.js", "scripts/generic_docker_install.py"), ALL)

    def test_every_named_file_and_prefix_exists(self):
        # a rule naming a path that was renamed away would silently stop selecting its job
        for name in sorted(ci_paths.GLOBAL_FILES | ci_paths.DOCKER_FILES | ci_paths.DOC_FILES):
            with self.subTest(file=name):
                self.assertTrue((ROOT / name).is_file(), name)
        for prefix in (*ci_paths.GLOBAL_PREFIXES, *ci_paths.DOC_PREFIXES, *ci_paths.UI_PREFIXES,
                       *ci_paths.DOCKER_PREFIXES):
            with self.subTest(prefix=prefix):
                self.assertTrue((ROOT / prefix).is_dir(), prefix)


class ThroughMakeTests(unittest.TestCase):
    """The workflow appends ``make --no-print-directory ci-paths`` output to $GITHUB_OUTPUT: it must be exactly the
    job lines, with the reasons on stderr."""

    def run_make(self, stdin: str, *args: str) -> subprocess.CompletedProcess:
        make = shutil.which("make")
        self.assertIsNotNone(make, "make is not on PATH")
        return subprocess.run([make, "--no-print-directory", "-C", str(ROOT), "ci-paths", *args], input=stdin,
                              capture_output=True, text=True, timeout=60, check=False)

    def test_stdout_is_exactly_the_job_lines(self):
        done = self.run_make("plugins/empirica/ui/app/list.js\n\ndoc/testing.md\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "platforms=false\npi=false\nui=true\ndocker=false\n")
        self.assertIn("plugins/empirica/ui/app/list.js: the observer UI", done.stderr)

    def test_all_selects_every_job_without_stdin(self):
        done = self.run_make("", "ALL=1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "platforms=true\npi=true\nui=true\ndocker=true\n")


if __name__ == "__main__":
    unittest.main()
