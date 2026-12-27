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

/** The start's readiness: `refusal` is `null` when the machine is ready; `warnings` are shown either way. */
export interface Readiness { refusal: string | null; warnings: readonly string[] }

export type ReadinessGate = (cwd: string | undefined) => Promise<Readiness>;

export function readinessScript(skillsDir: string): string {
  return path.resolve(skillsDir, "empirica-preflight", "scripts", "preflight.py");
}

const VERDICT_KEYS = ["failed", "ok", "reused", "warnings"];
const CHECK_KEYS = ["detail", "fix", "id", "status"];

function exactKeys(value: unknown, keys: readonly string[]): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    && JSON.stringify(Object.keys(value).sort()) === JSON.stringify(keys);
}

/** The checks of one verdict list, or `null` unless every item is exactly `{id, status, detail, fix}` of strings. */
function checks(value: unknown): Array<{ id: string; detail: string }> | null {
  if (!Array.isArray(value)) return null;
  const out: Array<{ id: string; detail: string }> = [];
  for (const item of value) {
    if (!exactKeys(item, CHECK_KEYS) || !CHECK_KEYS.every((key) => typeof item[key] === "string")) return null;
    out.push({ id: item.id as string, detail: item.detail as string });
  }
  return out;
}

const noVerdict = (): Readiness => ({ refusal: `the readiness check gave no verdict. ${READINESS_ADVICE}`, warnings: [] });

/** The readiness one gate run's stdout states; exported for the tests that pin every shape. */
export function readinessOf(stdout: string): Readiness {
  const last = stdout.trim().split("\n").at(-1) ?? "";
  let verdict: unknown;
  try {
    verdict = JSON.parse(last);
  } catch {
    return noVerdict();
  }
  if (!exactKeys(verdict, VERDICT_KEYS) || typeof verdict.ok !== "boolean" || typeof verdict.reused !== "boolean") return noVerdict();
  const failed = checks(verdict.failed);
  const warned = checks(verdict.warnings);
  if (failed === null || warned === null || verdict.ok === failed.length > 0) return noVerdict();
  const warnings = warned.map((item) => `${item.id}: ${item.detail}`);
  if (verdict.ok) return { refusal: null, warnings };
  const named = failed.slice(0, 3).map((item) => `${item.id}: ${item.detail}`).join("; ");
  return { refusal: `this machine is not ready (${named}). ${READINESS_ADVICE}`, warnings };
}

/** The production gate: the preflight script on `EMPIRICA_PYTHON` (else `python3`), the interpreter the bridge uses. */
export function scriptReadinessGate(skillsDir: string, python: string = process.env.EMPIRICA_PYTHON ?? "python3"): ReadinessGate {
  return (cwd) => new Promise((resolve) => {
    const args = [readinessScript(skillsDir), "--gate", "--host", "pi", ...(cwd ? ["--cwd", cwd] : [])];
    const refuse = (refusal: string) => resolve({ refusal, warnings: [] });
    execFile(python, args, { timeout: READINESS_TIMEOUT_MS, maxBuffer: 1 << 20, encoding: "utf8" }, (error, stdout) => {
      if (error && (error as NodeJS.ErrnoException).code === "ENOENT") {
        refuse(`the readiness check could not run (${python} was not found). ${READINESS_ADVICE}`);
      } else if (error && (error as { killed?: boolean }).killed) {
        refuse(`the readiness check did not finish in ${READINESS_TIMEOUT_MS / 1000} s. ${READINESS_ADVICE}`);
      } else if (error) {
        refuse(`the readiness check could not run (${error.message}). ${READINESS_ADVICE}`);
      } else {
        resolve(readinessOf(stdout));
      }
    });
  });
}
