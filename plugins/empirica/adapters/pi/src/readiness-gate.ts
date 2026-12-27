// The machine-readiness gate `/empirica` passes before it creates a run (ADR-0075).
//
// The checks and their record belong to the empirica-preflight skill's script; this file only runs
// it (`--gate --host pi`) and reads its one-line JSON verdict. Any other outcome — no interpreter,
// a timeout, no or malformed verdict, `ok` not `true` — refuses the start: a run is never opened
// on a machine that cannot finish it. The core still decides every spike and audit; a passing
// verdict grants nothing.

import { execFile } from "node:child_process";
import * as path from "node:path";

export const READINESS_TIMEOUT_MS = 22_000;
export const READINESS_ADVICE = "Run /skill:empirica-preflight for the fixes.";

/** `null` when the machine is ready, else why `/empirica` must not start. */
export type ReadinessGate = (cwd: string | undefined) => Promise<string | null>;

export function readinessScript(skillsDir: string): string {
  return path.resolve(skillsDir, "empirica-preflight", "scripts", "preflight.py");
}

interface FailedCheck { id: string; detail: string }

function failedChecks(value: unknown): FailedCheck[] | null {
  if (!Array.isArray(value)) return null;
  const out: FailedCheck[] = [];
  for (const item of value) {
    if (item === null || typeof item !== "object") return null;
    const { id, detail } = item as Record<string, unknown>;
    if (typeof id !== "string" || typeof detail !== "string") return null;
    out.push({ id, detail });
  }
  return out;
}

/** The refusal for one gate run's stdout; exported for the tests that pin every shape. */
export function readinessReason(stdout: string): string | null {
  const last = stdout.trim().split("\n").at(-1) ?? "";
  let verdict: unknown;
  try {
    verdict = JSON.parse(last);
  } catch {
    return `the readiness check gave no verdict. ${READINESS_ADVICE}`;
  }
  if (verdict === null || typeof verdict !== "object" || Array.isArray(verdict)
      || typeof (verdict as Record<string, unknown>).ok !== "boolean") {
    return `the readiness check gave no verdict. ${READINESS_ADVICE}`;
  }
  const { ok, failed } = verdict as Record<string, unknown>;
  if (ok === true) return null;
  const named = (failedChecks(failed) ?? []).slice(0, 3).map((item) => `${item.id}: ${item.detail}`).join("; ");
  return `this machine is not ready (${named || "a check failed"}). ${READINESS_ADVICE}`;
}

/** The production gate: the preflight script on `EMPIRICA_PYTHON` (else `python3`), the interpreter the bridge uses. */
export function scriptReadinessGate(skillsDir: string, python: string = process.env.EMPIRICA_PYTHON ?? "python3"): ReadinessGate {
  return (cwd) => new Promise((resolve) => {
    const args = [readinessScript(skillsDir), "--gate", "--host", "pi", ...(cwd ? ["--cwd", cwd] : [])];
    execFile(python, args, { timeout: READINESS_TIMEOUT_MS, maxBuffer: 1 << 20, encoding: "utf8" }, (error, stdout) => {
      if (error && (error as NodeJS.ErrnoException).code === "ENOENT") {
        resolve(`the readiness check could not run (${python} was not found). ${READINESS_ADVICE}`);
      } else if (error && (error as { killed?: boolean }).killed) {
        resolve(`the readiness check did not finish in ${READINESS_TIMEOUT_MS / 1000} s. ${READINESS_ADVICE}`);
      } else if (error) {
        resolve(`the readiness check could not run (${error.message}). ${READINESS_ADVICE}`);
      } else {
        resolve(readinessReason(stdout));
      }
    });
  });
}
