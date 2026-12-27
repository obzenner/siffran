// One run as one row of two lines (UI.md, Rows): the goal and its time, then where it stands in words (its standing, what is
// asked, how far its claims are, which attempt, the project, and for a run that needs a human which host). The core's
// sentences, session paths and reason text are never here; they are in the sheet. Pure strings: the list renders hundreds
// of these, so a row is not an element.
import { ago, clip, count, esc, hostName, joined, num, stateHtml, t, when } from "../core/element.js";
import catalogue from "../../catalogue.json" with { type: "json" };

/** A host's session id as a row shows it: its first `session_short` characters (a UUID's first group), the rest elided. */
const shortId = (s) => (s.length > catalogue.session_short ? `${s.slice(0, catalogue.session_short)}…` : s);

/** How far the run's scoped claims are, the core's two counts as the line carries them: one square per claim (the approved
 * ones filled) while there are at most `row_meter_max`, and the words; nothing for a run not read. */
export function claimsMeter(progress) {
  if (progress === null || progress === undefined) return "";
  const { approved, required } = progress;
  if (!required) return `<span class="shrink-0" data-progress>${t("row.claims.none")}</span>`;
  const squares = required <= catalogue.row_meter_max
    ? `<span class="flex items-center gap-3xs" aria-hidden="true">${Array.from({ length: required }, (_, i) => `<span class="size-xs rounded-s ${i < approved ? "bg-tone-positive-mark" : "border border-muted-foreground"}"></span>`).join("")}</span>` : "";
  return `<span class="flex shrink-0 items-center gap-xs" data-progress>${squares}<span>${count("row.claims", required, { n: num(approved), total: num(required) })}</span></span>`;
}

/** @param {object} r a page line (/api/runs, /api/search) @param {{href:(id:string)=>string, now:number, open:?string, here:?string, grouped?:boolean}} ctx
 * `open` is the run whose sheet is open; `here` the one the keyboard is on; `grouped` when the row sits under a heading
 * that names its standing (the home's groups): the glyph alone then, its word in the heading, beside it in words mode;
 * `inProject` when the list is one project's: the project is not said again on every row. */
export function rowHtml(r, ctx) {
  // only a run filed under Needs a human shows its ask: a host that has not looked for a dialog (not_ended) owes no question yet
  const asked = r.standing === "needs_human" && r.ask !== null;
  const goal = r.goal === null ? `<span class="text-muted-foreground">${t("goal.unread")}</span>` : esc(clip(r.goal, 140));
  const ask = asked ? `<span class="shrink-0 rounded-m bg-tone-human-tint px-xs font-medium text-tone-human" data-ask>${t(`ask.${r.ask}`)}</span>` : "";
  const host = asked ? `<span class="ev-optional hidden min-w-0 truncate md:inline" data-host${r.session ? ` title="${esc(r.session)}"` : ""}>${joined(r.host === null ? "" : hostName(r.host), esc(shortId(r.session ?? "")))}</span>` : "";
  // an attempt after the first says so on every row, so attempts at one run never read as unrelated runs
  const attempt = r.generation > 1 ? `<span class="shrink-0" data-attempt-badge>${t("row.attempt.short", { at: r.generation })}</span>` : "";
  // the time column is a fixed width and relative: its title is the exact moment (or that none was recorded)
  const at = asked ? r.asked_at : r.updated, short = typeof at === "number" ? ago(at, ctx.now) : t("time.unknown.short");
  const exact = typeof at === "number" ? when(at) : t("time.unknown");
  const time = asked ? t("row.asked", { when: short }) : short, full = asked ? t("row.asked", { when: exact }) : exact;
  return `<li data-row="${esc(r.key)}" data-id="${r.id}" class="border-b border-border">
    <a class="ev-row flex h-row flex-col justify-center gap-3xs px-s hover:bg-muted" href="${esc(ctx.href(r.id))}" data-run="${r.id}" ${ctx.open === r.id ? 'aria-current="true"' : ""} ${ctx.here === r.id ? "" : 'tabindex="-1"'}>
      <span class="flex min-w-0 items-center gap-s"><span class="min-w-0 flex-1 truncate font-prose text-m" data-goal>${goal}</span><span class="w-time shrink-0 overflow-hidden text-ellipsis whitespace-nowrap text-right text-xs tabular-nums text-muted-foreground" title="${esc(full)}" data-time>${esc(time)}</span></span>
      <span class="flex min-w-0 items-center gap-s overflow-hidden whitespace-nowrap text-xs text-muted-foreground" data-facts>${stateHtml("standing", r.standing, ctx.grouped ? "glyph" : "small")}${ask}${claimsMeter(r.progress)}${attempt}${ctx.inProject ? "" : `<span class="ev-optional hidden min-w-0 truncate sm:inline" data-project>${esc(r.project_label)}</span>`}${host}</span>
    </a>
  </li>`;
}

/** The rows of a list as the window shows them. The rows not drawn are the list's own padding above and below (set by the
 * caller, which measures a row), never spacer items: a morph may hand any item of the list to a row, and a spacer's
 * height would go with it (rows drawn over each other). */
export const windowHtml = (rows, ctx) => `<ul class="flex flex-col" data-rows>${rows.map((r) => rowHtml(r, ctx)).join("")}</ul>`;
