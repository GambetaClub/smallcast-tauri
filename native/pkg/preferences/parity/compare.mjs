import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { availableParallelism } from "node:os";
import { fileURLToPath } from "node:url";
import { Worker } from "node:worker_threads";
import { models } from "./sessions.mjs";
import { cases, show } from "./special.mjs";

const SESSIONS = Number(process.argv[3] ?? 240);
const FIRST = Number(process.argv[4] ?? 1);
const LENGTH = 60;

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

function native(mode, all) {
  const path = fileURLToPath(new URL(`.build/${mode}.json`, import.meta.url));
  writeFileSync(path, JSON.stringify(all));
  const said = execFileSync(process.argv[2], [mode, path], { maxBuffer: 1 << 30, encoding: "utf8" });
  return said.trimEnd().split("\n").map((line) => JSON.parse(line));
}

const inWorker = (seeds) =>
  new Promise((resolve, reject) => {
    const done = [];
    const worker = new Worker(new URL("./worker.mjs", import.meta.url), { workerData: { seeds, pool, length: LENGTH } });
    // React leaves a message channel open, so a worker never ends by itself.
    worker.on("error", reject).on("message", (s) => {
      if (done.push(s) === seeds.length) worker.terminate().then(() => resolve(done));
    });
  });

function difference({ steps, seen }, got) {
  let want = [];
  let calls = [];
  for (const [i, step] of steps.entries()) {
    want.push(...seen[i].calls);
    calls.push(...got[i].calls);
    const at = `step ${i} ${JSON.stringify(step).slice(0, 300)}`;
    if (!got[i].screen) return { at, old: want, native: calls };
    const { screen } = seen[i];
    // Some steps are one for the old screen and two for the native one: compare after the second.
    if (!screen && steps[i + 1]?.do === "answer" && ["open", "press"].includes(step.do)) continue;
    if (!same(want, calls)) return { at, old: want, native: calls };
    want = [];
    calls = [];
    if (!screen) continue;
    // Fixed: the settings are there while git is still being asked for the status.
    const hidden = screen.findIndex((t) => t[1] === "Backup (Git)") + 1;
    let ours = got[i].screen;
    if (screen[hidden][0] === "section") ours = ours.toSpliced(hidden, ours.findIndex((t) => t[1] === "Import") - hidden);
    const k = Array.from({ length: Math.max(screen.length, ours.length) }, (_, n) => n).find((n) => !same(screen[n], ours[n]));
    if (k !== undefined) return { at, old: screen[k], native: ours[k] };
  }
}

let failed = 0;
const pool = models();
native("scores", pool).forEach((scores, i) => (pool[i].scores = scores));

const special = cases(pool);
const shown = [];
for (const c of special) shown.push(await show(c));
native("replay", shown.map((s) => s.steps)).forEach((got, i) => {
  const c = special[i];
  const ours = c.look({ calls: got.flatMap((g) => g.calls), screen: got.at(-1).screen ?? [] });
  const ok = same(shown[i].old, c.old) && same(ours, c.native);
  if (!ok) failed += 1;
  console.log(`${ok ? "ok  " : "FAIL"}  ${c.name}\n        old ${JSON.stringify(shown[i].old)}  native ${JSON.stringify(ours)}`);
});

const seeds = Array.from({ length: SESSIONS }, (_, i) => FIRST + i);
const hands = Math.min(availableParallelism(), 8);
const sessions = (await Promise.all(Array.from({ length: hands }, (_, h) => inWorker(seeds.filter((s) => s % hands === h))))).flat();
const replies = native("replay", sessions.map((s) => s.steps));
let wrong = 0;
sessions.forEach((s, i) => {
  const d = difference(s, replies[i]);
  if (d && ++wrong <= 5) console.log(`FAIL  session ${s.seed}, ${d.at}\n        old ${JSON.stringify(d.old)}\n        native ${JSON.stringify(d.native)}`);
});
const steps = sessions.reduce((n, s) => n + s.steps.length, 0);
console.log(`${special.length - failed} of ${special.length} special cases, ${SESSIONS - wrong} of ${SESSIONS} sessions (${steps} steps) agree`);
process.exit(failed + wrong ? 1 : 0);
