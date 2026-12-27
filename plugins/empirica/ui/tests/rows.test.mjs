// elements/views/rows.js: one run as one row of two lines. Property tests over generated page lines (fast-check, fixed seed, bounded)
// for each part the row says: the ask chip and its host and session, the goal clipped or unread, the time (asked or
// updated), the attempt badge, the claims meter, the standing in words, the link, the current and the keyboard's row, the spacers of a window. Strings in, no DOM.
import assert from "node:assert/strict";
import { test } from "vitest";
import fc from "fast-check";
globalThis.HTMLElement ??= class {};
const { claimsMeter, rowHtml, windowHtml } = await import("../elements/views/rows.js");
const { ago, esc, stateHtml, t } = await import("../elements/core/element.js");
const copy = (await import("../copy/en.json", { with: { type: "json" } })).default;
const enums = (await import("../enums.json", { with: { type: "json" } })).default;
const catalogue = (await import("../catalogue.json", { with: { type: "json" } })).default;

const RUNS = { seed: 20261015, numRuns: 120 };
const NOW = Date.UTC(2026, 9, 13, 12);
const standings = enums.standing;
const asks = Object.keys(copy).filter((k) => /^ask\.[a-z_]+$/.test(k)).map((k) => k.slice(4));
const word = fc.stringMatching(/^[A-Za-z0-9 <>&"'·.-]{0,200}$/);
const id = fc.stringMatching(/^[0-9a-f]{12}$/);
const line = fc.record({
  id, key: fc.stringMatching(/^[a-z]{1,8}\/r[0-9]{1,3}\/[1-3]$/), standing: fc.constantFrom(...standings),
  ask: fc.option(fc.constantFrom(...asks)), goal: fc.option(word), host: fc.option(fc.constantFrom("claude", "pi", "other-host")),
  session: fc.option(word), generation: fc.integer({ min: 1, max: 5 }), project_label: word,
  asked_at: fc.option(fc.integer({ min: (NOW / 1000) - 9e6, max: NOW / 1000 })), updated: fc.option(fc.integer({ min: (NOW / 1000) - 9e6, max: NOW / 1000 })),
  progress: fc.option(fc.integer({ min: 0, max: 30 }).chain((required) => fc.record({ required: fc.constant(required), approved: fc.integer({ min: 0, max: required }) }))),
});
const ctx = (extra = {}) => ({ href: (x) => `?run=${x}`, now: NOW, open: null, here: null, ...extra });
const chip = (html) => /<span class="[^"]*" data-ask>([^<]*)<\/span>/.exec(html)?.[1] ?? null;
const hostPart = (html) => /<span class="[^"]*" data-host[^>]*>([^<]*)<\/span>/.exec(html)?.[1] ?? null;
const goalPart = (html) => /data-goal>(.*?)<\/span><span class="w-time/s.exec(html)?.[1];
const timePart = (html) => /<span class="w-time [^"]*" title="[^"]*" data-time>([^<]*)<\/span>/.exec(html)?.[1];
const timeTitle = (html) => /<span class="w-time [^"]*" title="([^"]*)" data-time>/.exec(html)?.[1];

test("only a run filed under Needs a human with an ask shows the ask chip, in the ask's words, then its host and session", () => {
  fc.assert(fc.property(line, (r) => {
    const html = rowHtml(r, ctx()), asked = r.standing === "needs_human" && r.ask !== null;
    assert.equal(chip(html), asked ? t(`ask.${r.ask}`) : null);
    // the host's name (an unknown host by its id), then the session, each left out when there is none
    const short = (x) => x.length > catalogue.session_short ? `${x.slice(0, catalogue.session_short)}…` : x;
    const said = [r.host === null ? null : (copy[`host.${r.host}`] ?? esc(r.host)), r.session ? esc(short(r.session)) : null].filter(Boolean).join(copy["list.join"]);
    assert.equal(hostPart(html), asked ? said : null);
    assert.equal(/bg-tone-human-tint/.test(html), asked);
  }), RUNS);
});

test("an asking run with no host recorded says only its session; with neither, nothing beside its ask", () => {
  const r = { id: "c".repeat(12), key: "k", standing: "needs_human", ask: asks[0], goal: "g", host: null, session: "s1", generation: 1, progress: null, project_label: "p", asked_at: null, updated: null };
  assert.equal(hostPart(rowHtml(r, ctx())), "s1");
  assert.equal(hostPart(rowHtml({ ...r, session: null }, ctx())), "");
  assert.equal(hostPart(rowHtml({ ...r, host: "pi" }, ctx())), `${copy["host.pi"]}${copy["list.join"]}s1`);
});

test("a host's session id is its short form on the row, the whole id in its title (L5)", () => {
  const uuid = "01a139b1-de3f-74f4-98f7-695561e5170b";
  const r = { id: "c".repeat(12), key: "k", standing: "needs_human", ask: asks[0], goal: "g", host: "pi", session: uuid, generation: 1, progress: null, project_label: "p", asked_at: null, updated: null };
  const html = rowHtml(r, ctx());
  assert.equal(hostPart(html), `${copy["host.pi"]}${copy["list.join"]}${uuid.slice(0, 8)}…`);
  assert.match(html, new RegExp(`title="${uuid}"`), "the whole id is its title");
  assert.equal(catalogue.session_short, 8);
});

test("the time is when it was asked for a run asking, else when it was last updated", () => {
  fc.assert(fc.property(line, (r) => {
    const asked = r.standing === "needs_human" && r.ask !== null;
    const at = asked ? r.asked_at : r.updated, when = typeof at === "number" ? ago(at, NOW) : t("time.unknown.short");
    assert.equal(timePart(rowHtml(r, ctx())), esc(asked ? t("row.asked", { when }) : when));
    assert.equal(timeTitle(rowHtml(r, ctx())), esc(asked ? t("row.asked", { when: ago(at, NOW) }) : ago(at, NOW)), "the whole time in its title");
  }), RUNS);
  const r = { id: "a".repeat(12), key: "k", standing: "needs_human", ask: asks[0], goal: "g", host: null, session: null, generation: 1, progress: null, project_label: "p", asked_at: NOW / 1000 - 7200, updated: NOW / 1000 - 60 };
  assert.equal(timePart(rowHtml(r, ctx())), esc(t("row.asked", { when: ago(NOW / 1000 - 7200, NOW) })));
  assert.notEqual(ago(NOW / 1000 - 7200, NOW), ago(NOW / 1000 - 60, NOW), "the two times differ, so the row says the one it should");
  assert.equal(timePart(rowHtml({ ...r, standing: "proven" }, ctx())), esc(ago(NOW / 1000 - 60, NOW)));
  assert.equal(timePart(rowHtml({ ...r, ask: null }, ctx())), esc(ago(NOW / 1000 - 60, NOW)), "needs a human but nothing asked: the update");
});

test("a time not recorded is a short word in the fixed time column, the whole sentence in its title", () => {
  const r = { id: "a".repeat(12), key: "k", standing: "needs_human", ask: asks[0], goal: "g", host: null, session: null, generation: 1, progress: null, project_label: "p", asked_at: null, updated: null };
  const html = rowHtml(r, ctx());
  assert.equal(timePart(html), esc(t("row.asked", { when: t("time.unknown.short") })));
  assert.equal(timeTitle(html), esc(t("row.asked", { when: t("time.unknown") })));
  assert.ok(timePart(html).length <= "asked 10 days ago".length, "no longer than a relative time");
  assert.ok(timePart(rowHtml({ ...r, standing: "proven" }, ctx())) === esc(t("time.unknown.short")));
});

test("the goal is escaped and clipped to 140 characters with an ellipsis; an unread goal says so", () => {
  fc.assert(fc.property(line, (r) => {
    const g = goalPart(rowHtml(r, ctx()));
    if (r.goal === null) { assert.equal(g, `<span class="text-muted-foreground">${t("goal.unread")}</span>`); return; }
    const plain = r.goal.replace(/\s+/g, " ").trim();
    const want = plain.length > 140 ? `${plain.slice(0, 139).trimEnd()}…` : plain;
    assert.equal(g, esc(want));
  }), RUNS);
  assert.equal(goalPart(rowHtml({ id: "b".repeat(12), key: "k", standing: "proven", ask: null, goal: "x".repeat(141), host: null, session: null, generation: 1, progress: null, project_label: "p", asked_at: null, updated: null }, ctx())), `${"x".repeat(139)}…`);
  assert.equal(goalPart(rowHtml({ id: "b".repeat(12), key: "k", standing: "proven", ask: null, goal: "x".repeat(140), host: null, session: null, generation: 1, progress: null, project_label: "p", asked_at: null, updated: null }, ctx())), "x".repeat(140));
});

test("an attempt after the first says its number; the first says nothing", () => {
  fc.assert(fc.property(line, (r) => {
    const html = rowHtml(r, ctx()), badge = /<span class="[^"]*" data-attempt-badge>([^<]*)<\/span>/.exec(html)?.[1] ?? null;
    assert.equal(badge, r.generation > 1 ? t("row.attempt.short", { at: r.generation }) : null);
  }), RUNS);
});

test("a row is one link to its run, its standing in words first on its second line, current when open, in the tab order only when the keyboard is on it", () => {
  fc.assert(fc.property(line, fc.boolean(), fc.boolean(), (r, open, here) => {
    const html = rowHtml(r, ctx({ open: open ? r.id : "zzz", here: here ? r.id : "zzz" }));
    assert.match(html, new RegExp(`^<li data-row="${esc(r.key).replace(/[.*+?^${}()|[\]\\/]/g, "\\$&")}" data-id="${r.id}" class="border-b border-border">`));
    assert.equal((html.match(/<a /g) ?? []).length, 1);
    assert.ok(html.includes(`href="?run=${r.id}"`) && html.includes(`data-run="${r.id}"`));
    const tag = new RegExp(`data-run="${r.id}" ${open ? 'aria-current="true"' : ""} ${here ? "" : 'tabindex="-1"'}>`);
    assert.match(html, tag, "current when open, out of the tab order unless the keyboard is on it, nothing else");
    assert.ok(html.includes(`data-facts>${stateHtml("standing", r.standing, "small")}`), "the standing, glyph and word, leads the second line");
    assert.ok(html.indexOf("data-goal") < html.indexOf("data-facts"), "under the goal");
    assert.ok(html.includes(`data-project>${esc(r.project_label)}</span>`));
    assert.doesNotMatch(html, /undefined|null|NaN/);
  }), RUNS);
});

test("a window is its rows between two spacers, in order", () => {
  fc.assert(fc.property(fc.uniqueArray(line, { selector: (r) => r.id, maxLength: 8 }), (rs) => {
    const html = windowHtml(rs, ctx());
    assert.ok(html.startsWith(`<ul class="flex flex-col" data-rows><li aria-hidden="true" data-before></li>`) && html.endsWith(`<li aria-hidden="true" data-after></li></ul>`));
    assert.deepEqual([...html.matchAll(/data-id="([0-9a-f]{12})"/g)].map((m) => m[1]), rs.map((r) => r.id));
    assert.equal(html, `<ul class="flex flex-col" data-rows><li aria-hidden="true" data-before></li>${rs.map((r) => rowHtml(r, ctx())).join("")}<li aria-hidden="true" data-after></li></ul>`, "each row exactly, nothing between");
  }), RUNS);
});

test("the claims meter is the core's two counts: one square per claim, the approved filled, then the words; nothing unread", () => {
  fc.assert(fc.property(line, (r) => {
    const html = rowHtml(r, ctx()), meter = claimsMeter(r.progress);
    assert.ok(html.includes(meter), "the row carries the meter");
    if (r.progress === null) { assert.equal(meter, ""); return; }
    const { required, approved } = r.progress;
    if (!required) { assert.match(meter, new RegExp(t("row.claims.none"))); return; }
    const filled = (meter.match(/bg-tone-positive/g) ?? []).length, empty = (meter.match(/border border-muted-foreground/g) ?? []).length;
    if (required <= catalogue.row_meter_max) assert.deepEqual([filled, empty], [approved, required - approved]);
    else assert.equal(filled + empty, 0, "past the cap, words only");
    assert.ok(meter.includes(`<span>${t(required === 1 ? "row.claims.one" : "row.claims", { n: approved.toLocaleString(), total: required.toLocaleString() })}</span>`));
  }), RUNS);
});

test("under a heading that names its standing, a row shows the glyph alone (its word beside it in words mode)", () => {
  fc.assert(fc.property(line, (r) => {
    const html = rowHtml(r, ctx({ grouped: true }));
    assert.ok(html.includes(`data-facts>${stateHtml("standing", r.standing, "glyph")}`));
  }), RUNS);
});

test("in one project's list a row does not say the project again", () => {
  fc.assert(fc.property(line, (r) => {
    assert.ok(!rowHtml(r, ctx({ inProject: true })).includes("data-project"));
    assert.ok(rowHtml(r, ctx()).includes(`data-project>${esc(r.project_label)}</span>`));
  }), RUNS);
});
