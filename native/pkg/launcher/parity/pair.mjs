import { ageless, Difference, same, sameRow } from "./compare.mjs";
import { HIDES, Old, sorting } from "./old.mjs";

const SEARCH = { query: "", extensions: [], category: "", roots: [], sort_by_mtime: false, limit: 100, folders: false };
const LISTS = ["LoadClipboard", "SearchFiles", "LoadScreenshots", "LoadSkills", "LoadPullRequests", "SearchIssues", "LoadAssignedIssues"];
// Decided: these lists are loaded when their command is opened. The old list_palette leaves them empty.
export const PROCESSES = { LoadAgents: "agents", LoadServers: "servers", LoadContainers: "containers" };
const UNAWAITED = ["OpenPane", "System", "Confirm", "CheckUpdates"];
const EMPTY = { clipboard: ["Clipboard is empty", "Copy something — it'll show up here."] };

/// The original app and ours, given the same inputs at the same times.
export class Pair {
  constructor(ours, world, now) {
    Object.assign(this, { ours, world, now, visible: false, initial: null, pending: [], calls: [], events: [], recorded: [], quicklinks: [], counts: {}, forgot: [], sessions: 0 });
    this.bodies = new Set();
    this.names = new Set();
  }

  async start(recents) {
    this.old = new Old({ now: this.now, recents: Object.fromEntries(recents.map((r) => [r.key, r.at_ms])), record: (call) => this.record(call) });
    await this.old.mount();
    this.state = await this.ours.ask({ op: "new", session: "session-0", recents, now: this.now });
    this.reconcile();
    await this.deliver(this.pending[0], true);
  }

  async stop() {
    await this.old.unmount();
  }

  count(what) {
    this.counts[what] = (this.counts[what] ?? 0) + 1;
  }

  record(call) {
    const { command, args, resolve, direct } = call;
    if (command === "analytics_record") {
      const data = JSON.parse(JSON.stringify(args.data));
      if (data.name) data.name = data.name.toWellFormed();
      if (!args.kind.startsWith("perf_")) this.events.push({ session: args.sessionId, kind: args.kind, data });
      return resolve();
    }
    if (command === "recommend_score") return resolve(this.scores().map((s) => ({ ...s, has_history: true })));
    if (command === "list_palette" && this.refreshing) return resolve(this.refreshing);
    if (command === "get_settings" && this.refreshing) return resolve({ ...this.shown.config });
    if (command === "read_skill" && !direct) return resolve("");
    if (command === "write_text" && this.bodies.has(args.value)) return resolve();
    if (["hide_palette", "hide_and_paste"].includes(command)) resolve();
    this.calls.push(call);
  }

  // About half of all names ever seen have a score, and never the same one twice.
  scores() {
    for (const { kind, name } of this.world.palette()) this.names.add(`${kind}:${name.length > 80 ? name.slice(0, 77) + "…" : name}`);
    const some = [...this.names].filter((key) => key.length % 2);
    return some.map((key) => ({ key, score: Math.fround([...key].reduce((n, c) => (n * 31 + c.codePointAt(0)) % 1_000_003, 7) / 1_000_003) }));
  }

  /// What the app should do for one call of the original, in our words.
  translate(call) {
    const { command, args: a, direct } = call;
    const named = (name, more = {}) => [{ is: name, ...more, call }];
    const quicklink = () => {
      const { url, open_in } = this.world.quicklinks.find((q) => q.id === a.id);
      return named("OpenQuicklink", { open_in, template: url, answers: a.args });
    };
    const text = (list) => list.find((x) => x.id === a.id).text;
    const table = {
      list_palette: () => named("LoadLists"),
      list_clipboard: () => named("LoadClipboard"),
      search_files: () => named("SearchFiles", { search: { ...SEARCH, ...a.opts } }),
      // The original also asks from an effect: again on entering and for every letter, always for the same list.
      search_screenshots: () => (direct ? named("LoadScreenshots", { limit: a.limit }) : []),
      list_skills: () => named("LoadSkills"),
      github_list_prs: () => named("LoadPullRequests"),
      github_list_issues: () => (direct || this.typed ? named("SearchIssues", { query: a.query ?? "" }) : []),
      github_list_assigned: () => named("LoadAssignedIssues"),
      hide_palette: () => named("Hide"),
      hide_and_paste: () => [...named("Hide"), ...named("Paste")],
      execute_app: () => named("RunApp", { path: a.path }),
      execute_agent: () => named("ActivateAgent", { terminal: a.terminalApp, tty: a.tty }),
      execute_vite: () => named("OpenUrl", { url: a.url }),
      execute_docker_shell: () => named("OpenShell", { container: a.id }),
      execute_docker_logs: () => named("OpenLogs", { container: a.id }),
      execute_snippet: () => named("CopyText", { text: text(this.world.snippets), private: true }),
      execute_clipboard: () => named("CopyText", { text: text(this.world.clipboard), private: true }),
      execute_quicklink: quicklink,
      open_url: () => named(a.url.startsWith("x-apple.") ? "OpenPane" : "OpenUrl", { url: a.url }),
      open_file: () => named("OpenFile", { path: a.path }),
      reveal_file: () => named("RevealFile", { path: a.path }),
      copy_file_path: () => named("CopyText", { text: a.path, private: false }),
      copy_file_image: () => named("CopyImage", { path: a.path }),
      write_text: () => named("CopyText", { text: a.value, private: false }),
      read_skill: () => named("CopySkill", { path: a.path }),
      "plugin:dialog|message": () => named("Confirm", { title: a.title, message: a.message }),
      delete_snippet: () => named("DeleteSnippet", { id: a.id }),
      delete_quicklink: () => named("DeleteQuicklink", { id: a.id }),
      delete_clipboard: () => named("DeleteClipboard", { id: a.id }),
      "plugin:updater|check": () => (this.checked ? named("CheckUpdates") : []),
    };
    const system = /^system_(?!stats)(\w+)/.exec(command);
    const wanted = system ? named("System", { action: system[1] }) : (table[command]?.() ?? []);
    if (command === "plugin:updater|check") this.checked = true;
    return HIDES.has(command) && command !== "hide_palette" && command !== "hide_and_paste" ? [{ is: "Hide" }, ...wanted] : wanted;
  }

  /// Checks the calls made since the last time and pairs each with our request, so both get the same answer.
  reconcile() {
    const want = this.calls.flatMap((call) => this.translate(call));
    const settings = this.calls.filter((c) => c.command === "get_settings");
    this.calls = [];
    const requests = this.state.requests.filter((r) => !["Record", "SaveRecents", "LoadUsage"].includes(r.is) && !(r.is in PROCESSES));
    const events = this.state.requests.filter((r) => r.is === "Record").map(({ session, kind, data, ts }) => {
      same("time of an event", this.now, ts);
      return { session, kind, data };
    });
    const plain = (list) => list.map(({ call, number, template, answers, ...rest }) => rest).map((r) => (r.is === "OpenQuicklink" ? { is: r.is, open_in: r.open_in } : r));
    same("requests", plain(want), plain(requests));
    this.recorded.push(...events);
    const fresh = [];
    want.forEach((w, i) => {
      if (!w.call || w.is === "Hide" || w.is === "Paste") return;
      const entry = { ...w, number: requests[i].number, live: true, mode: this.state.mode };
      if (w.is === "LoadLists") {
        entry.settings = settings.shift();
        this.refreshes = entry.number;
      }
      if (w.is === "OpenQuicklink") this.quicklinks.push({ url: w.template, answers: w.answers, got: requests[i].url });
      fresh.push(entry);
      this.count(w.is);
    });
    for (const r of this.state.requests) if (r.is in PROCESSES) fresh.push({ is: r.is, number: r.number, live: true });
    this.pending.push(...fresh);
    this.hides = want.some((w) => w.is === "Hide");
    this.usage = this.state.requests.find((r) => r.is === "LoadUsage");
    // The original logs these at once as a success and ours when they have worked, so both get the answer in the same step.
    this.unawaited = fresh.filter((p) => UNAWAITED.includes(p.is) && !(p.is === "System" && this.confirmed));
    if (this.unawaited.length) return;
    same("events", this.events, this.recorded);
    this.events = [];
    this.recorded = [];
  }

  /// Both take one input; `kind` says what may change besides the rows.
  async step(kind, act, input) {
    const before = this.state;
    const seen = this.seen;
    sorting.ambiguous = false;
    await act?.();
    this.state = await this.ours.ask({ op: "step", input, now: this.now });
    if (this.state.mode !== before.mode) this.count(this.state.mode);
    if (this.state.query !== before.query) this.typed = true;
    if (this.state.mode !== before.mode || kind === "open") this.typed = false;
    this.expire(before, kind);
    this.reconcile();
    const { hides, unawaited } = this;
    const left = this.extras && this.state.mode !== this.extras;
    const mounted = this.state.view[0] === "palette" && before.view[0] !== "palette" && before.view[0] !== "placeholder";
    if (mounted) this.forgot = ["Mode.Clipboard", "Mode.Skills"];
    // Coming from another view the original has forgotten these lists, and ours shows what it had until the answer comes.
    if (this.forgot.includes(this.state.mode) && this.state.mode !== before.mode) unawaited.push(this.pending.at(-1));
    if (left) await this.refreshOld();
    // The original asks for scores after it has sorted, and only sorts by them when something else changes.
    if (this.shown?.settings.recommend && (mounted || kind === "open" || this.state.mode !== before.mode)) {
      await this.refreshOld(this.extra);
      await this.refreshOld(this.extra);
    }
    if (this.usage) {
      this.state = { ...(await this.ours.ask({ op: "step", input: { is: "Usage", number: this.usage.number, scores: this.scores() }, now: this.now })), requests: [] };
      this.usage = null;
      await this.refreshOld(this.extra);
    }
    if (kind !== "arrival" && (this.state.selected !== before.selected || kind === "point")) this.moved = true;
    if (kind === "open" || this.state.query !== before.query || this.state.mode !== before.mode) this.moved = false;
    if (this.visible && !unawaited.length) await this.compare(kind, seen);
    for (const p of unawaited) await this.deliver(p, true);
    if (hides && this.visible) await this.hidden();
  }

  // Which answers the original should still take, by what has been asked and answered since.
  expire(before, kind) {
    const moved = this.state.mode !== before.mode || kind === "open" || kind === "hidden" || kind === "view";
    const typed = this.state.query !== before.query;
    for (const p of this.pending) {
      if (moved && (LISTS.includes(p.is) || p.is in PROCESSES) && p.limit !== 1) p.live = false;
      if (typed && (p.is === "SearchFiles" || (p.is === "SearchIssues" && !p.call.direct))) p.live = false;
    }
  }

  async refreshOld(extra) {
    this.extras = extra ? this.state.mode : null;
    this.extra = extra;
    this.refreshing = [...this.palette(extra)];
    await this.old.act(() => void this.old.refresh());
    this.refreshing = null;
  }

  palette(extra) {
    return this.world.palette.call({ ...this.shown.lists, commands: this.world.commands }, extra);
  }

  async compare(kind, seen) {
    const { state } = this;
    if (sorting.ambiguous) {
      this.count("order left to the engine");
      const letter = this.world.word().slice(0, 1);
      return this.type(letter === state.query ? `${letter}e` : letter);
    }
    const old = this.old.see();
    this.seen = old;
    this.compareError(old.error);
    const [view, ...of] = state.view;
    const saved = kind === "form" || this.pending.some((p) => p.back);
    same("view", saved ? view : old.view, saved ? old.view[0] : view === "edit" ? [view, ...of.slice(1)] : [view, ...of]);
    if (view !== "palette") return;
    this.count("lists compared");
    same("field", old.query, state.query);
    same("mode", [old.label, old.placeholder], [state.label, state.placeholder]);
    same("rows", old.rows.map((r) => r.title.toWellFormed().replace("\ufffd…", "…")), state.rows.map((r) => r[0]));
    old.rows.forEach((row, i) => sameRow(row, state.rows[i], false));
    const pane = await this.compareSelection(kind, seen, old);
    same("message", old.message, state.message);
    same("question", old.question, state.question);
    same("menu", old.menu, state.menu);
    const lie = JSON.stringify(old.empty) === JSON.stringify(EMPTY.clipboard) && this.clips > 0;
    if (old.rows.length === 0) same("empty text", lie ? ["No matches", "Try a different search or ⌘N to create a new item."] : old.empty, state.empty);
    same("footer", old.footer, state.footer.map((side) => side.map(([keys, label]) => keys + label)));
    const preview = typeof state.preview === "string" ? [state.preview] : state.preview && state.preview.slice(0, -1).filter((t) => t);
    // The app loads the skill's text.
    same("preview", pane && pane.filter((t) => t !== "(empty body)").map(ageless), preview && preview.map(ageless));
    same("recents", this.old.recents().filter(([k]) => !/^(calc|file):/.test(k)), state.recents);
  }

  // Once someone has moved, ours follows the row when the list changes and the original keeps the number.
  async compareSelection(kind, seen, old) {
    if (!old.rows.length) return old.preview;
    const { selected } = this.state;
    const chosen = kind === "arrival" && this.moved && seen?.keys ? old.keys.indexOf(seen.keys[seen.selected]) : -1;
    same("selected row", chosen >= 0 ? chosen : old.selected, selected);
    if (old.selected === selected) return old.preview;
    this.count("selection followed its row");
    await this.old.point(selected);
    this.seen = this.old.see();
    return this.seen.preview;
  }

  // Ours keeps an error that came while the panel was hidden until it can be read.
  compareError(error) {
    if (error) this.carried = null;
    if (this.carried && this.carried.until <= this.now) this.carried = null;
    same("error", error || this.carried?.why || "", this.state.error);
  }

  async wait(ms) {
    const end = this.now + ms;
    while (this.now < end) {
      const next = this.state.tick !== null && this.state.tick <= end ? this.state.tick : end;
      const by = next - this.now;
      this.now = next;
      await this.step("time", () => this.old.wait(by), { is: "Tick" });
      if (next === end) break;
    }
  }

  async hidden() {
    this.visible = false;
    await this.step("hidden", () => this.old.act(() => window.dispatchEvent(new window.Event("blur"))), { is: "Hidden" });
  }

  async open(clipboard) {
    await this.tidy();
    const back = this.pending.find((p) => p.back);
    if (back) await this.deliver(back, true);
    if (this.old.view()[0] === "palette" && this.initial === "clipboard") clipboard = false;
    // The original sorts again only when something else changes, so it would still show the order from before the last use.
    if (this.old.field) {
      await this.old.type("x");
      await this.old.type("");
    }
    this.initial = clipboard ? "clipboard" : null;
    this.visible = true;
    this.carried = this.unseen && { why: this.unseen, until: this.now + 6000 };
    this.unseen = null;
    await this.step("open", () => this.old.act(() => this.old.emit(clipboard ? "clipboard:show" : "palette:show")), { is: "Opened", session: `session-${++this.sessions}`, clipboard });
  }

  async openPreferences() {
    await this.tidy();
    this.initial = null;
    this.visible = true;
    this.carried = this.unseen && { why: this.unseen, until: this.now + 6000 };
    this.unseen = null;
    await this.step("open", () => this.old.act(() => this.old.emit("preferences:show")), { is: "PreferencesOpened" });
  }

  // What the original wrongly keeps while hidden is let go first; the special cases show it.
  async tidy() {
    if (this.pasting > this.now) await this.wait(this.pasting - this.now);
    if (document.querySelector(".confirm-banner")) await this.wait(4000);
    if (document.querySelector(".ctx-menu")) await this.old.mouse("mousedown", document.body);
  }

  type(text) {
    return this.step("type", async () => {
      if (this.state.menu) await this.old.key("a");
      await this.old.type(text);
    }, { is: "Query", text });
  }

  key(key, mods = {}) {
    return this.step("key", () => this.old.key(key, mods), { is: "Key", key, ...mods });
  }

  click(row) {
    return this.step("click", () => this.old.click(this.old.rowAt(row)), { is: "Clicked", row });
  }

  point(row) {
    return this.step("point", () => this.old.point(row), { is: "Pointed", row });
  }

  rightClick(row) {
    return this.step("menu", async () => {
      await this.old.mouse("mousedown", this.old.rowAt(row));
      await this.old.mouse("contextmenu", this.old.rowAt(row));
    }, { is: "RightClicked", row });
  }

  copyPath() {
    return this.step("menu", () => this.old.mouse("click", document.querySelector(".ctx-menu button")), { is: "MenuCopyPath" });
  }

  closeMenu() {
    return this.step("menu", () => this.old.mouse("mousedown", document.body), { is: "MenuClosed" });
  }

  closeChip() {
    return this.step("chip", () => this.old.click(document.querySelector(".filter-chip")), { is: "ChipClosed" });
  }

  closeError() {
    this.carried = null;
    return this.step("error", () => document.querySelector(".error-banner button") && this.old.click(document.querySelector(".error-banner button")), { is: "ErrorClosed" });
  }

  back() {
    this.initial = null;
    return this.step("view", () => this.old.key("Escape", {}, document.querySelector(".palette")), { is: "Back" });
  }

  /// Runs a quicklink whose placeholders get these answers; the original asks for all of them inside one key press.
  async runQuicklink(row, answers) {
    const names = [...new Set([...this.world.quicklinks.find((q) => `quicklink:${q.id}` === this.seen.keys[row]).url.matchAll(/\{([^}]+)\}/g)].map((m) => m[1]))];
    this.old.answers = [...answers];
    this.old.asked = [];
    const asked = [];
    const { ours } = this;
    const requests = [];
    const send = async (input) => {
      this.state = await ours.ask({ op: "step", input, now: this.now });
      requests.push(...this.state.requests);
    };
    await this.old.click(this.old.rowAt(row));
    await send({ is: "Clicked", row });
    for (let i = 0; this.state.view[0] === "placeholder"; i++) {
      asked.push(`${this.state.view[1]}?`);
      if (answers[i] === null || i >= answers.length) await send({ is: "Key", key: "Escape" });
      else await send({ is: "Answered", text: answers[i] });
    }
    same("questions", this.old.asked, asked);
    same("number of questions", true, asked.length <= names.length);
    this.state.requests = requests;
    this.reconcile();
    if (this.hides) await this.hidden();
    else await this.compare("key", this.seen);
  }

  async deliver(p, ok, why = "") {
    if (this.state.message && (/^Copy/.test(p.is) || p.limit === 1)) await this.wait(1100);
    if (!this.pending.includes(p)) return;
    this.pending = this.pending.filter((q) => q !== p);
    const input = { number: p.number };
    const { world } = this;
    if (!ok) Object.assign(input, { is: "Failed", why });
    let answer = null;
    let listens = true;
    if (p.is === "LoadLists") {
      listens = ok ? !(this.answered > p.number) : p.number === this.refreshes;
      if (ok && listens) {
        this.answered = p.number;
        this.shown = { lists: { snippets: world.snippets, quicklinks: world.quicklinks, apps: world.apps }, config: world.config(), settings: world.settings };
        answer = this.palette(this.extra);
        Object.assign(input, { is: "Lists", lists: this.shown.lists, ...world.settings });
      } else if (ok) Object.assign(input, { is: "Lists", lists: { snippets: [], quicklinks: [], apps: [] } });
    } else if (LISTS.includes(p.is)) {
      const make = { LoadClipboard: ["Clipboard", "clipboard"], SearchFiles: ["Files", "files"], LoadScreenshots: ["Files", "files"], LoadSkills: ["Skills", "skills"], LoadPullRequests: ["PullRequests", "pull_requests"], SearchIssues: ["Issues", "issues"], LoadAssignedIssues: ["Issues", "issues"] }[p.is];
      if (ok) {
        answer = p.answer ?? this.answerFor(p);
        Object.assign(input, { is: make[0], lists: { [make[1]]: answer } });
        if (p.is === "LoadClipboard" && p.live) this.clips = answer.length;
        if (p.live) this.forgot = this.forgot.filter((mode) => mode !== this.state.mode);
        if (p.is === "SearchFiles" && p.live) this.filesFit = this.state.query;
        if (p.is === "LoadScreenshots" && p.live && p.limit === 50) this.filesFit = "screenshots";
      }
      // These are the answers the original takes or complains about although something newer was asked for.
      const careless = !ok || ["LoadPullRequests", "LoadAssignedIssues", "LoadScreenshots"].includes(p.is) || (p.is === "SearchIssues" && p.call.direct);
      listens = p.live || !careless || p.limit === 1;
      if (p.is === "SearchIssues" && p.live && ok) for (const q of this.pending) if (q.is === "SearchIssues" && q.number < p.number) q.live = false;
    } else if (p.is in PROCESSES) {
      const extra = { [PROCESSES[p.is]]: p.answer ?? world.r.times(world.r.int(5), () => world[PROCESSES[p.is].slice(0, -1)]()) };
      Object.assign(input, { is: PROCESSES[p.is][0].toUpperCase() + PROCESSES[p.is].slice(1), lists: extra });
      return this.step("arrival", () => p.live && this.refreshOld(extra), input);
    } else if (ok) Object.assign(input, { is: "Done" });
    if (!listens) this.count("late answer ours must ignore");
    this.confirmed = p.is === "Confirm";
    if (p.is === "Confirm") {
      answer = ok ? "Yes" : "No";
      input.is = ok ? "Done" : "Declined";
      ok = true;
    }
    if (p.is === "CheckUpdates" && ok) answer = { rid: 1, currentVersion: "9.9.9", version: "10.0.0" };
    if (p.is === "CopySkill" && ok) this.bodies.add((answer = `body of ${p.path}`));
    if (p.is === "CopyText" && p.private && p.call.command === "execute_snippet" && ok) this.pasting = this.now + 1100;
    if (p.is === "DeleteSnippet" && ok) world.snippets = world.snippets.filter((x) => x.id !== p.id);
    if (p.is === "DeleteQuicklink" && ok) world.quicklinks = world.quicklinks.filter((x) => x.id !== p.id);
    if (p.is === "DeleteClipboard" && ok) world.clipboard = world.clipboard.filter((x) => x.id !== p.id);
    if (!ok && listens && !this.visible) this.unseen = (p.is === "CheckUpdates" ? "Update check failed: " : "") + why;
    if (p.back) this.initial = null;
    const act = () => this.old.act(() => {
      if (p.is === "LoadLists" && ok) p.settings.resolve(this.shown.config);
      return ok ? p.call.resolve(answer) : p.call.reject(why);
    });
    // The Rust command pastes by itself; ours asks for it once the text is copied.
    if (p.call.command === "execute_clipboard" && ok) this.calls.push({ command: "hide_and_paste" });
    const kind = p.is === "LoadLists" || LISTS.includes(p.is) ? "arrival" : "done";
    return this.step(kind, () => listens && act(), input);
  }

  answerFor(p) {
    const { world } = this;
    const { r } = world;
    if (p.is === "LoadClipboard") return world.clipboard;
    if (p.is === "SearchFiles") return r.times(r.pick([0, 1, 5, 25, 90]), () => world.file());
    if (p.is === "LoadScreenshots") return r.times(p.limit === 1 ? r.int(2) : r.int(10), () => world.screenshot());
    if (p.is === "LoadSkills") return (world.skills = [...(world.skills ?? []), ...r.times(r.int(6), () => world.skill())]);
    return r.times(r.int(8), () => world.pullRequest());
  }
}

export { Difference };
