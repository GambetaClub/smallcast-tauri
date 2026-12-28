import { spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import * as original from "./palette.gen.mjs";
import { calcCase, collationCase, fileQueryCase, rankCase, recentsCase, trainCase } from "./cases.mjs";

const [port, rust] = process.argv.slice(2);
const TOLERANCE = 1e-9;

function run(command, args, cases) {
  const { status, stdout, stderr } = spawnSync(command, args, {
    input: cases.map((c) => JSON.stringify(c) + "\n").join(""),
    encoding: "utf8",
    maxBuffer: 1 << 30,
  });
  if (status !== 0) throw new Error(`${command} ${args} exited ${status}: ${stderr}`);
  return stdout.trimEnd().split("\n").map((line) => JSON.parse(line));
}

function same(a, b) {
  if (typeof a === "number" && typeof b === "number") return a === b || Math.abs(a - b) <= TOLERANCE * Math.max(1, Math.abs(a));
  if (typeof a !== "object" || typeof b !== "object" || !a || !b) return a === b;
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((k) => k in b && same(a[k], b[k]));
}

const fileSearch = (query) => {
  const o = original.parseFileQuery(query);
  return {
    ...(o.query ? { query: o.query } : {}),
    ...(o.extensions ? { extensions: o.extensions } : {}),
    images: o.category === "image",
    folders: !!o.folders,
    newest_first: !!o.sort_by_mtime,
    ...(o.limit ? { limit: o.limit } : {}),
  };
};
const touched = ({ recents, key, now_ms }) =>
  Object.entries(original.touch(recents, key, now_ms)).map(([key, at_ms]) => ({ key, at_ms }));

// The two JSON writers print an f32 with different digits, so compare the f32 values.
const floats = ({ state, scores }) => ({
  state: { ...state, weights: state.weights.map(Math.fround) },
  scores: Object.fromEntries(Object.entries(scores).map(([key, score]) => [key, Math.fround(score)])),
});

const trainCases = Array.from({ length: 300 }, trainCase);
const trained = run(rust, [], trainCases);
const savedCases = trained.map(({ saved }, i) => ({ saved, score_at_ms: trainCases[i].score_at_ms }));

const many = (n, make) => Array.from({ length: n }, () => make(original));
const suites = [
  ["rank", "rank", many(4000, rankCase), (cases) => cases.map(original.rank)],
  ["localeCompare", "rank", many(1500, collationCase), (cases) => cases.map(original.rank)],
  ["calc", "calc", many(6000, calcCase), (cases) => cases.map(original.evaluateMath)],
  ["file query", "files", many(1000, fileQueryCase), (cases) => cases.map(fileSearch)],
  ["recents", "recents", many(500, recentsCase), (cases) => cases.map(touched)],
  ["recommender", "train", trainCases, () => trained.map(floats)],
  ["saved state", "load", savedCases, () => trained.map(floats)],
];

let failed = 0;
mkdirSync(new URL("out", import.meta.url), { recursive: true });
for (const [name, mode, cases, reference] of suites) {
  const want = reference(cases);
  const got = run(port, [mode], cases).map((answer) => (answer?.state ? floats(answer) : answer));
  if (got.length !== want.length) throw new Error(`${name}: ${got.length} answers for ${want.length} cases`);
  const wrong = cases.map((input, i) => ({ input, want: want[i], got: got[i] })).filter((c) => !same(c.want, c.got));
  console.log(`${name.padEnd(14)} ${String(cases.length).padStart(5)} cases  ${wrong.length} mismatches`);
  if (!wrong.length) continue;
  failed += wrong.length;
  const file = new URL(`out/${mode}-${name.replace(" ", "-")}.json`, import.meta.url);
  writeFileSync(file, JSON.stringify(wrong, null, 1));
  console.log(`  first: ${JSON.stringify(wrong[0].want).slice(0, 200)}\n    got: ${JSON.stringify(wrong[0].got).slice(0, 200)}`);
}
process.exit(failed ? 1 : 0);
