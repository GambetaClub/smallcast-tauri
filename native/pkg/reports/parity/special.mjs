import { LOG } from "./sessions.mjs";

const STATS = {
  load_1m: 1, load_5m: 2, load_15m: 3, cpu_count: 8, cpu_brand: "Apple M4", mem_total: 2 ** 34, mem_used: 2 ** 33, mem_pressure: "Normal",
  disk_total: 2 ** 40, disk_used: 2 ** 39, disk_path: "/", battery_percent: null, battery_state: null, battery_time_remaining: null,
  thermal_pressure: "Nominal", uptime_secs: 60, host_name: "mac", os_version: "macOS 26.1", model: "Mac16,8",
};
const SUMMARY = {
  log_path: LOG, total_events: 9, opens: 5, executes: 4, no_results: 0, success_rate: 1, top_queries: [], top_items: [], kind_breakdown: [],
  daily_opens: [{ day: "2026-02-28", count: 2 }, { day: "2026-03-01", count: 3 }], avg_dwell_ms: 900, first_event_ts: 1e12, last_event_ts: 1e12,
};

const answer = (ok, delay = 25) => [{ delay, ok }];
const failure = (delay = 25) => [{ delay, error: "it broke" }];
const run = (events, replies = {}, confirm = "Delete") => ({
  log_path: LOG, confirm,
  events: events.map(([at, does, what]) => ({ at, do: does, what })),
  replies: { system_stats: answer(STATS), analytics_summary: answer(SUMMARY), analytics_clear: answer(null), ...replies },
});
const glance = (screen, replies) => run([[0, "open", screen], [100, "shot"]], replies);
const stats = (changes) => glance("stats", { system_stats: answer({ ...STATS, ...changes }) });
const summary = (changes) => glance("analytics", { analytics_summary: answer({ ...SUMMARY, ...changes }) });

const names = ({ calls }) => calls.map(([, call]) => call).join(" ");
const times = ({ calls }) => calls.map(([at, call]) => `${at} ${call}`).join(", ");
const near = (label, after = 1) => ({ shots }) => shots.at(-1).texts.slice(shots.at(-1).texts.indexOf(label)).slice(0, after + 1).join(" | ");
const starting = (start) => ({ shots }) => shots.at(-1).texts.find((t) => t.startsWith(start));
const body = ({ shots }) => shots.at(-1).texts.slice(2).join(" | ");

export const HELP = {
  "Clear filter / close": "Close",
  "Drops the active filter chip first, then closes the palette.": "Closes the palette.",
  "Newest screenshots first, side preview, ↵ copies path.": "Newest screenshots first, side preview, ↵ copies the image.",
  "Pings the GitHub Releases endpoint and downloads + installs a newer signed bundle. Auto-runs on launch unless disabled in Preferences.":
    "Does nothing yet: this version cannot update itself, and the command only says so.",
};

export const SPECIAL = [
  ["Clear log waits for the answer to its question",
    run([[0, "open", "analytics"], [100, "clear", "Clear log"], [200, "shot"]], {}, "tauri"), names,
    "analytics_summary confirm analytics_clear analytics_summary", "analytics_summary confirm"],
  ["a slow answer is not asked for twice",
    run([[0, "open", "stats"], [4900, "shot"]], { system_stats: answer(STATS, 4500) }), times,
    "0 system_stats, 2000 system_stats, 4000 system_stats", "0 system_stats"],
  ["Refresh does not ask again while an answer is on its way",
    run([[0, "open", "stats"], [101, "click", "Refresh"], [303, "click", "Refresh"], [650, "shot"]],
      { system_stats: [...answer(STATS), ...answer(STATS, 500)] }), times,
    "0 system_stats, 101 system_stats, 303 system_stats", "0 system_stats, 101 system_stats"],
  ["reopening waits for the answer already on its way",
    run([[0, "open", "stats"], [100, "close"], [200, "open", "stats"], [1900, "shot"]], { system_stats: answer(STATS, 1000) }), times,
    "0 system_stats, 100 close, 200 system_stats", "0 system_stats, 100 close"],
  ["reopened analytics does not load twice at once",
    run([[0, "open", "analytics"], [100, "close"], [200, "open", "analytics"], [2500, "shot"]], { analytics_summary: answer(SUMMARY, 1000) }), times,
    "0 analytics_summary, 100 close, 200 analytics_summary", "0 analytics_summary, 100 close, 1000 analytics_summary"],
  ["a failure after closing is not shown",
    run([[0, "open", "stats"], [100, "close"], [900, "shot"]], { system_stats: failure(500) }), times,
    "0 system_stats, 100 close, 500 error", "0 system_stats, 100 close"],
  ["nothing is loaded after closing",
    run([[0, "open", "analytics"], [100, "clear", "Clear log"], [200, "close"], [900, "shot"]], { analytics_clear: answer(null, 500) }), times,
    "0 analytics_summary, 100 confirm, 100 analytics_clear, 200 close, 600 analytics_summary",
    "0 analytics_summary, 100 confirm, 100 analytics_clear, 200 close"],
  ["Refresh does not load the log while it is being cleared",
    run([[0, "open", "analytics"], [100, "clear", "Clear log"], [200, "click", "Refresh"], [900, "shot"]], { analytics_clear: answer(null, 500) }), times,
    "0 analytics_summary, 100 confirm, 100 analytics_clear, 200 analytics_summary, 600 analytics_summary",
    "0 analytics_summary, 100 confirm, 100 analytics_clear, 600 analytics_summary"],
  ["a first load that fails says so", glance("stats", { system_stats: failure() }), body, "", "Nothing to show: it broke | Refresh"],
  ["a first load that fails says so", glance("analytics", { analytics_summary: failure() }), body, "", "Nothing to show: it broke | Refresh"],
  ["seconds carry into minutes", summary({ avg_dwell_ms: 119_600 }), near("avg dwell"), "avg dwell | 1m 60s", "avg dwell | 2m"],
  ["seconds carry into minutes", summary({ avg_dwell_ms: 59_960 }), near("avg dwell"), "avg dwell | 60.0 s", "avg dwell | 1m"],
  ["bytes carry into the next unit", stats({ mem_used: 2 ** 20 - 1 }), near("Memory"), "Memory | 1024 KB", "Memory | 1.0 MB"],
  ["bytes carry into the next unit", stats({ mem_used: 2 ** 30 - 1 }), near("Memory"), "Memory | 1024.0 MB", "Memory | 1.00 GB"],
  ["bytes carry into the next unit", stats({ mem_used: 2 ** 40 - 1, mem_total: 2 ** 41 }), near("Memory"), "Memory | 1024.00 GB", "Memory | 1.00 TB"],
  ["one core", stats({ cpu_count: 1 }), near("Apple M4"), "Apple M4 |  · 1 cores", "Apple M4 |  · 1 core"],
  ["an unknown core count", stats({ cpu_count: 0 }), near("CPU", 2), "CPU | Apple M4 |  · 0 cores", "CPU | Apple M4 | Uptime"],
  ["an unknown core count", stats({ cpu_count: 0 }), near(" · 2.00 · 3.00"), " · 2.00 · 3.00 | 100% of 0 cores", " · 2.00 · 3.00 | Thermal"],
  ["an unknown size", stats({ mem_total: 0, mem_used: 0 }), near("Memory", 3), "Memory | 0 B |  used of 0 B | 0% · Normal", "Memory | — | Normal | Disk (/)"],
  ["an unknown name", stats({ host_name: "", os_version: "" }), near("Copy", 4), "Copy | Host | OS | Model | Mac16,8", "Copy | Host | — | OS | —"],
  ["copied text with nothing known",
    run([[0, "open", "stats"], [100, "click", "Copy"], [150, "shot"]], {
      system_stats: answer({ ...STATS, host_name: "", os_version: "", model: "", cpu_brand: "", cpu_count: 0, mem_total: 0, mem_used: 0, disk_total: 0, disk_used: 0 }),
    }), ({ calls }) => calls.at(-1)[2],
    " — \n ·  · 0 cores\nUptime: 1m\n\nCPU load: 1.00 / 2.00 / 3.00 (1m / 5m / 15m)\nMemory:   0 B / 0 B (0%) — Normal\nDisk /: 0 B / 0 B (0%)\nThermal: Nominal",
    "— — —\n— · —\nUptime: 1m\n\nCPU load: 1.00 / 2.00 / 3.00 (1m / 5m / 15m)\nMemory:   — — Normal\nDisk /: —\nThermal: Nominal"],
  ["one day", summary({ daily_opens: [{ day: "2026-03-01", count: 3 }] }), starting("Opens"), "Opens — last 1 days", "Opens — last 1 day"],
  ["days without opens are missing from the summary",
    summary({ daily_opens: [{ day: "2026-01-01", count: 2 }, { day: "2026-03-01", count: 3 }] }), starting("Opens"),
    "Opens — last 2 days", "Opens — last 2 days with opens"],
  ["a time stamp no calendar holds", summary({ last_event_ts: 2 ** 53 }), near("last event"), "last event | Invalid Date", "last event | —"],
];
