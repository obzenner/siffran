"""The empirica-preflight skill's script (ADR-0075): its record, its gate, and each check against the code it asks.

Hermetic: a temporary EMPIRICA_HOME, an absent EMPIRICA_SANDBOX_HOME, and no CLAUDE_CODE_* or ANTHROPIC_DEFAULT_*
variables, so nothing here reads the developer's sandbox, settings or state, and nothing needs Docker.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPT = PLUGIN / "skills" / "empirica-preflight" / "scripts" / "preflight.py"


def load():
    spec = importlib.util.spec_from_file_location("empirica_preflight", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


preflight = load()


def passed(check_id: str = "x") -> dict:
    return preflight.check(check_id, "PASS", "fine")


class Hermetic(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self._tmp.name))
        self.home = self.root / "home"
        self.repo = self.root / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("CLAUDE_CODE_", "ANTHROPIC_DEFAULT_", "EMPIRICA_"))}
        env.update({"EMPIRICA_HOME": str(self.home), "EMPIRICA_SANDBOX_HOME": str(self.root / "no-sandbox")})
        scrub = patch.dict(os.environ, env, clear=True)
        scrub.start()
        self.addCleanup(scrub.stop)
        self.addCleanup(self._tmp.cleanup)


class RecordTests(Hermetic):
    def test_a_passing_record_is_current_until_anything_it_stands_for_changes(self) -> None:
        preflight.write_record("claude", [passed()])
        self.assertIsNotNone(preflight.current_record("claude"))
        self.assertIsNone(preflight.current_record("pi"), "a record is per host")
        with patch.dict(os.environ, {"EMPIRICA_SPIKE_PROFILE": "docker-networked-v1"}):
            self.assertIsNone(preflight.current_record("claude"), "the run's spike profile is in the fingerprint")
        with patch.object(preflight, "plugin_version", return_value="9.9.9"):
            self.assertIsNone(preflight.current_record("claude"), "the plugin version is in the fingerprint")

    def test_a_record_older_than_its_limit_or_not_exactly_shaped_is_not_current(self) -> None:
        preflight.write_record("claude", [passed()])
        path = preflight.record_path("claude")
        document = json.loads(path.read_text())
        cases = {
            "too old": {**document, "checked_at": int(time.time()) - preflight.RECORD_MAX_AGE_SECONDS - 1},
            "from the future": {**document, "checked_at": int(time.time()) + 3600},
            "an extra key": {**document, "granted": True},
            "not ok": {**document, "ok": False},
            "a failing check": {**document, "checks": [preflight.check("x", "FAIL", "no")]},
            "an unknown status": {**document, "checks": [{**passed(), "status": "MAYBE"}]},
            "a check with an extra key": {**document, "checks": [{**passed(), "more": 1}]},
            "another schema": {**document, "schema": "other"},
        }
        for label, body in cases.items():
            with self.subTest(label):
                path.write_text(json.dumps(body))
                self.assertIsNone(preflight.current_record("claude"))
        path.write_text("{")
        self.assertIsNone(preflight.current_record("claude"))

    def test_the_record_is_written_whole_and_leaves_no_temporary_file(self) -> None:
        preflight.write_record("claude", [passed()])
        preflight.write_record("claude", [preflight.check("x", "FAIL", "no")])
        directory = preflight.record_path("claude").parent
        self.assertEqual(sorted(p.name for p in directory.iterdir()), ["claude.json"])
        self.assertIs(json.loads(preflight.record_path("claude").read_text())["ok"], False)


class GateTests(Hermetic):
    def test_without_a_record_the_gate_runs_every_check_records_and_refuses_on_a_failure(self) -> None:
        verdict = preflight.gate("claude", self.repo, None)
        self.assertFalse(verdict["ok"])
        self.assertFalse(verdict["reused"])
        self.assertIn("spikes:docker-isolated-v1", [item["id"] for item in verdict["failed"]])
        self.assertIs(json.loads(preflight.record_path("claude").read_text())["ok"], False)
        self.assertFalse(preflight.gate("claude", self.repo, None)["reused"], "a failed record is never reused")

    def test_a_current_record_reuses_only_the_static_checks_and_the_live_ones_still_decide(self) -> None:
        preflight.write_record("claude", [passed()])
        with patch.object(preflight, "all_checks") as every, \
             patch.object(preflight, "live_checks", return_value=[passed("project")]):
            verdict = preflight.gate("claude", self.repo, None)
        every.assert_not_called()
        self.assertEqual((verdict["ok"], verdict["reused"]), (True, True))
        with patch.object(preflight, "live_checks", return_value=[preflight.check("spikes:x", "FAIL", "Docker did not answer")]):
            self.assertFalse(preflight.gate("claude", self.repo, None)["ok"], "a stopped engine refuses despite the record")

    def test_the_gate_prints_one_json_verdict_and_the_report_exits_1_on_a_failure(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(preflight.main(["--gate", "--cwd", str(self.repo)]), 0)
        self.assertEqual(len(out.getvalue().strip().splitlines()), 1)
        self.assertFalse(json.loads(out.getvalue())["ok"])
        with redirect_stdout(io.StringIO()) as report:
            self.assertEqual(preflight.main(["--cwd", str(self.repo)]), 1)
        self.assertIn("not ready", report.getvalue())


class SpikeTests(Hermetic):
    def test_only_the_runs_profile_is_required(self) -> None:
        checks = {item["id"]: item for item in preflight.check_spikes(preflight.Deadline(5))}
        self.assertEqual(checks["spikes:docker-isolated-v1"]["status"], "FAIL")
        self.assertEqual(checks["spikes:docker-networked-v1"]["status"], "SKIP")
        with patch.dict(os.environ, {"EMPIRICA_SPIKE_PROFILE": "docker-networked-v1"}):
            checks = {item["id"]: item for item in preflight.check_spikes(preflight.Deadline(5))}
        self.assertEqual(checks["spikes:docker-networked-v1"]["status"], "FAIL")
        self.assertEqual(checks["spikes:docker-isolated-v1"]["status"], "SKIP")
        with patch.dict(os.environ, {"EMPIRICA_SPIKE_PROFILE": "bogus"}):
            (only,) = preflight.check_spikes(preflight.Deadline(5))
        self.assertEqual((only["id"], only["status"]), ("spikes", "FAIL"))

    def test_the_failure_and_its_fix_follow_the_step_that_raised(self) -> None:
        def failure(step: str, docker_failed: bool = False):
            phase = preflight._Phase()
            phase.step, phase.docker_failed = step, docker_failed
            return preflight._spike_failure(phase, RuntimeError("boom"))
        self.assertIn("no usable qualification", failure("store")[0])
        self.assertIn("generic-docker-qualify-candidate", failure("store")[1])
        self.assertIn("did not answer", failure("inspect", docker_failed=True)[0])
        self.assertIn("cannot run spikes", failure("inspect")[0])
        self.assertIn("changed since qualification", failure("compare_runtime")[0])
        self.assertIn("another Empirica build", failure("compare_implementation")[0])

    def test_the_phase_is_observed_through_the_resolvers_own_inspectors(self) -> None:
        from adapters.sandbox import common, generic_authority
        phase = preflight._Phase()
        with patch.object(generic_authority, "inspect_current_runtime", return_value="observed") as inspect:
            self.assertEqual(phase.runtime_inspector({"docker_cli": "/x"}, deadline=1.0), "observed")
        self.assertEqual(phase.step, "compare_runtime")
        self.assertIn("runner", inspect.call_args.kwargs)
        with patch.object(common, "implementation_manifest", return_value={"implementation_digest": "d"}):
            phase.implementation_inspector()
        self.assertEqual(phase.step, "compare_implementation")

    def test_journals_are_read_by_the_journal_store_and_a_foreign_one_blocks(self) -> None:
        from adapters.sandbox import generic_journal

        class Row:
            def __init__(self, authority):
                self.authority = authority

        class Store:
            def __init__(self, ids, authority, *, raises=None, exists=True):
                self.root = Path(self_root) if exists else Path(self_root) / "absent"
                self.ids, self.authority, self.raises = ids, authority, raises

            def operation_ids(self):
                if self.raises:
                    raise self.raises
                return self.ids

            def load(self, _operation):
                return Row(self.authority)

        self_root = str(self.root)
        resolved = type("Resolved", (), {"runtime": {"endpoint": "unix:///a", "server_os": "linux", "server_architecture": "arm64"}})()
        mine = generic_journal.daemon_identity(resolved.runtime)
        fake_store = type("S", (), {"execution_store": None})()
        cases = [
            (Store((), mine, exists=False), []),
            (Store(("op1",), mine), ["WARN"]),
            (Store(("op1",), {**mine, "endpoint": "unix:///other"}), ["FAIL"]),
            (Store((), mine, raises=generic_journal.GenericJournalError("journal root contains foreign residue")), ["FAIL"]),
        ]
        from contextlib import nullcontext
        from adapters.sandbox import common
        for store, expected in cases:
            with self.subTest(expected=expected), \
                 patch.object(generic_journal, "GenericJournalStore", return_value=store), \
                 patch.object(common, "runtime_lock", return_value=nullcontext()) as lock:
                self.assertEqual([item["status"] for item in preflight._journals(fake_store, resolved)], expected)
                self.assertEqual(lock.called, expected != [], "journals are only read under the runtime lock")

        def held(_store, deadline):
            while time.monotonic() < deadline:
                time.sleep(0.01)
            raise common.GenericScaffoldingError("runtime lock deadline expired")
        with patch.object(generic_journal, "GenericJournalStore", return_value=Store(("op1",), mine)), \
             patch.object(common, "runtime_lock", side_effect=held):
            (only,) = preflight._journals(fake_store, resolved)
        self.assertEqual(only["status"], "WARN")
        self.assertIn("a spike is running", only["detail"])
        with patch.object(generic_journal, "GenericJournalStore", return_value=Store(("op1",), mine)), \
             patch.object(common, "runtime_lock", side_effect=common.GenericScaffoldingError("runtime lock identity is unsafe")):
            self.assertEqual(preflight._journals(fake_store, resolved)[0]["status"], "FAIL", "an unusable lock is not a running spike")


class ResolvedSpikeTests(Hermetic):
    """The PASS path through the resolver, with the store and resolver faked at their own seams."""

    def _fakes(self, *, image_present: bool):
        from adapters.sandbox import generic_authority as authority
        record = {"qualification_record_digest": "sha256:" + "1" * 64, "execution_binding_digest": "sha256:" + "2" * 64,
                  "qualification_image": {"id": "sha256:" + "3" * 64, "reference": "alpine:3"}}
        runtime = {"context": "colima", "server_version": "29.5.2", "client_version": "29.10.2",
                   "endpoint": "unix:///a", "server_os": "linux", "server_architecture": "arm64"}
        resolved = type("Resolved", (), {"runtime": runtime, "docker_cli": "/bin/docker", "environment": ()})()
        root = self.root

        class Store:
            pointers = root / "pointers"
            execution_store = None

            def check_runtime(self, _profile):
                return None

            def load_current(self, _profile):
                return record

        class Resolver:
            def __init__(self, *_args, **_kwargs):
                pass

            def resolve(self, _backend, *, deadline):
                return resolved
        return [patch.object(authority, "GenericQualificationStore", return_value=Store()),
                patch.object(authority, "GenericAuthorityResolver", Resolver),
                patch.object(preflight, "_image_present", return_value=image_present),
                patch.object(preflight, "_journals", return_value=[])]

    def _checks(self, *, image_present: bool) -> dict:
        patches = self._fakes(image_present=image_present)
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        return {item["id"]: item["status"] for item in preflight.check_spikes(preflight.Deadline(5))}

    def test_a_resolving_profile_passes(self) -> None:
        self.assertEqual(self._checks(image_present=True)["spikes:docker-isolated-v1"], "PASS")

    def test_a_missing_qualification_image_is_a_warning(self) -> None:
        checks = self._checks(image_present=False)
        self.assertEqual((checks["spikes:docker-isolated-v1"], checks["image:docker-isolated-v1"]), ("PASS", "WARN"))

    def test_a_failing_docker_command_marks_the_inspection_as_docker_not_answering(self) -> None:
        from adapters.sandbox import process
        phase = preflight._Phase()

        class Inner:
            def run(self, *_args, **_kwargs):
                return type("Result", (), {"timed_out": False, "returncode": 1})()
        with patch.object(process, "BoundedRunner", return_value=Inner()):
            phase.runner().run(("docker", "info"))
        self.assertTrue(phase.docker_failed)


class ProjectTests(Hermetic):
    def test_the_knowledge_store_needs_a_git_work_tree(self) -> None:
        self.assertEqual(preflight.check_project(self.repo)["status"], "PASS")
        bare = self.root / "plain"
        bare.mkdir()
        with patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(self.root)}):
            self.assertEqual(preflight.check_project(bare)["status"], "FAIL")

    def test_the_project_is_the_one_the_bridge_uses(self) -> None:
        self.assertEqual(preflight.project_dir(self.repo), self.repo)
        with patch.dict(os.environ, {"EMPIRICA_REPO_DIR": str(self.root)}):
            self.assertEqual(preflight.project_dir(self.repo), self.root)
        with patch.dict(os.environ, {"EMPIRICA_REPO_DIR": ""}):
            self.assertEqual(preflight.project_dir(self.repo), Path(""), "an empty value is the bridge's too")


class AuditorTests(Hermetic):
    def auditor(self, author, configured=None):
        env = {"CLAUDE_CODE_SUBAGENT_MODEL": configured} if configured else {}
        with patch.dict(os.environ, env):
            return preflight.check_auditor("claude", author)

    def test_the_auditor_is_the_spawn_gates_own_choice_excluding_the_authors_exact_model(self) -> None:
        self.assertEqual(self.auditor("claude-opus-5-6")["status"], "WARN", "the first other family is Fable")
        self.assertEqual(self.auditor("claude-fable-5-2")["status"], "PASS")
        self.assertEqual(self.auditor("claude-opus-5-6", "sonnet")["status"], "PASS")
        self.assertEqual(self.auditor("claude-opus-5-6", "claude-opus-5-6")["status"], "FAIL")
        self.assertEqual(self.auditor("claude-opus-5-5", "claude-opus-4-7")["status"], "PASS",
                         "the core excludes the exact model, not its family")
        self.assertEqual(self.auditor(None)["status"], "SKIP")
        self.assertEqual(preflight.check_auditor("pi", "claude-opus-5-6")["status"], "SKIP")

    def test_an_unpinned_third_party_provider_has_no_auditor_to_choose(self) -> None:
        with patch.dict(os.environ, {"CLAUDE_CODE_USE_BEDROCK": "1"}):
            self.assertEqual(preflight.check_auditor("claude", "claude-opus-5-6")["status"], "FAIL")


class SmallPartsTests(unittest.TestCase):
    def test_versions_are_read_as_exact_semver_from_host_output(self) -> None:
        self.assertEqual(preflight._semver("2.1.358 (Claude Code)"), "2.1.358")
        self.assertEqual(preflight._semver("git version 2.54.0"), "2.54.0")
        self.assertEqual(preflight._semver("v22.6.0"), "22.6.0")
        for loose in ("1.1", "1.2.3.4", "unknown", ""):
            self.assertIsNone(preflight._semver(loose), loose)
        self.assertEqual(preflight._host_range("claude"), ("2.1.278", "2.2.0"), "the range is the profile's own")

    def test_only_an_exact_tool_list_reply_counts(self) -> None:
        reply = lambda result: json.dumps({"jsonrpc": "2.0", "id": 2, "result": result})  # noqa: E731
        self.assertEqual(preflight._listed_tools(reply({"tools": [{"name": "a"}]})), {"a"})
        for bad in (reply({"tools": [{"name": 1}]}), reply({"tools": "a"}), reply([]), "not json"):
            self.assertIsNone(preflight._listed_tools(bad), bad)

    def test_python_below_the_floor_fails_first(self) -> None:
        with patch.object(sys, "version_info", (3, 8, 18)):
            self.assertEqual(preflight.check_python()["status"], "FAIL")
            self.assertEqual([item["id"] for item in preflight.all_checks("claude", Path("."), None)], ["python"])

    def test_a_spent_deadline_runs_nothing(self) -> None:
        deadline = preflight.Deadline(0)
        self.assertEqual(deadline.left(5), 0)
        self.assertIsNone(preflight._run([sys.executable, "-c", "pass"], deadline, 5))


if __name__ == "__main__":
    unittest.main()
