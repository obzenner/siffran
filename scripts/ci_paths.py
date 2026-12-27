#!/usr/bin/env python3
"""Name the CI jobs a change needs, from its changed paths (``make ci-paths``, the first job of the PR workflow).

Reads repository-relative paths, one per line, on stdin and prints one ``<job>=true|false`` line per job, the format
``$GITHUB_OUTPUT`` takes; the reason for each selection goes to stderr. The fast Linux amd64 gate (``make check-ci``:
static, core, evidence, observer, claude) is not named here: it runs for every change, because the core suite reads
the docs too. The jobs this selects are the extra ones:

- ``platforms``: the same gate on Linux arm64 and macOS;
- ``pi``: the Pi suite (Node);
- ``ui``: the observer-UI suite (Node, the UI toolchain);
- ``docker``: the live Docker qualification on Linux runners.

The rule fails closed. A path is inert for a job only when a rule below says so: documentation (``doc/``, the
top-level Markdown files, ``LICENSE``) selects no extra job, and a path under the UI selects only ``ui``. Every other
path selects ``platforms``, ``pi`` and ``ui``; one of the sandbox paths also selects ``docker``; and a path that
defines the CI itself (the workflows, the Makefile, the dev environment's pins, the suite runner, this script) selects
every job. No paths at all, or ``--all``, selects every job. Standard library only.
"""
from __future__ import annotations

import argparse
import sys

JOBS = ("platforms", "pi", "ui", "docker")
# Paths that define how the checks run: a change here can change any job's verdict.
GLOBAL_FILES = frozenset({
    "Makefile", "pyproject.toml", "uv.lock", ".python-version", ".node-version", "package.json", "package-lock.json",
    "scripts/run_suites.py", "scripts/ci_paths.py", "scripts/install_tools.py", "scripts/tools.json",
})
GLOBAL_PREFIXES = (".github/",)
DOC_FILES = frozenset({"LICENSE"})
DOC_PREFIXES = ("doc/",)
UI_PREFIXES = ("plugins/empirica/ui/",)
# What the five-probe qualification, the install and the preflight import or run beyond the generic modules they own.
DOCKER_FILES = frozenset({
    "scripts/generic_docker_qualify.py", "scripts/generic_docker_install.py",
    "plugins/empirica/core/spike_plan.py", "plugins/empirica/core/canonical.py", "plugins/empirica/core/freshness.py",
    "plugins/empirica/application/generic_spike.py", "plugins/empirica/adapters/state/fsio.py",
})
DOCKER_PREFIXES = (
    "plugins/empirica/adapters/sandbox/", "contracts/empirica-docker-spike/", "plugins/empirica/skills/empirica-preflight/",
)


def jobs_for(path: str) -> tuple[set[str], str]:
    """The extra jobs one changed path selects, and why."""
    if path in GLOBAL_FILES or path.startswith(GLOBAL_PREFIXES):
        return set(JOBS), "defines how the checks run"
    if path in DOC_FILES or path.startswith(DOC_PREFIXES) or ("/" not in path and path.endswith(".md")):
        return set(), "documentation"
    if path.startswith(UI_PREFIXES):
        return {"ui"}, "the observer UI"
    if path in DOCKER_FILES or path.startswith(DOCKER_PREFIXES):
        return {"platforms", "pi", "ui", "docker"}, "the Docker sandbox"
    return {"platforms", "pi", "ui"}, "code no narrower rule covers"


def select(paths: list[str]) -> tuple[dict[str, bool], list[str]]:
    if not paths:
        return {job: True for job in JOBS}, ["no changed paths: every job (fail closed)"]
    selected: set[str] = set()
    reasons = []
    for path in paths:
        jobs, why = jobs_for(path)
        selected |= jobs
        reasons.append(f"{path}: {why} -> {', '.join(sorted(jobs)) or 'the amd64 gate only'}")
    return {job: job in selected for job in JOBS}, reasons


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Name the CI jobs a change needs, from its changed paths on stdin.")
    parser.add_argument("--all", action="store_true", help="select every job without reading stdin")
    args = parser.parse_args(argv)
    if args.all:
        chosen, reasons = {job: True for job in JOBS}, ["--all: every job"]
    else:
        chosen, reasons = select([line.strip() for line in sys.stdin if line.strip()])
    for line in reasons:
        print(line, file=sys.stderr)
    for job in JOBS:
        print(f"{job}={'true' if chosen[job] else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
