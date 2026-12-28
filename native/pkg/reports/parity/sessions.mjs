const DAY = 86_400_000;
export const LOG = "/Users/someone/Library/Application Support/smallcast/analytics.jsonl";

export function random(seed) {
  let a = seed * 2654435761;
  const next = () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 2 ** 32;
  };
  const upTo = (n) => Math.floor(next() * (n + 1));
  return {
    chance: (p) => next() < p,
    upTo,
    between: (a, b) => a + upTo(b - a),
    of: (list) => list[upTo(list.length - 1)],
    size: (bits) => Math.floor(2 ** (next() * bits)),
    fraction: next,
  };
}

const WORDS = [
  "alpha", "Beta", "déjà", "日本", "😀", "e\u0301", '"', "\\", "<b>", "&amp;", "$x", "${y}", "\t", "\n", "\u00a0", "  ", "0", "null", "·", "—",
  "a very long name that goes on and on ".repeat(12), "nospaces".repeat(60),
];
function name(r) {
  const words = Array.from({ length: r.between(1, 4) }, () => r.of(WORDS)).join("");
  return words.trim() ? words : name(r);
}

const CARRY = (n) => [[1, 0], [2, 1], [3, 2]].some(([i, places]) => (n / 1024 ** i).toFixed(places) === (1024).toFixed(places));
export function bytes(r) {
  const n = r.of([
    () => r.size(53), () => r.upTo(2000), () => r.of([1, 2, 8, 16, 18, 36, 64, 128, 512]) * 1024 ** 3,
    () => 1024 ** r.between(1, 4) * r.between(1, 1023) + r.between(-1, 1), () => 1024 ** r.between(1, 3) * (r.upTo(4000) + 0.5),
  ])();
  return CARRY(n) ? bytes(r) : n;
}

const load = (r) => r.of([() => r.fraction() * 40, () => r.upTo(3000) / 100, () => r.upTo(800) / 8 + 0.005, () => r.upTo(200) / 8, () => r.size(20)])();

export function stats(r) {
  const [mem, disk] = [bytes(r) || 1, bytes(r) || 1];
  const part = (n) => r.of([() => Math.min(n, bytes(r)), () => Math.floor(n * r.fraction()), () => Math.floor(n * r.of([0.75, 0.9, 0.005, 0.125, 1]))])();
  const used = (n) => {
    const u = part(n);
    return CARRY(u) ? used(n) : u;
  };
  const cores = r.of([2, 8, 10, 12, 16, 64]);
  const battery = r.chance(0.7);
  return {
    load_1m: r.chance(0.3) ? cores * r.of([0.6, 0.9, 1, 0.125, 0.905]) : load(r), load_5m: load(r), load_15m: load(r),
    cpu_count: cores, cpu_brand: r.of(["Apple M4 Pro", name(r)]),
    mem_total: mem, mem_used: used(mem), mem_pressure: r.of([null, "Normal", "Warning", "Critical"]),
    disk_total: disk, disk_used: used(disk), disk_path: r.of(["/", "/Volumes/" + name(r)]),
    battery_percent: battery ? r.of([0, 14, 15, 29, 30, 100, r.upTo(100)]) : null,
    battery_state: battery ? r.of([null, "charging", "discharging", "AC attached"]) : null,
    battery_time_remaining: battery ? r.of([null, "4:23 remaining", "0:00 remaining"]) : null,
    thermal_pressure: r.of(["Nominal", "Nominal", "Throttled (limit 80%, speed 70%)", null]),
    uptime_secs: r.of([0, 59, 60, 3599, 3600, 86399, 86400, r.size(32)]),
    host_name: r.of(["mac-studio", name(r)]), os_version: r.of(["macOS 26.1", name(r)]), model: r.of(["Mac16,8", name(r)]),
  };
}

const ZONE_CHANGES = [Date.UTC(2026, 2, 8, 10), Date.UTC(2026, 9, 3, 15, 30), Date.UTC(2026, 10, 1, 9)];
const moment = (r) =>
  r.of([() => null, () => 0, () => 1, () => r.of(ZONE_CHANGES) + r.between(-7_200_000, 7_200_000), () => r.upTo(80 * 365 * DAY)])();

function dwell(r) {
  const n = r.of([() => r.upTo(1200), () => r.upTo(70_000), () => r.upTo(4000) * 50, () => r.upTo(500) * 500, () => r.size(45)])();
  return n >= 59_500 && n % 60_000 >= 59_500 ? dwell(r) : n;
}

export function summary(r) {
  if (r.chance(0.1)) {
    return {
      log_path: LOG, total_events: 0, opens: 0, executes: 0, no_results: 0, success_rate: null, top_queries: [], top_items: [],
      kind_breakdown: [], daily_opens: [], avg_dwell_ms: null, first_event_ts: null, last_event_ts: null,
    };
  }
  const bits = r.of([3, 10, 30, 52]);
  const ranked = (most, make) => {
    const seen = new Set();
    const rows = Array.from({ length: r.upTo(most) }, () => make()).filter((x) => !seen.has(JSON.stringify(x)) && seen.add(JSON.stringify(x)));
    const counts = rows.map(() => r.size(bits)).sort((a, b) => b - a);
    return rows.map((x, i) => ({ ...x, count: counts[i] }));
  };
  const kind = () => r.of(["command", "snippet", "quicklink", "app", "file", "github_pr", "unknown", "élan", "Docker", "日本", "😀"]);
  const first = Date.UTC(2023, 11, 1) + r.upTo(1200) * DAY;
  const days = r.chance(0.8) ? r.between(2, 30) : 0;
  const executes = r.size(bits);
  return {
    log_path: LOG, total_events: r.size(bits), opens: r.size(bits), executes, no_results: r.size(bits) - 1,
    success_rate: r.of([null, 0, 1, 0.125, 0.005, 0.285, 0.995, r.upTo(executes) / executes]),
    top_queries: ranked(10, () => ({ q: name(r) })), top_items: ranked(10, () => ({ name: name(r), kind: kind() })),
    kind_breakdown: ranked(8, () => ({ kind: kind() })),
    daily_opens: Array.from({ length: days }, (_, i) => ({
      day: new Date(first + i * DAY).toISOString().slice(0, 10), count: r.chance(0.1) ? 0 : r.size(bits),
    })),
    avg_dwell_ms: r.chance(0.1) ? null : dwell(r), first_event_ts: moment(r), last_event_ts: moment(r),
  };
}

const LONGEST = 400;

function replies(r, make, errors) {
  return Array.from({ length: 7 }, () => {
    const delay = r.between(1, LONGEST / 50) * 50 - 25;
    return r.chance(errors) ? { delay, error: name(r) } : { delay, ok: make?.(r) ?? null };
  });
}

// Event times differ modulo 50 and answers take 25 more, so nothing ever happens twice in one millisecond.
export function session(seed) {
  const r = random(seed);
  const events = [];
  let at = 0;
  let nth = 0;
  const later = (from, to = from + 1500) => (at = Math.ceil((at + r.between(from, to)) / 50) * 50 + (nth++ % 25));
  const add = (does, what) => events.push({ at, do: does, what });
  const look = (times) => {
    for (let i = r.upTo(times); i > 0; i--) {
      later(0, 900);
      add("shot");
    }
  };
  for (let visit = r.between(1, 2); visit > 0; visit--) {
    const screen = r.of(["stats", "stats", "stats", "analytics", "analytics", "analytics", "analytics", "help"]);
    later(500);
    add("open", screen);
    let tick = at;
    let auto = true;
    look(3);
    for (let step = r.upTo(5); step > 0; step--) {
      if (screen === "stats") {
        const what = r.of(["auto-refresh", "Refresh", "Copy"]);
        later(500);
        if (what === "Refresh") {
          while (auto && ((at - tick) % 2000 < LONGEST + 50 || (at - tick) % 2000 > 1950 - LONGEST)) later(50, 300);
        }
        add("click", what);
        if (what === "auto-refresh") [auto, tick] = [!auto, at];
      } else if (screen === "analytics") {
        later(2 * LONGEST + 100);
        r.chance(0.5) ? add("clear", "Clear log") : add("click", "Refresh");
      }
      look(3);
    }
    later(0, r.of([0, 2500]));
    add("shot");
    later(0, r.of([0, 600]));
    add("close");
  }
  later(1000);
  add("shot");
  const answers = {
    system_stats: replies(r, stats, 0.1), analytics_summary: replies(r, summary, 0.1), analytics_clear: replies(r, null, 0.2),
  };
  // A first load that fails is a special case: the old app stays blank.
  for (const { at, what } of events.filter((e) => e.do === "open")) {
    for (const [call, make] of [["system_stats", stats], ["analytics_summary", summary]]) {
      const all = answers[call];
      if (all[at % all.length].error) all[at % all.length] = { delay: 25, ok: make(r) };
    }
  }
  return { log_path: LOG, confirm: r.of(["Delete", "Cancel"]), events, replies: answers };
}
