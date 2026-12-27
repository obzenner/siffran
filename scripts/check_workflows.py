#!/usr/bin/env python3
"""Check the GitHub Actions definitions against this repository (``make workflow-check``, with actionlint).

actionlint checks the workflow language; this checks what only the repository knows, over every ``*.yml`` under
``.github/workflows`` and ``.github/actions``:

1. every remote ``uses:`` pins a full 40-hex commit and names its release in a trailing comment
   (``owner/repo@<sha> # v1.2.3``); a local ``uses: ./path`` names an action directory or workflow that exists;
2. every ``make <target>`` a step runs names a target the Makefile defines, so a renamed target cannot leave CI
   calling nothing;
3. every ``.github/scripts/<file>`` a step runs exists and is executable;
4. every workflow declares top-level ``permissions:``, and every job that runs steps has ``timeout-minutes:``
   (a job that calls a reusable workflow cannot, and is held by the called workflow's own limits).

Line-based on purpose: the files are this repository's own, written in one style (two-space indent, ``jobs:`` and
``permissions:`` at the top level); a file this cannot read that way is reported, not passed. Standard library only.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)(.*)$")
PINNED = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")
RELEASE_COMMENT = re.compile(r"^\s+#\s*v\d")
OPTION_ARGUMENT = {"-C", "-f", "-I", "-o", "-W"}  # make options whose value is the next word
OPERATORS = {"|", "||", "&&", ";", "(", ")", "!", "then", "do", "else"}
SCRIPT = re.compile(r"\.github/scripts/[A-Za-z0-9_.-]+")
RULE = re.compile(r"^([A-Za-z0-9_.%/-]+(?:[ \t]+[A-Za-z0-9_.%/-]+)*)[ \t]*::?(?!=)", re.M)
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")


def makefile_targets(makefile: Path) -> set[str]:
    targets: set[str] = set()
    for match in RULE.finditer(makefile.read_text(encoding="utf-8")):
        targets.update(name for name in match.group(1).split() if not name.startswith("."))
    return targets


RUN = re.compile(r"^(\s*)(?:-\s+)?run:\s*(.*)$")


def run_text(lines: list[str]) -> str:
    """Only what steps run: each ``run:`` value, a block scalar's more-indented lines included; prose never counts."""
    out = []
    block_indent = None
    for line in lines:
        if block_indent is not None:
            if not line.strip() or len(line) - len(line.lstrip()) > block_indent:
                out.append(line)
                continue
            block_indent = None
        run = RUN.match(line)
        if run is None:
            continue
        value = run.group(2).strip()
        if value[:1] in {"|", ">"}:
            block_indent = len(run.group(1))
        else:
            out.append(value)
    return "\n".join(out)


def make_targets_called(text: str) -> list[str]:
    """The targets of each ``make`` command: the words after it, up to a shell operator, that are not an option (or an
    option's value), a ``VAR=value`` or a variable (quoted values stay one word, as the shell reads them)."""
    called = []
    for line in text.splitlines():
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = "#"
        try:
            words = list(lexer)
        except ValueError:
            continue
        for index, word in enumerate(words):
            if word != "make" or (index and words[index - 1] not in OPERATORS):
                continue
            skip = False
            for argument in words[index + 1:]:
                if argument in OPERATORS or set(argument) <= set("|&;()<>"):
                    break
                if skip:
                    skip = False
                elif argument in OPTION_ARGUMENT:
                    skip = True
                elif not argument.startswith(("-", "$")) and "=" not in argument:
                    called.append(argument)
    return called


def check_file(path: Path, root: Path, targets: set[str]) -> list[str]:
    where = path.relative_to(root)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    problems = []
    for number, line in enumerate(lines, 1):
        used = USES.match(line)
        if used is None:
            continue
        ref, rest = used.group(1).strip("'\""), used.group(2)
        if ref.startswith("./"):
            local = root / ref[2:]
            if not ((local / "action.yml").is_file() or (local.suffix in {".yml", ".yaml"} and local.is_file())):
                problems.append(f"{where}:{number}: local action {ref} does not exist")
        elif ref.startswith("docker://"):
            problems.append(f"{where}:{number}: {ref}: docker actions are not used here")
        elif PINNED.match(ref) is None or RELEASE_COMMENT.match(rest) is None:
            problems.append(f"{where}:{number}: {ref} must pin a 40-hex commit with a `# vX` release comment")
    for target in make_targets_called(run_text(lines)):
        if target not in targets:
            problems.append(f"{where}: runs `make {target}`, which the Makefile does not define")
    for script in sorted(set(SCRIPT.findall(run_text(lines)))):
        candidate = root / script
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            problems.append(f"{where}: runs {script}, which is missing or not executable")
    if path.parent.name == "workflows":
        if not any(line.startswith("permissions:") for line in lines):
            problems.append(f"{where}: declares no top-level permissions:")
        problems += check_jobs(where, lines)
    return problems


def check_jobs(where: Path, lines: list[str]) -> list[str]:
    try:
        start = lines.index("jobs:")
    except ValueError:
        return [f"{where}: has no top-level jobs:"]
    jobs: dict[str, list[str]] = {}
    current = None
    for line in lines[start + 1:]:
        if line and not line.startswith(" ") and not line.startswith("#"):
            break
        job = JOB.match(line)
        if job:
            current = job.group(1)
            jobs[current] = []
        elif current is not None:
            jobs[current].append(line)
    if not jobs:
        return [f"{where}: no jobs could be read under jobs:"]
    problems = []
    for name, body in jobs.items():
        keys = {line.split(":", 1)[0].strip() for line in body if re.match(r"^    [A-Za-z_-]+:", line)}
        if "uses" in keys:
            continue
        if "timeout-minutes" not in keys:
            problems.append(f"{where}: job {name} has no timeout-minutes:")
    return problems


def check(root: Path) -> list[str]:
    targets = makefile_targets(root / "Makefile")
    files = sorted([*(root / ".github" / "workflows").glob("*.yml"), *(root / ".github" / "actions").glob("**/*.yml")])
    if not files:
        return [f"{root}: no workflows under .github/workflows"]
    problems = []
    for path in files:
        problems += check_file(path, root, targets)
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check the GitHub Actions definitions against this repository.")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    problems = check(args.root.resolve())
    for line in problems:
        print(line, file=sys.stderr)
    if problems:
        return 1
    print("workflows: actions pinned, make targets and scripts exist, permissions and time limits declared")
    return 0


if __name__ == "__main__":
    sys.exit(main())
