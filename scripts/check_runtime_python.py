#!/usr/bin/env python3
"""Check that Empirica's runtime starts on a stock interpreter with the standard library only (ADR-0074).

The hosts launch Empirica as a bare ``python3``: on macOS a host started from the Dock, Finder or Spotlight finds
``/usr/bin/python3``, which is Python 3.9. Nothing installs packages for Empirica's users. For each interpreter given,
this check runs, under ``-I -S`` (no site-packages, no user path, no environment):

1. the interpreter's version, which must be at least the floor ``core.PYTHON_FLOOR``;
2. an import of every runtime module (``plugins/empirica`` outside the tests, and the vendored obligations), each in
   the same process, so a module that needs a newer Python or a third-party package fails here;
3. every name any runtime module imports, at any depth (inside functions too), resolved either inside the plugin or as
   a module of that interpreter's standard library: a lazy third-party import fails here before it fails a user;
4. every host entry point (the hooks, the MCP server, the bridges, the observer CLI) started once on an empty request,
   which must answer without a Python traceback;
5. a negative control: the same interpreter, told it is one minor version below the floor, prints exactly one line
   naming the interpreter and its version, and no traceback.

Stdlib only; run it with any Python. ``--require-floor`` also requires one interpreter whose version *is* the floor, so
the floor itself is proven, not just a newer Python.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "empirica"
EXCLUDED_PARTS = {"tests", "test", "node_modules", "__pycache__", "ui"}
ENTRY_POINTS = (
    *sorted(str(p.relative_to(PLUGIN)) for p in (PLUGIN / "hooks").glob("*.py")),
    "adapters/mcp_server.py",
    "adapters/bridge.py",
    "adapters/pi/bridge.py",
    "adapters/pi/private_bridge.py",
    "adapters/observer/cli.py",
)
# Where an absolute import inside the plugin resolves: the plugin root, and ``adapters/`` for the Pi bridge's shim.
SEARCH = (PLUGIN, PLUGIN / "adapters")
TIMEOUT = 60


def runtime_modules() -> list[Path]:
    return sorted(p for p in PLUGIN.rglob("*.py") if not EXCLUDED_PARTS & set(p.relative_to(PLUGIN).parts))


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(PLUGIN).with_suffix("").parts)
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _local(name: str) -> bool:
    head = name.split(".")[0]
    return any((base / head).is_dir() or (base / f"{head}.py").is_file() for base in SEARCH)


def imported_names(paths: list[Path]) -> dict[str, list[str]]:
    """Every absolute top-level module name the runtime imports that is not a plugin module, with where."""
    found: dict[str, list[str]] = {}
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                head = name.split(".")[0]
                if head != "__future__" and not _local(name):
                    found.setdefault(head, []).append(f"{path.relative_to(ROOT)}:{node.lineno}")
    return found


_PROBE = r"""
import importlib, importlib.util, json, sys, traceback
sys.path[:0] = sys.argv[2:4]
result = {"version": list(sys.version_info[:3]), "executable": sys.executable, "modules": {}, "names": {}}
for module in json.loads(sys.argv[1])["modules"]:
    try:
        importlib.import_module(module)
    except BaseException as exc:
        result["modules"][module] = "".join(traceback.format_exception_only(type(exc), exc)).strip()
for name in json.loads(sys.argv[1])["names"]:
    try:
        spec = importlib.util.find_spec(name)
    except BaseException as exc:
        spec = None
    if spec is None:
        result["names"][name] = "not importable"
print(json.dumps(result))
"""

_BELOW_FLOOR = r"""
import sys
floor = (3, 9)
sys.version_info = (floor[0], floor[1] - 1, 0, "final", 0)
sys.path.insert(0, sys.argv[1])
import core
"""


def _env(home: str) -> dict[str, str]:
    keep = {key: os.environ[key] for key in ("PATH", "TMPDIR", "LANG", "SYSTEMROOT") if key in os.environ}
    return {**keep, "HOME": home, "EMPIRICA_HOME": os.path.join(home, ".empirica")}


def check(interpreter: str, home: str) -> list[str]:
    """The failures of one interpreter, as one line each (empty when it passes)."""
    failures: list[str] = []
    paths = runtime_modules()
    names = imported_names(paths)
    payload = json.dumps({"modules": [_module_name(p) for p in paths], "names": sorted(names)})
    try:
        probe = subprocess.run([interpreter, "-I", "-S", "-c", _PROBE, payload, str(PLUGIN), str(PLUGIN / "adapters")],
                               capture_output=True, text=True, timeout=TIMEOUT, env=_env(home), cwd=home)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"{interpreter}: cannot run: {exc}"]
    if probe.returncode != 0:
        return [f"{interpreter}: the import probe failed: {probe.stderr.strip().splitlines()[-1:]}"]
    result = json.loads(probe.stdout.strip().splitlines()[-1])  # the last line: an imported module may print
    version = tuple(result["version"])
    floor = _floor()
    label = f"{result['executable']} (Python {'.'.join(map(str, version))})"
    if version[:2] < floor:
        return [f"{label}: below the floor {floor[0]}.{floor[1]}"]
    failures += [f"{label}: import {module}: {error}" for module, error in sorted(result["modules"].items())]
    failures += [f"{label}: '{name}' is not in its standard library (imported at {', '.join(names[name][:3])})"
                 for name in sorted(result["names"])]
    for entry in ENTRY_POINTS:
        try:
            done = subprocess.run([interpreter, "-I", "-S", str(PLUGIN / entry)], input="{}", capture_output=True,
                                  text=True, timeout=TIMEOUT, env=_env(home), cwd=home)
        except subprocess.TimeoutExpired:
            failures.append(f"{label}: {entry} did not answer within {TIMEOUT} s")
            continue
        if "Traceback (most recent call last)" in done.stderr:
            failures.append(f"{label}: {entry} raised: {done.stderr.strip().splitlines()[-1]}")
    below = subprocess.run([interpreter, "-I", "-S", "-c", _BELOW_FLOOR.replace("(3, 9)", repr(floor)), str(PLUGIN)],
                           capture_output=True, text=True, timeout=TIMEOUT, env=_env(home), cwd=home)
    lines = below.stderr.strip().splitlines()
    expected = f"is Python {floor[0]}.{floor[1] - 1}:"
    if below.returncode == 0 or len(lines) != 1 or expected not in lines[0] or result["executable"] not in lines[0]:
        failures.append(f"{label}: below the floor, the message is not one line naming the interpreter: {lines[-3:]}")
    return failures


def _floor() -> tuple[int, int]:
    """``core.PYTHON_FLOOR``, read from the source so this check needs no plugin import."""
    tree = ast.parse((PLUGIN / "core" / "__init__.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "PYTHON_FLOOR" for t in node.targets):
            return tuple(ast.literal_eval(node.value))
    raise SystemExit("core/__init__.py declares no PYTHON_FLOOR")


def version_of(interpreter: str) -> tuple[int, int] | None:
    try:
        done = subprocess.run([interpreter, "-I", "-S", "-c", "import sys; print(sys.version_info[0], sys.version_info[1])"],
                              capture_output=True, text=True, timeout=TIMEOUT)
    except OSError:
        return None
    return tuple(int(part) for part in done.stdout.split()) if done.returncode == 0 else None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("interpreters", nargs="+", help="interpreters to check (a path or a name on PATH)")
    parser.add_argument("--require-floor", action="store_true",
                        help="also require one interpreter whose version is the floor itself")
    args = parser.parse_args(argv)
    floor = _floor()
    failures: list[str] = []
    seen_floor = False
    with tempfile.TemporaryDirectory(prefix="empirica-runtime-") as home:
        for interpreter in args.interpreters:
            version = version_of(interpreter)
            if version is None:
                failures.append(f"{interpreter}: not found or does not start")
                continue
            seen_floor |= version == floor
            found = check(interpreter, home)
            failures += found
            if not found:
                print(f"  ok: {interpreter} (Python {version[0]}.{version[1]}): {len(runtime_modules())} runtime "
                      f"modules import, every import is standard library, {len(ENTRY_POINTS)} entry points start, "
                      "and below the floor it says so in one line")
    if args.require_floor and not seen_floor:
        failures.append(f"no interpreter at the floor {floor[0]}.{floor[1]} was given "
                        "(macOS: /usr/bin/python3; elsewhere: FLOOR_PYTHON=<a Python {0}.{1}>)".format(*floor))
    for failure in failures:
        print(f"FAIL: {failure}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
