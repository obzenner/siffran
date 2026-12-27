#!/usr/bin/env python3
"""Empirica pre-flight: can this machine run Empirica, spikes included?

Run by hand (``/empirica:empirica-preflight`` on Claude, ``/skill:empirica-preflight`` on Pi, or
``make empirica-preflight``) it prints one line per invariant and its fix. ``/empirica`` runs it
with ``--gate`` before it creates a run (ADR-0075): a current passing record plus the live
checks lets the start go ahead; anything else runs every check, records the result and refuses
on a FAIL. A run is never opened on a machine that cannot finish it.

Each check asks the code that owns the invariant: the spike authority is resolved by
``GenericAuthorityResolver`` itself, journals are read by ``GenericJournalStore``, the project
the way the knowledge store finds it, the auditor by the spawn gate's own choice. The script is
readiness, not authority: the core still decides every spike and audit when it happens, so a
forged or stale record grants nothing. It writes only its record (and a probe beside it) under
``$EMPIRICA_HOME/preflight/``; no network, no installs.
"""
from __future__ import annotations

import argparse
import re
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))

GUIDE = "doc/upgrading-empirica-8.md"
SUPPORT_CONTRACT = "contracts/empirica-docker-spike/v1/README.md"
RECORD_SCHEMA = "siffran.empirica.preflight-record/1"
RECORD_KEYS = frozenset({"schema", "host", "fingerprint", "checked_at", "ok", "checks"})
CHECK_KEYS = frozenset({"id", "status", "detail", "fix"})
STATUSES = ("PASS", "WARN", "FAIL", "SKIP")
RECORD_MAX_AGE_SECONDS = 7 * 24 * 3600
FLOOR = (3, 9)
GIT_FLOOR = (2, 31)  # `git rev-parse --path-format=absolute`, which the knowledge store runs
NODE_FLOOR = (22, 6)  # Pi loads the TypeScript adapter natively
CLAUDE_MODEL_FIELD = (2, 1, 345)  # the hook payload names the author model from here on
MIN_FREE_BYTES = 1 << 30
DEADLINE_SECONDS = 18.0  # the gate's child is killed at 22 s; the Claude hook's own limit is 30 s
PROFILE_SECONDS = 6.0
LOCK_WAIT_SECONDS = 0.5
HOSTS = ("claude", "pi")
PUBLIC_TOOLS = ("empirica_read", "empirica_observe", "report_convergence")
MCP_PROTOCOL = "2025-11-25"


class Deadline:
    """One budget for the whole check; every child process takes its timeout from here."""

    def __init__(self, seconds: float) -> None:
        self.end = time.monotonic() + seconds

    def left(self, cap: float) -> float:
        return max(0.0, min(cap, self.end - time.monotonic()))

    def sub(self, seconds: float) -> "Deadline":
        child = Deadline(0)
        child.end = min(self.end, time.monotonic() + seconds)
        return child


def check(check_id: str, status: str, detail: str, fix: str = "") -> dict:
    assert status in STATUSES
    return {"id": check_id, "status": status, "detail": detail, "fix": fix}


_SEMVER = re.compile(r"(?<![0-9.])v?([0-9]+\.[0-9]+\.[0-9]+)(?![0-9.])")


def _semver(text: str):
    """The first exact ``MAJOR.MINOR.PATCH`` a host prints (``2.1.358 (Claude Code)``, ``git version 2.54.0``, ``v22.6.0``)."""
    match = _SEMVER.search(text or "")
    return match.group(1) if match else None


def _numbers(version):
    return tuple(int(part) for part in version.split(".")) if version else None


def _dotted(value) -> str:
    return ".".join(str(part) for part in value)


def _run(command: list, deadline: Deadline, cap: float, **kwargs):
    """A bounded child; ``None`` when it cannot start or does not finish in time."""
    timeout = deadline.left(cap)
    if timeout <= 0:
        return None
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, **kwargs)
    except (OSError, subprocess.TimeoutExpired):
        return None


# --- the interpreter, the runtime and the plugin ------------------------------------------------


def check_python() -> dict:
    detail = f"{sys.executable} is Python {_dotted(sys.version_info[:3])}"
    if sys.version_info[:2] < FLOOR:
        return check("python", "FAIL", detail,
                     f"make a Python {_dotted(FLOOR)} or newer the first python3 on the PATH your host gives its hooks")
    return check("python", "PASS", detail)


def check_runtime(host: str) -> dict:
    modules = ["core", "adapters.bridge", "adapters.sandbox.generic_authority", "adapters.state.repository",
               "adapters.git.artifact_repo"]
    modules += (["adapters.claude.lifecycle", "adapters.mcp_server"] if host == "claude"
                else ["adapters.pi.bridge", "adapters.pi.private_bridge"])
    for name in modules:
        try:
            __import__(name)
        except Exception as exc:  # noqa: BLE001 - any import failure is the finding
            return check("runtime", "FAIL", f"{name} does not import: {type(exc).__name__}: {exc}",
                         "reinstall the plugin; Empirica's runtime needs only the Python standard library")
    return check("runtime", "PASS", f"the runtime imports on the standard library ({len(modules)} modules)")


def plugin_version():
    try:
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if type(manifest) is not dict or type(manifest.get("version")) is not str:
        return None
    return manifest["version"]


def implementation_digest():
    from adapters.sandbox import common
    try:
        return common.implementation_manifest()["implementation_digest"]
    except common.GenericScaffoldingError:
        return None


def check_plugin() -> dict:
    version, digest = plugin_version(), implementation_digest()
    if version is None:
        return check("plugin", "FAIL", "the plugin manifest has no readable version", "reinstall the plugin")
    if digest is None:
        return check("plugin", "FAIL", "the implementation files are incomplete or unreadable", "reinstall the plugin")
    return check("plugin", "PASS", f"Empirica {version}, implementation {digest[:19]}…")


# --- the host -----------------------------------------------------------------------------------


def _host_range(host: str):
    """The host's supported interval, from its one reviewed profile (``application.protocol``)."""
    from application import protocol
    compatibility = protocol.host_profile(protocol.host_profile_id("claude-code" if host == "claude" else "pi"))["compatibility"]
    return compatibility["minimum"], compatibility["maximum_exclusive"]


def host_binary(host: str):
    found = shutil.which("claude" if host == "claude" else "pi")
    return os.path.realpath(found) if found else None


def check_host_version(host: str, deadline: Deadline) -> dict:
    from application.host_runtime import in_range
    name = "claude" if host == "claude" else "pi"
    low, high = _host_range(host)
    wanted = f">={low},<{high}"
    binary = host_binary(host)
    if binary is None:
        return check("host_version", "WARN", f"`{name}` is not on this PATH, so its version is unread (supported {wanted})",
                     f"run the preflight where `{name}` resolves")
    proc = _run([binary, "--version"], deadline, 3.0)
    version = _semver(proc.stdout + proc.stderr) if proc is not None else None
    if version is None:
        return check("host_version", "WARN", f"`{name} --version` gave no version (supported {wanted})")
    if not in_range(version, low, high):
        return check("host_version", "FAIL", f"{name} {version} is outside the supported range {wanted}",
                     f"install {name} in {wanted}")
    if host == "claude" and _numbers(version) < CLAUDE_MODEL_FIELD:
        return check("host_version", "WARN",
                     f"claude {version}: before {_dotted(CLAUDE_MODEL_FIELD)} the author model is read from a "
                     "transcript that can lag a /model switch", f"update Claude Code to {_dotted(CLAUDE_MODEL_FIELD)} or newer")
    return check("host_version", "PASS", f"{name} {version} is in {wanted}")


def check_node(host: str, deadline: Deadline) -> list:
    if host != "pi":
        return []
    node = shutil.which("node")
    proc = _run([node, "--version"], deadline, 3.0) if node else None
    version = _semver(proc.stdout) if proc is not None else None
    if version is None:
        return [check("node", "FAIL", "node is not on PATH or gave no version", f"install Node {_dotted(NODE_FLOOR)} or newer")]
    if _numbers(version)[:2] < NODE_FLOOR:
        return [check("node", "FAIL", f"node {version} is older than {_dotted(NODE_FLOOR)}",
                      f"install Node {_dotted(NODE_FLOOR)} or newer")]
    return [check("node", "PASS", f"node {version}")]


def check_mcp(host: str, deadline: Deadline) -> dict:
    if host != "claude":
        return check("mcp", "SKIP", "Pi talks to Empirica through its own bridge; /empirica opens it and refuses there")
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": MCP_PROTOCOL, "capabilities": {},
                    "clientInfo": {"name": "empirica-preflight", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    proc = _run([sys.executable, str(PLUGIN / "adapters" / "mcp_server.py")], deadline, 10.0,
                input="".join(json.dumps(line) + "\n" for line in lines),
                env=dict(os.environ, CLAUDE_PLUGIN_ROOT=str(PLUGIN)), cwd=str(PLUGIN))
    if proc is None:
        return check("mcp", "FAIL", "the Empirica MCP server did not start or answer in time",
                     "run python3 adapters/mcp_server.py from the plugin to see why")
    names = _listed_tools(proc.stdout)
    if names is None or not set(PUBLIC_TOOLS) <= names:
        tail = (proc.stderr.strip().splitlines() or ["no reply to tools/list"])[-1]
        return check("mcp", "FAIL", f"the MCP server does not list Empirica's public tools ({tail})",
                     "reinstall the plugin, and check the python3 your host runs")
    return check("mcp", "PASS", "the MCP server starts and lists " + ", ".join(PUBLIC_TOOLS))


def _listed_tools(stdout: str):
    """The tool names of the reply to request 2, or ``None`` when that reply is not exactly a tool list."""
    for line in stdout.splitlines():
        try:
            reply = json.loads(line)
        except ValueError:
            return None
        if type(reply) is not dict or reply.get("id") != 2:
            continue
        result = reply.get("result")
        tools = result.get("tools") if type(result) is dict else None
        if type(tools) is not list or not all(type(item) is dict and type(item.get("name")) is str for item in tools):
            return None
        return {item["name"] for item in tools}
    return None


# --- state and project --------------------------------------------------------------------------


def check_state_home() -> dict:
    from adapters.state.repository import empirica_home
    home = empirica_home()
    try:
        directory = home / "preflight"
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".probe-"):
            pass
    except OSError as exc:
        return check("state_home", "FAIL", f"{home} is not writable: {exc}",
                     "fix its ownership, or set EMPIRICA_HOME to a writable local directory")
    free = shutil.disk_usage(home).free
    if free < MIN_FREE_BYTES:
        return check("state_home", "WARN", f"{home} has {free >> 20} MiB free", "free at least 1 GiB")
    return check("state_home", "PASS", f"{home} is writable, {free >> 30} GiB free")


def check_git(deadline: Deadline) -> dict:
    git = shutil.which("git")
    proc = _run([git, "--version"], deadline, 3.0) if git else None
    version = _semver(proc.stdout) if proc is not None else None
    if version is None:
        return check("git", "FAIL", "git is not on PATH or gave no version", f"install git {_dotted(GIT_FLOOR)} or newer")
    if _numbers(version)[:2] < GIT_FLOOR:
        return check("git", "FAIL", f"git {version} is older than {_dotted(GIT_FLOOR)}",
                     f"install git {_dotted(GIT_FLOOR)} or newer")
    return check("git", "PASS", f"git {version}")


def project_dir(cwd: Path) -> Path:
    """The directory the knowledge store uses: ``EMPIRICA_REPO_DIR``, else the working directory (adapters/bridge.py)."""
    return Path(os.environ.get("EMPIRICA_REPO_DIR", cwd))


def check_project(project: Path) -> dict:
    from adapters.git import artifact_repo
    from adapters.state import identity
    try:
        identity.identity_anchor(project)
        top = artifact_repo.toplevel(project)
    except (RuntimeError, OSError) as exc:
        return check("project", "FAIL", f"{project}: git cannot read this repository ({exc})",
                     "fix the repository (for example `git config --global --add safe.directory <path>`)")
    if top is None:
        return check("project", "FAIL", f"{project} is not in a git work tree; Empirica keeps its knowledge in the project's git",
                     "run Empirica from inside the project's git repository (`git init` if it has none)")
    return check("project", "PASS", f"{project} is in the git work tree {top}")


# --- spikes -------------------------------------------------------------------------------------


def required_profile():
    from adapters.invocation import configured_spike_profile
    from core import spike_plan
    return configured_spike_profile(os.environ) or spike_plan.ISOLATED_PROFILE


class _Phase:
    """Which step of ``GenericAuthorityResolver.resolve`` raised, observed through the inspectors it is given."""

    def __init__(self) -> None:
        self.step = "store"
        self.docker_failed = False

    def runner(self):
        from adapters.sandbox import process
        inner = process.BoundedRunner()
        phase = self

        class Observed:
            def run(self, *args, **kwargs):
                outcome = inner.run(*args, **kwargs)
                if outcome.timed_out or outcome.returncode != 0:
                    phase.docker_failed = True
                return outcome
        return Observed()

    def runtime_inspector(self, recorded, *, deadline):
        from adapters.sandbox import generic_authority
        self.step = "inspect"
        observed = generic_authority.inspect_current_runtime(recorded, deadline=deadline, runner=self.runner())
        self.step = "compare_runtime"
        return observed

    def implementation_inspector(self):
        from adapters.sandbox import common
        self.step = "implementation"
        manifest = common.implementation_manifest()
        self.step = "compare_implementation"
        return manifest


def _docker_start_fix() -> str:
    if platform.system() == "Darwin":
        return "start Colima (`colima start`) and select its context (`docker context use colima`)"
    return "start the Docker Engine and select the context you qualified"


QUALIFY = f"make generic-docker-qualify-candidate, then make generic-docker-install-candidate ({GUIDE})"


def _spike_failure(phase: _Phase, exc: BaseException) -> tuple:
    requalify = "requalify: " + QUALIFY
    if phase.step == "store":
        return f"no usable qualification is installed ({exc})", "qualify this profile: " + QUALIFY
    if phase.step == "inspect":
        if phase.docker_failed:
            return f"Docker did not answer ({exc})", _docker_start_fix()
        return f"this Docker setup cannot run spikes ({exc})", f"use a supported engine ({GUIDE})"
    if phase.step == "compare_runtime":
        return "Docker changed since qualification (CLI, engine, context or socket)", "restore the qualified setup, or " + requalify
    if phase.step == "compare_implementation":
        return "the qualification was made for another Empirica build", requalify
    return str(exc), f"see {GUIDE}"


def _resolve(store, profile: str, deadline: Deadline):
    """``(resolved, record, None)`` through the runtime's own resolver, else ``(None, None, (detail, fix))``."""
    from adapters.sandbox import generic_authority as authority
    phase = _Phase()
    try:
        store.check_runtime(profile)
        record = store.load_current(profile)
        backend = authority.application.GenericQualifiedBackend(
            "docker", profile, record["qualification_record_digest"], record["execution_binding_digest"])
        resolver = authority.GenericAuthorityResolver(
            store, runtime_inspector=phase.runtime_inspector, implementation_inspector=phase.implementation_inspector)
        if deadline.left(PROFILE_SECONDS) <= 0:
            return None, None, ("the preflight ran out of time before Docker was asked", _docker_start_fix())
        return resolver.resolve(backend, deadline=deadline.end), record, None
    except Exception as exc:  # noqa: BLE001 - the step that raised is the finding
        return None, None, _spike_failure(phase, exc)


def _image_present(resolved, image: dict, deadline: Deadline) -> bool:
    proc = _run([str(resolved.docker_cli), "image", "inspect", "--format", "{{.Id}}", image["id"]], deadline, 5.0,
                env=dict(resolved.environment))
    return proc is not None and proc.returncode == 0 and proc.stdout.strip() == image["id"]


def _journals(store, resolved) -> list:
    """What ``recover_generic_operations`` will meet before the next spike, read under the runtime lock as the harness does.

    ``GenericJournalStore.load`` repairs an interrupted write, so it is only ever called while holding the lock; a lock held
    by a running spike means that spike is recovering and writing them now."""
    from adapters.sandbox import common, generic_journal
    journals = generic_journal.GenericJournalStore(store.execution_store)
    if not journals.root.exists():
        return []
    started = time.monotonic()
    try:
        with common.runtime_lock(store.execution_store, started + LOCK_WAIT_SECONDS):
            pending = journals.operation_ids()
            foreign = [operation for operation in pending
                       if journals.load(operation).authority != generic_journal.daemon_identity(resolved.runtime)]
    except common.GenericScaffoldingError as exc:
        if time.monotonic() - started >= LOCK_WAIT_SECONDS:  # it waited out the lock: a spike holds it
            return [check("spike_journals", "WARN", "a spike is running now; its journals are checked when it ends")]
        return [check("spike_journals", "FAIL", f"the spike runtime lock is unusable ({exc})", f"see {GUIDE}")]
    except Exception as exc:  # noqa: BLE001
        return [check("spike_journals", "FAIL", f"the spike journals cannot be recovered ({exc})",
                      f"resolve them by the exact-ID procedure in {SUPPORT_CONTRACT}")]
    if foreign:
        return [check("spike_journals", "FAIL",
                      f"{len(foreign)} unfinished spike operation(s) belong to another Docker endpoint: {', '.join(foreign)}",
                      f"finish them on that endpoint, or by the exact-ID procedure in {SUPPORT_CONTRACT}")]
    if pending:
        return [check("spike_journals", "WARN", f"{len(pending)} unfinished spike operation(s); the next spike recovers them first")]
    return []


def check_spikes(deadline: Deadline) -> list:
    from adapters.sandbox import generic_authority as authority
    from core import spike_plan
    try:
        profile = required_profile()
    except ValueError as exc:
        return [check("spikes", "FAIL", str(exc), "fix EMPIRICA_SPIKE_PROFILE")]
    try:
        store = authority.GenericQualificationStore()
    except Exception as exc:  # noqa: BLE001
        return [check("spikes", "FAIL", f"the sandbox home is unsafe ({exc})", f"see {GUIDE}")]
    out = []
    for candidate in (profile, *sorted(spike_plan.NETWORK_PROFILES - {profile})):
        required = candidate == profile
        label = f"spikes:{candidate}"
        if not required and not (store.pointers / (candidate + ".json")).exists():
            out.append(check(label, "SKIP", f"not qualified; used only when a run launches with EMPIRICA_SPIKE_PROFILE={candidate}"))
            continue
        resolved, record, failure = _resolve(store, candidate, deadline.sub(PROFILE_SECONDS))
        if failure is not None:
            detail, fix = failure
            out.append(check(label, "FAIL" if required else "WARN",
                             detail if required else detail + "; runs that launch with this profile will refuse spikes", fix))
            continue
        runtime, image = resolved.runtime, record["qualification_image"]
        out.append(check(label, "PASS", f"{runtime['context']} · Engine {runtime['server_version']} · "
                                        f"CLI {runtime['client_version']} · record {record['qualification_record_digest'][:19]}…"))
        if not _image_present(resolved, image, deadline):
            out.append(check(f"image:{candidate}", "WARN", f"the qualification image {image['reference']} is not in the engine; "
                             "spikes still run, but a requalification will need it", f"docker pull {image['reference']}"))
        if required:
            out.extend(_journals(store, resolved))
    return out


# --- the auditor --------------------------------------------------------------------------------


def check_auditor(host: str, author_model) -> dict:
    """The spawn gate's own choice (``_auditor_alias``), with the core's exact-identity exclusion of the author."""
    if host != "claude":
        return check("auditor", "SKIP", "Pi resolves the auditor from enabledModels when /empirica starts, and refuses there")
    from adapters.claude import lifecycle
    from adapters.identity import claude_observation, observe
    configured = os.environ.get("CLAUDE_CODE_SUBAGENT_MODEL")
    explicit = configured if configured and configured != "inherit" else None
    raw = claude_observation(author_model, source="claude-hook-payload")
    author = observe(raw["provider_id"], raw["model_id"], source=raw["source"]) if raw else None
    if author is None:
        if explicit:
            return check("auditor", "PASS", f"auditor {explicit} (CLAUDE_CODE_SUBAGENT_MODEL); compared with the author at start")
        return check("auditor", "SKIP", "the author is unknown here; /empirica compares it with the auditor at start")
    excluded = (author["identity"],)
    if explicit:
        if lifecycle._effective_identity(explicit, os.environ, excluded) in excluded:
            return check("auditor", "FAIL", f"CLAUDE_CODE_SUBAGENT_MODEL={explicit} runs as the author ({author_model})",
                         "set CLAUDE_CODE_SUBAGENT_MODEL to another model")
        return check("auditor", "PASS", f"author {author_model}, auditor {explicit}")
    try:
        alias = lifecycle._auditor_alias({"model": author_model}, os.environ, excluded)
    except Exception as exc:  # noqa: BLE001 - the spawn gate's refusal, met before the run exists
        return check("auditor", "FAIL", str(exc), "set CLAUDE_CODE_SUBAGENT_MODEL to a model of another family")
    if alias == "fable":
        return check("auditor", "WARN", f"author {author_model}, auditor fable (the first other family); "
                     "a plan that cannot serve Fable fails the audit", "if yours cannot, set CLAUDE_CODE_SUBAGENT_MODEL (e.g. sonnet)")
    return check("auditor", "PASS", f"author {author_model}, auditor {alias}")


# --- the record ---------------------------------------------------------------------------------


def record_path(host: str) -> Path:
    from adapters.state.repository import empirica_home
    return empirica_home() / "preflight" / f"{host}.json"


def _stat(path) -> list:
    try:
        info = os.stat(path)
    except (OSError, TypeError):
        return [path, None]
    return [path, info.st_mtime_ns, info.st_size]


def fingerprint(host: str) -> str:
    """What a passing record stands for; any change sends the gate back to every check."""
    from adapters.sandbox import generic_authority as authority
    from adapters.state.repository import empirica_home
    try:
        pointers_dir = authority.GenericQualificationStore().pointers
        pointers = {path.stem: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(pointers_dir.glob("*.json"))}
    except Exception:  # noqa: BLE001
        pointers = None
    body = {"host": host, "plugin_version": plugin_version(), "implementation": implementation_digest(),
            "python": [sys.executable, list(sys.version_info[:3])], "home": str(empirica_home()),
            "host_binary": _stat(host_binary(host)), "git": _stat(shutil.which("git")),
            "node": _stat(shutil.which("node")) if host == "pi" else None,
            "spike_profile": os.environ.get("EMPIRICA_SPIKE_PROFILE"), "spike_pointers": pointers}
    return "sha256:" + hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()


def write_record(host: str, checks: list) -> None:
    path = record_path(host)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    document = {"schema": RECORD_SCHEMA, "host": host, "fingerprint": fingerprint(host), "checked_at": int(time.time()),
                "ok": not any(item["status"] == "FAIL" for item in checks), "checks": checks}
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{host}-", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(document, indent=2) + "\n")
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def current_record(host: str):
    """The record when it passed, is exactly shaped, younger than its limit and still this machine's, else ``None``."""
    try:
        document = json.loads(record_path(host).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if type(document) is not dict or set(document) != RECORD_KEYS or document["schema"] != RECORD_SCHEMA:
        return None
    checks = document["checks"]
    if (document["host"] != host or document["ok"] is not True or type(checks) is not list
            or not all(type(item) is dict and set(item) == CHECK_KEYS and item["status"] in STATUSES for item in checks)
            or any(item["status"] == "FAIL" for item in checks)):
        return None
    checked = document["checked_at"]
    if type(checked) is not int or not 0 <= time.time() - checked < RECORD_MAX_AGE_SECONDS:
        return None
    return document if document["fingerprint"] == fingerprint(host) else None


# --- driver -------------------------------------------------------------------------------------


def live_checks(host: str, project: Path, author_model, deadline: Deadline) -> list:
    """What can change between two runs without touching the fingerprint: checked on every start."""
    return [check_project(project), *check_spikes(deadline), check_auditor(host, author_model)]


def all_checks(host: str, project: Path, author_model) -> list:
    deadline = Deadline(DEADLINE_SECONDS)
    first = check_python()
    if first["status"] == "FAIL":
        return [first]
    runtime = check_runtime(host)
    if runtime["status"] == "FAIL":
        return [first, runtime]
    # The live checks come first: they are what a reused record still runs, and Docker is the slowest to answer. The
    # host, node and MCP probes take what is left; every child's cap comes out of the one deadline.
    return [first, runtime, check_plugin(), check_state_home(), check_git(deadline),
            *live_checks(host, project, author_model, deadline),
            check_host_version(host, deadline), *check_node(host, deadline), check_mcp(host, deadline)]


def verdict(checks: list, *, reused: bool) -> dict:
    return {"ok": not any(item["status"] == "FAIL" for item in checks), "reused": reused,
            "failed": [item for item in checks if item["status"] == "FAIL"],
            "warnings": [item for item in checks if item["status"] == "WARN"]}


def gate(host: str, project: Path, author_model) -> dict:
    """What /empirica runs: a current record plus the live checks, else every check (recorded)."""
    if current_record(host) is not None:
        return verdict(live_checks(host, project, author_model, Deadline(DEADLINE_SECONDS)), reused=True)
    checks = all_checks(host, project, author_model)
    try:
        write_record(host, checks)
    except OSError:
        pass  # state_home already reports it, and the verdict carries the failure
    return verdict(checks, reused=False)


def render(checks: list) -> str:
    lines = []
    for item in checks:
        lines.append(f"{item['status']:<4}  {item['id']:<26} {item['detail']}")
        if item["fix"] and item["status"] in ("WARN", "FAIL"):
            lines.append(f"{'':<32} fix: {item['fix']}")
    failed = sum(item["status"] == "FAIL" for item in checks)
    warned = sum(item["status"] == "WARN" for item in checks)
    lines.append("")
    if failed:
        lines.append(f"not ready: {failed} check(s) failed; /empirica refuses to start until they pass")
    else:
        lines.append("ready: Empirica can run here" + (f" ({warned} warning(s))" if warned else ""))
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check that this machine can run Empirica, spikes included.")
    parser.add_argument("--host", choices=HOSTS, default="claude")
    parser.add_argument("--gate", action="store_true", help="what /empirica runs: one JSON verdict, reusing a current record")
    parser.add_argument("--json", action="store_true", help="print every check as JSON")
    parser.add_argument("--author-model", default=None, help="the author's model, when the host knows it")
    parser.add_argument("--cwd", default=None, help="the project directory (default: the current directory)")
    args = parser.parse_args(argv)
    project = project_dir(Path(args.cwd or os.getcwd()))
    if args.gate:
        print(json.dumps(gate(args.host, project, args.author_model)))
        return 0
    checks = all_checks(args.host, project, args.author_model)
    try:
        write_record(args.host, checks)
    except OSError:
        pass
    print(json.dumps({"checks": checks, **verdict(checks, reused=False)}, indent=2) if args.json else render(checks))
    return 1 if any(item["status"] == "FAIL" for item in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
