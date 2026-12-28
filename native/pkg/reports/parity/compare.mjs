import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import FakeTimers from "@sinonjs/fake-timers";
import { JSDOM } from "jsdom";
import { session } from "./sessions.mjs";
import { HELP, SPECIAL } from "./special.mjs";

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
const PART = process.argv[2];
const SEEDS = Number(process.argv[3]);
const ZONES = ["UTC", "America/Los_Angeles", "Asia/Kolkata", "Australia/Lord_Howe", "America/Argentina/Buenos_Aires"];
assert.equal(new Intl.DateTimeFormat().resolvedOptions().locale, "en-US");

const { window } = new JSDOM("<!DOCTYPE html>", { pretendToBeVisual: true });
Object.assign(globalThis, { window, document: window.document, IS_REACT_ACT_ENVIRONMENT: true });
Object.defineProperty(globalThis, "navigator", { value: window.navigator, configurable: true });
const complaints = [];
console.error = (...what) => complaints.push(what.join(" "));
const clock = FakeTimers.withGlobal(window).install({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });

const { player } = await import("./.build/original.mjs");
const playOriginal = player(window, clock);

const folder = mkdtempSync(join(tmpdir(), "reports-"));
process.on("exit", () => rmSync(folder, { recursive: true, force: true }));
function playNative(sessions, zone) {
  const file = join(folder, "sessions.json");
  writeFileSync(file, JSON.stringify(sessions));
  const said = execFileSync(here(".build/reports"), [file], { env: { TZ: zone }, encoding: "utf8", maxBuffer: 2 ** 30 });
  return said.trimEnd().split("\n").map((line) => JSON.parse(line));
}

async function both(sessions, zone) {
  process.env.TZ = zone;
  const old = [];
  for (const s of sessions) old.push(await playOriginal(s));
  return [old, playNative(sessions, zone)];
}

const open = (at, events) => events.findLast((e) => e.at <= at && (e.do === "open" || e.do === "close"))?.do === "open";
const seen = { sessions: 0, calls: 0, shots: 0, texts: 0, bars: 0, afterClosing: 0 };

function expected({ calls, shots }, { events }) {
  const kept = calls.filter(([at, call]) => call === "close" || open(at, events));
  seen.afterClosing += calls.length - kept.length;
  return { calls: kept, shots: shots.map((s) => s && { ...s, texts: s.texts.map((t) => HELP[t] ?? t) }) };
}

function same(want, got) {
  assert.deepEqual(got.calls, want.calls);
  assert.equal(got.shots.length, want.shots.length);
  want.shots.forEach((a, i) => {
    const b = got.shots[i];
    assert.deepEqual(b?.texts, a?.texts);
    assert.equal(b?.marks.length, a?.marks.length);
    a?.marks.forEach((mark, j) => {
      if (!Array.isArray(mark)) return assert.equal(b.marks[j], mark);
      assert.equal(b.marks[j][1], mark[1]);
      assert.ok(Math.abs(b.marks[j][0] - mark[0]) < 1e-9, `bar ${b.marks[j][0]} is not ${mark[0]}`);
      seen.bars++;
    });
    if (a) sameDrawing(a, b.drawn);
    seen.texts += a?.texts.length ?? 0;
    seen.shots++;
  });
  seen.calls += want.calls.length;
}

// Both come from look.screen's own frame and close button.
const LOOK_FAULTS = [
  "LayoutRule.TinyHitTarget: interactive button smaller than minimum hit-target size esc to close",
  "LayoutRule.SquircleClip: clipping container with squircle corners clips to a circular arc",
];
const letters = (texts) => texts.join("").replace(/\s+/g, "").toUpperCase();

function sameDrawing({ texts, marks }, drawn) {
  assert.equal(letters(drawn.texts), letters(texts));
  const bars = marks.filter(Array.isArray).map(([percent, what]) =>
    / opens?$/.test(what) ? [Math.max(percent, (4 / 47) * 100), "spark"] : [percent, what || "accent"]);
  assert.equal(drawn.marks.length, bars.length);
  bars.forEach(([percent, what], i) => {
    assert.equal(drawn.marks[i][1], what);
    assert.ok(Math.abs(drawn.marks[i][0] - percent) < 0.01, `drawn bar ${drawn.marks[i][0]} is not ${percent}`);
  });
  assert.deepEqual(drawn.faults.filter((f) => !LOOK_FAULTS.includes(f.trim())), []);
}

const failures = [];
const attempt = (what, check) => {
  try {
    check();
  } catch (e) {
    failures.push(`${what}\n${e.message}`);
  }
};

if (PART === "special") {
  const [old, native] = await both(SPECIAL.map(([, s]) => s), "UTC");
  SPECIAL.forEach(([title, , show, was, is], i) => {
    attempt(`old app: ${title}`, () => assert.equal(show(old[i]), was));
    attempt(`new app: ${title}`, () => assert.equal(show(native[i]), is));
    console.log(`special: ${title}\n  old ${JSON.stringify(show(old[i]))}\n  new ${JSON.stringify(show(native[i]))}`);
  });
  const events = [{ at: 0, do: "open", what: "help" }, { at: 50, do: "shot" }];
  const [[oldHelp], [newHelp]] = await both([{ ...session(1), events }], "UTC");
  for (const [was, is] of Object.entries(HELP)) {
    attempt(`help: ${was}`, () => assert.ok(oldHelp.shots[0].texts.includes(was) && newHelp.shots[0].texts.includes(is)));
    console.log(`help text\n  old ${was}\n  new ${is}`);
  }
} else {
  const nth = ZONES.indexOf(PART);
  const seeds = Array.from({ length: SEEDS }, (_, n) => n + 1).filter((n) => n % ZONES.length === nth);
  const sessions = seeds.map(session);
  const [old, native] = await both(sessions, PART);
  seeds.forEach((seed, n) => attempt(`seed ${seed}`, () => same(expected(old[n], sessions[n]), native[n])));
  seen.sessions = seeds.length;
}

attempt("the original complained", () => assert.deepEqual(complaints, []));
for (const f of failures.slice(0, 5)) console.log(`FAIL ${PART}: ${f}\n`);
const amounts = PART === "special" ? `${SPECIAL.length} cases, ${Object.keys(HELP).length} help texts` : Object.entries(seen).map(([what, n]) => `${n} ${what}`).join(", ");
console.log(`${PART}: ${amounts}, ${failures.length} failures`);
process.exit(failures.length ? 1 : 0);
