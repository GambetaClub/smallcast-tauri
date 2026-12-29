import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if sys.version_info < (3, 10):
    sys.exit(f"parity.py needs Python 3.10 or newer, not {sys.version.split()[0]}")

SEEDS = int(sys.argv[4]) if len(sys.argv) > 4 else 2400
WORK = Path(tempfile.mkdtemp(prefix="parity-")).resolve()
BLOOD, RUST, STANDIN = (shutil.copy(program, WORK / name) for program, name in zip(sys.argv[1:4], ["blood", "rust", "standin"]))
HERE = Path(__file__).resolve().parent
PROGRAMS = ["ps", "lsof", "docker", "git", "gh", "sysctl", "vm_stat", "df", "pmset", "sw_vers", "hostname", "defaults", "open", "osascript"]
# Programs are also looked for here, so nothing real in them may be found.
OUTSIDE = [Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
GRACE = 1.5


class Mismatch(Exception):
    pass


def check(ok, what):
    if not ok:
        raise Mismatch(what)


def only_standins_can_run():
    rust = HERE.parents[3] / "desktop/src-tauri/src"
    for name in ["actions", "agents", "docker_ps", "files", "git", "github", "stats", "system", "vite_ports"]:
        source = (rust / f"{name}.rs").read_text().split("#[cfg(test)]")[0]
        for started in re.findall(r"Command::new\((.*)", source):
            known = [f'"{p}")' for p in PROGRAMS + ["pbcopy"]] + ['dirs::home_dir()?.join(".local/bin/fsearch"))', "cmd);"]
            check(any(started.startswith(k) for k in known), f"{name}.rs starts {started}")
    sources = "".join(p.read_text() for p in HERE.parent.glob("[a-z]*.blood"))
    check(sources.count("std.sys.command(") == 1 and sources.count("std.sys.spawn_io(") == 1, "more than one place starts programs")
    check(not re.search(r"\b(ask|output_of|lines_of|output|said)\(\"[^\"]*/", sources), "a program is started by its path")
    check(not re.search(r"program: \"[^\"]*/", sources), "an action names its program by its path")


def jail(argv):
    # A second lock on macOS: the kernel refuses to start anything outside the work folder.
    if sys.platform != "darwin":
        real = [str(folder / p) for folder in OUTSIDE for p in PROGRAMS if (folder / p).exists()]
        check(not real, f"nothing here keeps the tests from starting {real}")
        return argv
    hidden = "".join(f'(deny file-read* (subpath "{folder}"))' for folder in OUTSIDE)
    profile = f'(version 1)(allow default)(deny process-exec*)(allow process-exec* (subpath "{WORK}")){hidden}'
    return ["/usr/bin/sandbox-exec", "-p", profile, *argv]


class Scene:
    def __init__(self, name):
        self.root = WORK / name
        self.home = self.root / "home"
        self.bin = self.root / "bin"
        self.home.mkdir(parents=True)
        self.bin.mkdir()
        for p in PROGRAMS:
            (self.bin / p).symlink_to(STANDIN)
        self.fsearch = self.home / ".local/bin/fsearch"
        self.fsearch.parent.mkdir(parents=True)
        self.fsearch.symlink_to(STANDIN)
        self.replies = {}
        self.iterm = False

    def body(self, data):
        path = self.root / f"body-{len(list(self.root.iterdir()))}"
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return str(path)

    def reply(self, call, out=None, ours=None, err=None, **how):
        key = "\x1f".join(call)
        body = how | ({} if out is None else {"out": self.body(out)}) | ({} if err is None else {"err": self.body(err)})
        self.replies[key] = body
        if ours is not None:
            self.replies[f"{key}\x1futf8"] = body | {"out": self.body(ours)}

    def drop(self, program):
        (self.fsearch if program == "fsearch" else self.bin / program).unlink()

    def run(self, program, op, limit=40, **path):
        (self.root / "replies.json").write_text(json.dumps(self.replies))
        log = self.root / "log"
        log.unlink(missing_ok=True)
        env = {"PATH": path.get("path", str(self.bin)), "HOME": str(self.home), "STANDIN_SCENE": str(self.root)}
        env = {name: value for name, value in env.items() if value is not None}
        if self.iterm:
            env["STANDIN_ITERM"] = "/"
        started = time.monotonic()
        child = subprocess.Popen(
            jail([program, json.dumps(op)]), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            out, err = child.communicate(timeout=limit)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.communicate()
            out = None
        self.took = time.monotonic() - started
        lines = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        self.calls = [line for line in lines if "call" in line]
        self.pids = [line.get("pid") or line["child"] for line in lines]
        check(all(c["stdin_is_null"] for c in self.calls), f"{op}: a program could read our input")
        if out is None:
            return "hung"
        check(child.returncode == 0, f"{Path(program).name} {op} exited {child.returncode}: {err.decode()}")
        return json.loads(out)

    def alive(self):
        return [p for p in self.pids if running(p)]

    def both(self, op):
        want = self.run(RUST, op)
        want_calls = self.calls
        got = self.run(BLOOD, op)
        return want, want_calls, got, self.calls

    def same(self, op):
        want, want_calls, got, got_calls = self.both(op)
        compare(op, want, want_calls, got, got_calls)
        return want


def running(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


def compare(op, want, want_calls, got, got_calls):
    if op["op"] == "stats":
        check(abs(want.pop("uptime_secs") - got.pop("uptime_secs")) <= 3, f"{op}: uptime")
    if isinstance(want, dict) and "error" in want and not re.search(r"^gh .*: (?!parse)", want["error"]):
        want = {"error": bool(want["error"])}
        got = got | {"error": bool(got["error"])} if isinstance(got, dict) and "error" in got else got
    check(want == got, f"{op}\n  want {json.dumps(want, ensure_ascii=False)}\n  got  {json.dumps(got, ensure_ascii=False)}")
    a, b = ([json.dumps(c) for c in calls] for calls in ([c["call"] for c in want_calls], harmless(op, got_calls)))
    if op["op"] in ("prs", "issues", "files", "screenshots", "stats", "agents", "vite"):
        a, b = sorted(a), sorted(b)
    check(a == b, f"{op}\n  Rust ran {a}\n  ours ran {b}")
    check(all(c["prompt"] == "0" for c in got_calls if c["call"][0] == "gh"), f"{op}: gh may ask for a password")


def harmless(op, calls):
    # Ours first asks git for its filters, then turns off all that a repository's config could start.
    out = []
    asked = [c["call"][2] for c in calls if c["call"][0] == "git" and c["call"][3] == "config"]
    for c in calls:
        call = c["call"]
        if call[0] == "git":
            check((c["prompt"], c["locks"], c["protocols"]) == ("0", "0", ""), f"{op}: git may write, fetch or ask: {c}")
            if call[3] == "config":
                continue
            check(call[2] in asked and call[-1] == "--ignore-submodules=dirty" and "core.fsmonitor=false" in call, f"{op}: {call}")
            at = call.index("core.fsmonitor=false")
            call = call[: at - 1] + [a for a in call[at + 1 : -1] if a != "-c" and not re.fullmatch(r"filter\..*=", a)]
        out.append(call)
    return out


ODD = ["alpha", "Beta", "déjà", "日本", "😀", "e\u0301", '"', "'", "\\", " ", "  ", "$x", "`id`", ";", "&&", "%s", "{tty}", "{cmd}", "\u00a0", "-n", "#", "é"]


def odd(r, most=4):
    return "".join(r.choice(ODD) for _ in range(r.randint(1, most)))


def folder(r):
    return "/" + "/".join(["Users", "someone"] + [odd(r).replace("/", "") for _ in range(r.randint(0, 3))])


def some(r, chance, yes, no=""):
    return yes if r.random() < chance else no


def etime(r):
    m, s = f"{r.randint(0, 59):02}", f"{r.randint(0, 59):02}"
    h = f"{r.randint(0, 23):02}"
    good = [f"{m}:{s}", f"{m}:{s}", f"{h}:{m}:{s}", f"{r.randint(1, 40)}-{h}:{m}:{s}"]
    return r.choice(good * 5 + ["7", "a:b", "1:2:3:4", "1-2-3:04:05", "-5:00", "+1:+2", "99999999999999999999-01:01", "::", "1-"])


SHELLS = [("-zsh", "-zsh"), ("/bin/bash", "/bin/bash -l"), ("login", "login -pf someone"), ("tmux: server", "tmux new"), ("launchd", "/sbin/launchd")]
TERMINALS = [
    "/Applications/iTerm.app/Contents/MacOS/iTerm2", "/System/Applications/Utilities/Terminal.app/Contents/MacOS/Terminal",
    "/Applications/Ghostty.app/Contents/MacOS/ghostty", "/Applications/WezTerm.app/Contents/MacOS/wezterm-gui",
    "/Applications/kitty.app/Contents/MacOS/kitty", "/Applications/Alacritty.app/Contents/MacOS/alacritty",
    "/Applications/Hyper.app/Contents/MacOS/Hyper", "/Applications/Tools/WarpTerminal", "/Applications/Other.app/Contents/MacOS/Other",
]
CLAUDES = [
    ("claude", "claude --resume é"), ("claude", "claude "), ("node", "node /opt/claude/cli.js -p 'x y'"), ("sh", "sh /opt/bin/claude"),
    ("/Users/someone/.local/bin/claude", "/Users/someone/.local/bin/claude --help"), ("node", "node /x/claude-code/start.js"),
]
VITES = [
    ("vite", "vite"), ("node", "node /p/node_modules/.bin/vite --host"), ("bun", "bun /p/node_modules/vite/bin/vite.js"),
    ("node", "/usr/local/bin/node /p q/node_modules/.pnpm/vite@5.0.0/x.js"), ("node", "node /p/vite/dist/node/cli.js"),
]
OTHERS = [("node", "node server.js"), ("Google Chrome He", "/Applications/Google Chrome.app/x --type=gpu"), ("vim", "vim vite.config.ts"), ("(claude)", "(claude)")]


def noise_line(r):
    return r.choice(["", "   ", "garbage", "12", "1 2 3", "x 1 00:01 ttys001 claude claude", "99999999999 1 00:01 ?? claude claude",
                     "\u3000 5 1 00:01 ttys001 claude", "+77 1 00:09 ttys009 claude claude", "-3 1 00:01 ?? vite vite x"]).encode()


def shuffled_lines(r, lines):
    lines += [noise_line(r) for _ in range(r.randint(0, 3))]
    lines += some(r, 0.2, [b"  61 1 00:03 ttys003 claude claude \xff\xfe\xc3"], [])
    r.shuffle(lines)
    end = some(r, 0.1, b"\r\n", b"\n")
    return end.join(lines) + some(r, 0.8, end, b"" if end == b"\n" else end)


def process_table(r, wanted, long_names):
    procs = []
    pids = r.sample(range(2, 99999), 12)
    for n, pid in enumerate(pids):
        if long_names and n % 3 == 0:
            comm = r.choice(TERMINALS)
            args = comm + some(r, 0.4, " -psn 1")
        else:
            comm, args = r.choice(wanted + wanted + SHELLS + OTHERS + some(r, 0.3, [("iTerm2", "iTerm2"), ("Terminal", "Terminal"), ("kitty", "kitty")], []))
            if long_names and " " in comm:
                comm = "tmux"
        procs.append((pid, r.choice([0, 1] + pids[:n + 1] * 3), etime(r), r.choice(["??", f"ttys{r.randint(0, 99):03}"]), comm, args))
    return procs


def ps_lines(procs, parent, cut):
    for pid, ppid, e, tty, comm, args in procs:
        name = f"{comm[:16] if cut else comm:<16}"
        yield (f"{pid:5} {ppid:5} {e:>11} {tty:<8} {name} {args}" if parent else f"{pid:5} {e:>11} {name} {args}").encode()


def git_reply(r):
    lines = ["# branch.oid 1234"] + some(r, 0.9, [f"# branch.head {r.choice(['main', '(detached)', 'feature/é x', ''])}"], [])
    lines += some(r, 0.4, [r.choice(["? new file.txt", "1 .M N... 100644 100644 100644 a a src/é", "", "u UU"])], [])
    return "\n".join(lines) + "\n"


def git_filters(r):
    names = ["filter.lfs.clean", "filter.lfs.required", "filter.a b.process", "filter.é\".smudge"]
    return some(r, 0.3, {"out": "\0".join(r.sample(names, r.randint(1, 4)) + [""])}, {"code": 1})


def mishap(r):
    return r.choice([{}] * 12 + [{"code": 1}, {"code": "signal"}, {"noise": 300_000}, {"noise": 300_000, "code": 3}])


def table_op(r, s, name, wanted):
    parent = name == "agents"
    call = ["ps", "-axo", "pid=,ppid=,etime=,tty=,comm=,args=" if parent else "pid=,etime=,comm=,args="]
    long_names = r.random() < 0.6
    if not long_names:
        wanted = [(c, a) for c, a in wanted if len(c) <= 16]
    procs = process_table(r, wanted, long_names)
    state = r.getstate()
    ours = shuffled_lines(r, list(ps_lines(procs, parent, True)))
    r.setstate(state)
    # Rust cannot tell a name that ps has cut, so it gets the whole one and ours has to work it out.
    theirs = shuffled_lines(r, list(ps_lines(procs, parent, False))) if long_names else ours
    s.reply(call, theirs, ours, **mishap(r))
    listeners = []
    for pid in [p[0] for p in procs] + [5, 61, 77]:
        cwd = some(r, 0.05, "/", folder(r)).encode() + some(r, 0.05, b"\xff\xc3(", b"")
        s.reply(["lsof", "-a", "-d", "cwd", "-p", str(pid), "-F", "n"], b"p%d\nfcwd\n" % pid + some(r, 0.9, b"n" + cwd + b"\n", b""), **mishap(r))
        s.reply(["git", cwd.decode(errors="replace")], git_reply(r), **mishap(r))
        s.reply(["git config", cwd.decode(errors="replace")], **git_filters(r))
        listeners.append(f"p{pid}")
        for fd in range(r.randint(0, 3)):
            address = r.choice(["*", "127.0.0.1", "[::1]", "[::]", "0.0.0.0", "::", "192.168.1.5", "[fe80::1]", "", "é"])
            listeners += [f"f{fd}", f"n{address}:{r.choice([5173, 5174, 3000, 65535, 65536, 0, 'http', '', '+80'])}"]
        listeners += r.choice([[]] * 6 + [["n"], ["nnocolon"], ["px"], ["n*:4000"], [""]])
    s.reply(["lsof", "-iTCP", "-sTCP:LISTEN", "-P", "-n", "-F", "pn"], "\n".join(listeners) + "\n", **mishap(r))
    s.same({"op": name})


def agents(r, s):
    table_op(r, s, "agents", CLAUDES)


def vite(r, s):
    table_op(r, s, "vite", VITES + [("/Users/someone/.bun/bin/vite", "/Users/someone/.bun/bin/vite --port 1")])


def docker(r, s):
    lines = []
    for _ in range(r.choice([0, 1, 3, 8, 400])):
        entry = {k: r.choice([odd(r), odd(r), f"{r.getrandbits(48):012x}", "0.0.0.0:80->80/tcp, [::]:80->80/tcp"]) for k in ["ID", "Names", "Image", "Status", "Ports", "Labels"]}
        for k in list(entry):
            entry |= some(r, 0.05, {k: r.choice([None, 5, ["x"]])}, {})
            if r.random() < 0.05:
                del entry[k]
        lines.append(json.dumps(entry, ensure_ascii=r.random() < 0.5))
    lines += r.sample(["", "  ", "{broken", '{"ID":"\\ud800"}', "5", "[]", "null", '{"ID":"a","ID":"b"}', "\u00a0{\"ID\":\"nbsp\"}", '{"ID":"tail"} x'], r.randint(0, 4))
    r.shuffle(lines)
    body = "\n".join(lines).encode() + some(r, 0.1, b'\n{"ID":"\xff"}\n', b"\n")
    s.reply(["docker"], body, err=some(r, 0.2, "WARNING: x\n"), **mishap(r))
    s.same({"op": "docker"})


def git(r, s):
    path = r.choice([folder(r), folder(r), "", "-x"])
    s.reply(["git"], git_reply(r), **mishap(r))
    s.reply(["git config"], **git_filters(r))
    s.same({"op": "git", "dir": path})


def user(r):
    return r.choice([{"login": "someone"}, {"login": odd(r)}, {}, {"login": "a", "id": 1, "is_bot": False}])


def gh_entry(r, kind):
    e = {"number": r.randint(0, 2**53 + 9), "title": odd(r), "author": user(r), "url": "https://example.com/1"}
    e |= some(r, 0.9, {"createdAt": f"20{r.randint(20, 26)}-0{r.randint(1, 3)}-01T00:00:00Z"}, {})
    e |= some(r, 0.8, {"labels": [{"name": odd(r), "color": "fff"} for _ in range(r.randint(0, 3))]}, {})
    if kind == "prs":
        e |= some(r, 0.8, {"isDraft": r.random() < 0.5}, {})
    else:
        e |= some(r, 0.8, {"assignees": [user(r) for _ in range(r.randint(0, 3))]}, {}) | some(r, 0.1, {"author": None}, {})
    if kind == "assigned":
        e |= r.choice([{"repository": {"nameWithOwner": "example/one", "name": "one"}}] * 5 + [{"repository": None}, {}])
    if r.random() < 0.02:
        key = r.choice(["number", "title", "author", "url", "createdAt", "labels", "isDraft", "assignees", "repository"])
        if r.random() < 0.3:
            e.pop(key, None)
        else:
            e[key] = r.choice([None, -1, 1.5, "x", [1], {}, True])
    return e


def gh_answer(r, kind):
    if r.random() < 0.06:
        return {"out": r.choice(["", "{", "{}", "null", "[]", "[5]", "[null]"])}
    if r.random() < 0.08:
        return {"out": "", "err": f"  could not resolve {odd(r)}\n", "code": 1}
    entries = [gh_entry(r, kind) for _ in range(r.choice([0, 1, 4, 50]))]
    return {"out": json.dumps(entries, ensure_ascii=r.random() < 0.5), "noise": some(r, 0.1, 200_000, 0)}


def gh(r, s):
    kind = r.choice(["prs", "issues", "assigned"])
    repos = r.sample(["example/one", "example/two", "example/three", "example/dot.dot", "--bad", "a b"], r.randint(0, 5))
    query = r.choice(["", "  ", odd(r), f" {odd(r)}\u00a0"])
    s.reply(["gh", "--version"], "gh version 2.0.0\n", **some(r, 0.05, {"code": 1}, {}))
    head = {"prs": ["gh", "pr", "list"], "issues": ["gh", "issue", "list"]}.get(kind)
    if kind == "assigned":
        s.reply(["gh"], **gh_answer(r, kind))
    for repo in repos if head else []:
        tail = ["--state", "open", "--limit", "50", "--json", "number,title,author,url,createdAt,labels," + ("isDraft" if kind == "prs" else "assignees")]
        search = ["--search", query.strip()] if kind == "issues" and query.strip() else []
        s.reply([*head, "--repo", repo, *tail, *search], **gh_answer(r, kind))
    s.same({"op": kind, "repos": repos, "query": query})


def stats(r, s):
    def put(call, *good, bad=("", "x", "\n", b"\xff\n")):
        s.reply(call, r.choice(list(good) * 6 + list(bad)), **mishap(r))

    load = [f"{r.random() * 9:.2f}" for _ in range(3)]
    put(["sysctl", "-n", "vm.loadavg"], f"{{ {' '.join(load)} }}\n", bad=("{ 1.0 2.0 }\n", "{ }", "{ a 1 .5 2. 7 }\n"))
    put(["sysctl", "-n", "hw.ncpu"], "10\n", bad=("-1\n", "+8\n", ""))
    put(["sysctl", "-n", "hw.memsize"], f"{r.choice([8, 16, 64]) << 30}\n")
    put(["sysctl", "-n", "machdep.cpu.brand_string"], "Apple M3 Pro\n", " é \u00a0\n")
    put(["sysctl", "-n", "hw.model"], "Mac15,6\n")
    put(["sysctl", "-n", "kern.memorystatus_level"], *[f"{n}\n" for n in [0, 49, 50, 79, 80, 100, 101]])
    boot = int(time.time()) - r.randint(0, 10**6)
    put(["sysctl", "-n", "kern.boottime"], f"{{ sec = {boot}, usec = 5 }} Mon Dec 28 10:00:00 2026\n", bad=("{ sec = x, }", "sec = 99999999999,", ""))
    pages = [f"{r.randint(0, 900_000)}" for _ in range(4)]
    header = f"Mach Virtual Memory Statistics: (page size of {r.choice([4096, 16384, 'big'])} bytes)"
    lines = [header, f"Pages free: {pages[0]:>25}.", f"Pages active: {pages[1]:>23}.", f"Pages wired down: {pages[2]:>19}.", f"Pages occupied by compressor: {pages[3]:>7}."]
    put(["vm_stat"], "\n".join(lines) + "\n", "\n".join(r.sample(lines, 3)), "Mach Virtual Memory Statistics:\nPages active: 1,234.\n")
    total = r.randint(1, 10**9)
    used = r.randint(0, total)
    df = "Filesystem   1024-blocks     Used Available Capacity iused      ifree %iused  Mounted on\n"
    put(["df", "-k", "/"], f"{df}/dev/disk3s1s1 {total} {used} {total - used} {used * 100 // total}% 404475 973 0%    /\n", bad=("", df, f"{df}map auto_home 0 0 0 100%\n"))
    left = r.choice(["4:23 remaining present: true", "(no estimate) present: true", "0:00 remaining present: true", "charge remaining"])
    battery = f"Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1234567)\t{r.randint(0, 100)}%; {r.choice(['discharging', 'charged', 'AC attached', ''])}; {left}\n"
    put(["pmset", "-g", "batt"], battery, bad=("Now drawing from 'AC Power'\n", " -InternalBattery-0\n", " -InternalBattery-0 87%;\tx%;;\n"))
    therm = f"\tCPU_Scheduler_Limit \t= {r.choice([100, 75, 0, 'x'])}\n\tCPU_Available_CPUs \t= 10\n\tCPU_Speed_Limit \t= {r.choice([100, 100, 50])}\n"
    put(["pmset", "-g", "therm"], therm, "Note: No thermal warning level has been recorded\n", bad=("CPU_Speed_Limit", "CPU_Speed_Limit = 99999999999\n"))
    put(["hostname", "-s"], "mini\n")
    put(["sw_vers", "-productName"], "macOS\n")
    put(["sw_vers", "-productVersion"], "26.1\n")
    s.same({"op": "stats"})


NAMES = ["Report", "falko", "Fallback", "photo é", "ÉTÉ", "日本", 'say "hi"', "Q3 plan", "notes", "IMG_0001", "Makefile"]
EXTS = [".png", ".PNG", ".jpg", ".pdf", ".tar.gz", ".mov", ".heic", "."]
TREES = ["Desktop", "Documents", "Downloads", "Pictures", "Movies", "Library/Mobile Documents/com~apple~CloudDocs", "Library/CloudStorage/Drive", "Screenshots", "Shots é"]
NOISY = ["Library/Caches", "code/node_modules/x", "code/target", ".hidden", "Photos.photoslibrary/originals", "code/worktrees/a", "Some.app/Contents"]


def make_files(r, s, dotted, folders):
    made = {}
    for tree in r.sample(TREES, r.randint(2, 7)) + r.sample(NOISY, 2):
        top = s.home / tree
        top.mkdir(parents=True, exist_ok=True)
        paths = []
        for n in range(r.randint(0, 14)):
            stem = f"{r.choice(NAMES)}{r.choice(['', ' ', str(n)])}{n}"
            path = top / some(r, 0.3, "sub/build" if r.random() < 0.3 else "Sub Folder") / (stem + (r.choice(EXTS) if dotted or r.random() < 0.7 else ""))
            path.parent.mkdir(parents=True, exist_ok=True)
            if r.random() < 0.05:
                path.symlink_to(r.choice([WORK / "nowhere", BLOOD, s.home]))
            elif folders and r.random() < 0.7:
                path.mkdir()
            else:
                path.write_bytes(b"x" * r.randint(0, 50))
                stamp = r.choice([r.randint(0, 2 * 10**18), r.randint(0, 2 * 10**18), -5 * 10**17, 1_700_000_000_123_456_789])
                os.utime(path, ns=(stamp, stamp))
            paths.append(str(path))
        made[str(top)] = paths + some(r, 0.2, [str(top / "gone.txt")], []) + some(r, 0.2, [str(top / ".DS_Store")], [])
    return made


def hits(r, paths):
    out = []
    for p in paths:
        hit = {"path": p, "score": r.choice([1, 0.5, 0.25, 12.75, r.random()]), "mtime": r.choice([5, 6, r.randint(0, 2**40)])}
        if r.random() < 0.04:
            hit |= r.choice([{"score": None}, {"mtime": -1}, {"score": "x"}, {"mtime": 1.5}, {"path": 5}, {"path": None}])
        out.append(hit)
    return r.choice([json.dumps({"hits": out, "took": 1}, ensure_ascii=r.random() < 0.5)] * 80 + ["", "{", "[]", '{"hits": 5}', '{"hits": [1, null, {}]}'])


def fsearch_replies(r, s, made, home_too):
    rules = []
    for root, paths in list(made.items()) + ([(str(s.home), sum(made.values(), []))] if home_too else []):
        grown = 0
        for window in ["1h", "6h", "1d", "7d", "30d", "365d"]:
            grown = r.randint(grown, len(paths))
            rules.append({"has": [f'in:"{root}"', f"mtime:<{window}"], "out": s.body(hits(r, paths[:grown]))} | some(r, 0.01, {"code": 1}, {}))
        rules.append({"has": [f'in:"{root}"'], "out": s.body(hits(r, paths))} | some(r, 0.1, mishap(r), {}))
    s.replies["fsearch"] = {"rules": rules}


def files(r, s):
    query = r.choice(["", "", " ", ".", "a", "o", "img", "falko", "FAL", "é", "ÉTÉ", "photo é", " report\u00a0", "^img$", "'plan'", "!notes", "ext:pdf q3", "zzz", '"hi"', "report !x a:b"])
    plain = query.strip() in ("", ".")
    folders = r.random() < 0.3
    # With nothing typed the Rust version drops names without a dot; `empty_query` covers that.
    made = make_files(r, s, plain, folders)
    roots = r.sample(sorted(made), r.randint(0, len(made)))
    fsearch_replies(r, s, made, True)
    s.same({
        "op": "files", "query": query, "newest": r.random() < 0.5, "folders": folders, "limit": r.choice([0, 1, 3, 20, 100]),
        "extensions": r.choice([[], [], ["PDF"], ["png", "x y"]]), "category": r.choice(["", "", "image", "screenshot"]),
        "roots": roots + some(r, 0.1, ["/nowhere"], []) + some(r, 0.1, [str(s.home / 'a"b')], []),
    })


def screenshots(r, s):
    made = make_files(r, s, True, False)
    fsearch_replies(r, s, made, False)
    place = r.choice(["~/Shots é", "~/Desktop", str(s.home / "Pictures"), "/nowhere", "~", "", " ~/Downloads "])
    s.reply(["defaults"], some(r, 0.8, place + "\n", ""), **some(r, 0.3, {"code": 1, "err": "does not exist\n"}, {}))
    dirs = r.sample(["~/Movies", "~/Documents", "/nowhere", "~nobody", ""], r.randint(0, 4))
    s.same({"op": "screenshots", "dirs": dirs})


IDS = ["a1b2c3d4e5f6", "my-container_1.2", "", "x; rm -rf /", 'x"y', "x`y`", "$x", "a b", "é", "x\ny", "x\\", "x'y"]
BARE = ["lock", "sleep", "empty_trash", "restart", "shut_down", "log_out"]


def action(r, s):
    s.iterm = r.random() < 0.5
    path = f"/Users/someone/{odd(r)}"
    op = r.choice([
        {"op": "activate", "terminal": r.choice(["iTerm2", "iTerm2", "Terminal", "Terminal", "Warp", "Kitty", "Unknown", "Hyper"]), "tty": r.choice(["/dev/ttys001", "/dev/ttys042", ""])},
        {"op": r.choice(["shell", "logs"]), "id": r.choice(IDS)},
        {"op": r.choice(["shell", "logs"]), "id": f"{r.getrandbits(48):012x}"},
        {"op": "open_url", "url": f"http{r.choice(['', 's'])}://example.com/{odd(r)}"},
        {"op": r.choice(["open_file", "reveal", "app"]), "path": path},
        {"op": "app", "path": f"/Applications/{odd(r)}.app"},
        {"op": "settings", "prefix": PREFIX, "pane": r.choice(PANES)},
        {"op": r.choice(BARE)},
    ])
    op["iterm"] = s.iterm
    s.reply(["osascript"], **r.choice([{}, {}, {"code": 1}, {"code": "signal"}, {"noise": 200_000}]))
    s.reply(["pmset"], **r.choice([{}, {"code": 1}]))
    s.reply(["open"])
    s.same(op)
    ran = [c["call"] for c in s.calls]
    plan = s.run(BLOOD, op | {"plan": True})
    check(not s.calls, f"{op}: planning ran {s.calls}")
    planned = [[step["program"], *step["args"]] for step in plan] if isinstance(plan, list) else []
    check(planned[: len(ran)] == ran, f"{op}: planned {planned}, ran {ran}")


OLD_APP = HERE.parents[3] / "desktop"
PREFIX = re.search(r'id\.startsWith\("settings:"\).*?openUrl\(`([^$]*)\$\{id\.slice\("settings:"\.length\)\}`\)', (OLD_APP / "src/App.tsx").read_text(), re.S)[1]
PANES = re.findall(r'^    \("([^"]+)", ', (OLD_APP / "src-tauri/src/commands.rs").read_text().split("const SETTINGS_PANES")[1].split("];")[0], re.M)
ADDRESSES = [
    "https://example.com/?q={q}", "https://example.com/{q}/{name}", "mailto:{name}@example.com", "x-example://run?a={q}", "example.com", "{q}", "{name}{q}",
    "file:///tmp/{q}", "/Users/someone/{name}.txt", "~/Notes", "notes/{q}", "plain words {q}", "", " -a", "\u2013x", "{", "}", "{}", "}{q}{", "{q{name}}", "{ q }", "{q", "{é}",
]


def quicklink(r, s):
    answers = {k: r.choice([odd(r), "", "{q}", "{name}", "a b&c=d", "}", "-aCalculator"]) for k in r.sample(["q", "name", "", "é", " q ", "q{name"], r.randint(0, 6))}
    url = r.choice(ADDRESSES) + some(r, 0.4, r.choice(ADDRESSES))
    s.reply(["open"], **some(r, 0.2, {"noise": 200_000}, {}))
    op = {"op": "quicklink", "url": some(r, 0.05, "-") + url, "answers": answers, "browser": r.choice(["default", "chrome", "safari"])}
    want, want_calls, got, got_calls = s.both(op)
    if want_calls[0]["call"][-1].startswith("-"):
        check(want is None and got == {"error": "refused"} and not got_calls, f"{op}: not refused: {got} {got_calls}")
    else:
        compare(op, want, want_calls, got, got_calls)


KINDS = {quicklink: 5, agents: 5, vite: 5, docker: 2, git: 2, gh: 5, stats: 2, files: 5, screenshots: 2, action: 5}
USES = {quicklink: ["osascript"], agents: ["ps", "lsof", "git"], vite: ["ps", "lsof", "git"], docker: ["docker"], git: ["git"], gh: ["gh"], stats: ["sysctl", "vm_stat", "df", "pmset"], files: ["fsearch"], screenshots: ["defaults", "fsearch"], action: ["osascript", "pmset"]}


def seeded(seed):
    r = random.Random(seed)
    kind = r.choices(list(KINDS), list(KINDS.values()))[0]
    s = Scene(f"seed-{seed}")
    if r.random() < 0.05:
        s.drop(r.choice(USES[kind]))
    try:
        kind(r, s)
    except Mismatch as e:
        return f"seed {seed}: {e}"
    shutil.rmtree(s.root)
    return None


FOREVER = {"sleep_ms": 60_000}
PS_CLAUDE = " 100     1       00:05 ttys001  claude           claude\n"
OPS = {
    "ps": ({"op": "agents"}, 3), "docker": ({"op": "docker"}, 3), "gh": ({"op": "assigned"}, 2), "defaults": ({"op": "screenshots", "dirs": []}, 3),
    "fsearch": ({"op": "files", "query": "a", "roots": [], "extensions": [], "category": "", "limit": 5}, 6),
    "osascript": ({"op": "restart"}, 8), "pmset": ({"op": "sleep"}, 8), "open": ({"op": "open_file", "path": "/x"}, 5),
}


def hangs(program, side):
    def case(s):
        op, limit = OPS[program]
        s.reply([program], "partial", noise=500_000, **FOREVER)
        result = s.run(side, op)
        check(result == [] or "error" in result, f"{result}")
        check(limit <= s.took < limit + GRACE, f"took {s.took:.1f}s, not {limit}s")
        check(not s.alive(), f"left {s.alive()} running")

    case.__name__ = f"{program}_hangs_{Path(side).name}"
    return case


def lsof_hangs(s):
    s.reply(["ps"], PS_CLAUDE)
    s.reply(["lsof"], "p100\nn/x\n", **FOREVER)
    want = s.same({"op": "agents"})
    check(want[0]["cwd"] == "" and s.took < 2 + GRACE and not s.alive(), f"{want} after {s.took:.1f}s")


def gh_search_hangs(s):
    s.reply(["gh", "--version"], "2")
    s.reply(["gh"], "[]", **FOREVER)
    want = s.same({"op": "assigned"})
    check(want["error"].endswith("timed out after 8s"), f"{want}")


def gh_lists_hang(s):
    s.reply(["gh", "--version"], "2")
    s.reply(["gh"], "[]", **FOREVER)
    s.same({"op": "prs", "repos": ["example/one", "example/two", "example/three"]})
    check(s.took < 8 + GRACE and not s.alive(), f"took {s.took:.1f}s, left {s.alive()}")


def one_deadline(s, op, limit, started):
    result = s.run(BLOOD, op)
    check(limit <= s.took < limit + GRACE and not s.alive(), f"{op['op']}: {s.took:.1f}s, not {limit}s; left {s.alive()}")
    check(len(s.calls) == started, f"{op['op']}: {len(s.calls)} programs ran, not {started}")
    return result


def many_repos_hang(s):
    s.reply(["gh", "--version"], "2")
    s.reply(["gh"], "[]", **FOREVER)
    check(one_deadline(s, {"op": "prs", "repos": [f"a/{n}" for n in range(12)]}, 8, 1 + 8) == [], "answers from nowhere")


def many_folders_hang(s):
    roots = [str(s.home / f"r{n}") for n in range(12)]
    for root in roots:
        Path(root).mkdir()
    s.reply(["fsearch"], "{}", **FOREVER)
    check(one_deadline(s, search_op(s, query="a", roots=roots), 6, 8) == [], "files from nowhere")


def slow_time_windows(s):
    s.reply(["fsearch"], '{"hits": []}', sleep_ms=1700)
    one_deadline(s, search_op(s, newest=True, roots=[str(s.home)]), 6, 4)


def many_agents_hang(s):
    s.reply(["ps"], "".join(f"{100 + n} 1 00:05 ttys001 claude claude\n" for n in range(20)))
    s.reply(["lsof"], "n/x\n", sleep_ms=1500)
    s.reply(["git config"], code=1)
    s.reply(["git"], "", **FOREVER)
    # Eight take 1.5 + 3 s, the next eight stop with the request, and the last four never start.
    got = one_deadline(s, {"op": "agents"}, 8, 1 + 16 * 3)
    check(len(got) == 20 and not any(a["git"]["is_repo"] for a in got), f"{got}")


def many_servers_hang(s):
    s.reply(["ps"], "".join(f"{100 + n} 00:05 vite vite\n" for n in range(20)))
    s.reply(["lsof", "-iTCP", "-sTCP:LISTEN", "-P", "-n", "-F", "pn"], "".join(f"p{100 + n}\nn*:{5000 + n}\n" for n in range(20)))
    s.reply(["lsof"], "n/x\n", sleep_ms=1500)
    s.reply(["git config"], code=1)
    s.reply(["git"], "", **FOREVER)
    check(len(one_deadline(s, {"op": "vite"}, 8, 2 + 16 * 3)) == 20, "servers lost")


def slow_answers_keep_order(s):
    s.reply(["gh", "--version"], "2")
    repos = [f"a/{n}" for n in range(12)]
    fields = "number,title,author,url,createdAt,labels,isDraft"
    for n, repo in enumerate(repos):
        answer = json.dumps([{"number": n, "title": "t", "author": {}, "url": "u"}])
        s.reply(["gh", "pr", "list", "--repo", repo, "--state", "open", "--limit", "50", "--json", fields], answer, sleep_ms=(12 - n) * 60)
    s.same({"op": "prs", "repos": repos})
    s.reply(["ps"], "".join(f"{100 + n} 1 00:05 ttys001 claude claude\n" for n in range(12)))
    for n in range(12):
        s.reply(["lsof", "-a", "-d", "cwd", "-p", str(100 + n), "-F", "n"], f"n/{n}\n", sleep_ms=(12 - n) * 60)
    s.same({"op": "agents"})
    check(s.took < 12 * 13 / 2 * 0.06 / 2, f"one after another: {s.took:.1f}s")


def git_config_hangs(s):
    s.reply(["git config"], "", **FOREVER)
    s.reply(["git"], "# branch.head main\n")
    check(one_deadline(s, {"op": "git", "dir": "/x"}, 3, 1)["is_repo"] is False, "went on without the filters")


def script_hangs_then_opens(s):
    s.reply(["osascript"], **FOREVER)
    s.reply(["open"])
    check(s.same({"op": "activate", "terminal": "iTerm2", "tty": "/dev/ttys001"}) is None, "no fallback")


def git_hangs(s):
    s.reply(["git"], "", **FOREVER)
    check(s.run(RUST, {"op": "git", "dir": "/x"}, limit=6) == "hung", "the Rust version now limits git")
    got = s.run(BLOOD, {"op": "git", "dir": "/x"})
    check(got["is_repo"] is False and 3 <= s.took < 3 + GRACE and not s.alive(), f"{got} after {s.took:.1f}s")


def child_survives_timeout(s):
    s.reply(["docker"], "", child=7, **FOREVER)
    s.run(RUST, {"op": "docker"})
    check(s.took > 6.5, f"the Rust version now ends on time: {s.took:.1f}s")
    s.run(BLOOD, {"op": "docker"})
    check(len(s.pids) == 2 and s.took < 3 + GRACE and not s.alive(), f"took {s.took:.1f}s, left {s.alive()}")


def child_keeps_pipe_open(s):
    s.reply(["docker"], '{"ID":"a"}\n' * 30_000, child=5)
    want = s.run(RUST, {"op": "docker"})
    check(s.took > 4.5, f"the Rust version no longer waits for the pipe: {s.took:.1f}s")
    got = s.run(BLOOD, {"op": "docker"})
    check(got == want and len(got) == 30_000 and s.took < GRACE, f"{len(got)} rows after {s.took:.1f}s")
    check(len(s.alive()) == 1, "a finished program's own child was killed")


def big_output(s):
    s.reply(["docker"], '{"ID":"a","Names":"é"}\n' * 200_000, noise=8_000_000)
    check(len(s.same({"op": "docker"})) == 200_000, "rows lost")


def endless_output(s):
    for program, op in ("gh", {"op": "assigned"}), ("docker", {"op": "docker"}):
        s.reply([program, "--version"], "2")
        s.reply([program], forever=True)
        got = s.run(BLOOD, op)
        check(got == [] or got["error"].endswith("printed more than 16 MB"), f"{got}")
        check(s.took < GRACE and not s.alive(), f"{program}: took {s.took:.1f}s, left {s.alive()}")


def closed_output(s):
    s.reply(["docker"], '{"ID":"a"}\n', close_out=True, noise=300_000)
    check(len(s.same({"op": "docker"})) == 1 and s.took < GRACE, f"took {s.took:.1f}s")


def filter_that_cannot_be_turned_off(s):
    s.reply(["git"], "# branch.head main\n")
    for names in b"filter.a=b.clean\0", b"filter.\xff.clean\0":
        s.reply(["git config"], names)
        check(s.run(BLOOD, {"op": "git", "dir": "/x"})["is_repo"] is False and len(s.calls) == 1, f"{names}: {s.calls}")


# Each makes a repository whose own config starts a program (`evil`) when plain `git status` runs in it.
def names_programs(real, make):
    def config(repo, *pairs):
        for key, value in zip(pairs[::2], pairs[1::2]):
            real(repo, "config", key, value)

    def filtered(repo, name, key, evil):
        config(repo, f"filter.{name}.{key}", evil)
        (repo / ".git/info/attributes").write_text(f"* filter={name}\n")

    def inside(repo, evil):
        real(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(make(f"{repo.name}-inner")), "sub")
        real(repo, "commit", "-qm", "s")
        config(repo / "sub", "filter.x.clean", evil)
        (repo / "sub/.gitattributes").write_text("* filter=x\n")
        os.utime(repo / "sub/f", (1, 1))

    def hook(repo, evil):
        path = repo / ".git/hooks/post-index-change"
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"#!/bin/sh\n{evil}\n")
        path.chmod(0o755)

    def included(repo, evil):
        filtered(repo, "x", "clean", evil)
        (repo / ".git/config").rename(repo / ".git/more")
        (repo / ".git/config").write_text("[include]\npath = more\n")

    def lacks_objects(repo, evil):
        config(repo, "core.repositoryformatversion", "1", "extensions.partialClone", "origin", "remote.origin.promisor", "true")
        config(repo, "remote.origin.url", str(repo), "remote.origin.uploadpack", evil)
        tree = real(repo, "rev-parse", "HEAD^{tree}").stdout.decode().strip()
        (repo / ".git/objects" / tree[:2] / tree[2:]).unlink()

    return {
        "watcher": lambda repo, evil: config(repo, "core.fsmonitor", evil),
        "clean": lambda repo, evil: filtered(repo, "x", "clean", evil),
        "process": lambda repo, evil: filtered(repo, "x", "process", evil),
        "equals": lambda repo, evil: filtered(repo, "a=b", "clean", evil),
        "submodule": inside, "hook": hook, "included": included, "lacks_objects": lacks_objects,
    }


def hostile_repository(s):
    git = shutil.which("git")
    ran = s.root / "ran"
    env = {"PATH": f"{Path(git).parent}:/usr/bin:/bin", "HOME": str(s.home)}
    real = lambda repo, *args: subprocess.run([git, "-c", "user.name=a", "-c", "user.email=a", "-C", repo, *args], env=env, check=True, capture_output=True)

    def make(name):
        repo = s.root / name
        repo.mkdir()
        real(repo, "init", "-qb", "main")
        (repo / "f").write_text("a\n")
        real(repo, "add", "f")
        real(repo, "commit", "-qm", "x")
        return repo

    for name, plant in names_programs(real, make).items():
        started = {}
        for program in RUST, BLOOD:
            repo = make(f"{name}-{Path(program).name}")
            plant(repo, f"echo x >> '{ran}'; cat")
            os.utime(repo / "f", (1, 1))
            index = (repo / ".git/index").read_bytes()
            ran.unlink(missing_ok=True)
            done = subprocess.run([program, json.dumps({"op": "git", "dir": str(repo)})], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
            time.sleep(0.1)
            started[Path(program).name] = ran.exists()
            check(done.returncode == 0, f"{name}: {done.stderr}")
        check(started == {"rust": True, "blood": False}, f"{name}: the repository's program ran: {started}")
        check((repo / ".git/index").read_bytes() == index, f"{name}: the repository was written to")
        want = name not in ("equals", "lacks_objects")
        check(json.loads(done.stdout)["is_repo"] is want, f"{name}: {done.stdout}")


def closed_early(s):
    s.reply(["docker"], '{"ID":"a"}', sleep_ms=300)
    s.same({"op": "docker"})
    check(s.took < 0.3 + GRACE, f"took {s.took:.1f}s")


def cut_names(s):
    lines = [" 10 1 01:00 ?? /Applications/iT /Applications/iTerm.app/Contents/MacOS/iTerm2", " 100 10 00:05 ttys001 claude claude"]
    s.reply(["ps"], "\n".join(lines) + "\n")
    want, _, got, _ = s.both({"op": "agents"})
    check((want[0]["terminal_app"], got[0]["terminal_app"]) == ("Unknown", "iTerm2"), f"{want} {got}")


def sealed_volume(s):
    s.reply(["df"], "Filesystem\n/dev/disk3s1s1 1000 100 300 25% 4 9 0% /\n")
    want, _, got, _ = s.both({"op": "stats"})
    check((want["disk_used"], got["disk_used"]) == (102_400, 716_800), f"{want['disk_used']} {got['disk_used']}")


def locale(s):
    s.reply(["sysctl", "-n", "vm.loadavg"], "{ 1,85 2,12 1,98 }\n", "{ 1.85 2.12 1.98 }\n")
    s.reply(["ps"], PS_CLAUDE)
    s.reply(["lsof"], "n/Users/someone/d\\xc3\\xa9j\\xc3\\xa0\n", "n/Users/someone/déjà\n")
    want, _, got, _ = s.both({"op": "stats"})
    check((want["load_1m"], got["load_1m"]) == (0.0, 1.85), f"{want} {got}")
    want, _, got, _ = s.both({"op": "agents"})
    check((want[0]["project"], got[0]["project"]) == ("d\\xc3\\xa9j\\xc3\\xa0", "déjà"), f"{want} {got}")


def search_op(s, **more):
    return {"op": "files", "query": "", "roots": [], "extensions": [], "category": "", "limit": 50} | more


def found(s, *paths):
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    s.reply(["fsearch"], json.dumps({"hits": [{"path": str(p)} for p in paths]}))


def empty_query(s):
    found(s, s.home / "a.txt", s.home / "Makefile")
    want, _, got, _ = s.both(search_op(s))
    check(([f["name"] for f in want], [f["name"] for f in got]) == (["a.txt"], ["a.txt", "Makefile"]), f"{want} {got}")


def similar_home(s):
    found(s, Path(f"{s.home}2") / "a.txt")
    want, _, got, _ = s.both(search_op(s))
    check((want[0]["parent"], got[0]["parent"]) == ("~2", f"{s.home}2"), f"{want} {got}")


def nested_folders(s):
    found(s, s.home / "Desktop/shots/a.png")
    want, _, got, _ = s.both({"op": "screenshots", "dirs": ["~/Desktop/shots"]})
    check((len(want), len(got)) == (2, 1), f"{want} {got}")


def hostile_tty(s):
    s.reply(["osascript"])
    s.reply(["open"])
    for tty in ['/dev/x" then\ndo shell script "id', "/dev/a\\", "/dev/é", "/dev/", "ttys001"]:
        for app in "iTerm2", "Terminal":
            _, _, _, calls = s.both({"op": "activate", "terminal": app, "tty": tty})
            check([c["call"] for c in calls] == [["open", "-a", app]], f"{tty}: {calls}")


def hostile_targets(s):
    s.reply(["osascript"])
    s.reply(["open"])
    refused = [{"op": "shell", "id": "--privileged"}, {"op": "logs", "id": "-f"}, {"op": "open_url", "url": "-aCalculator"}, {"op": "open_url", "url": "file:///x.app"}]
    refused += [{"op": "open_file", "path": "-aCalculator"}, {"op": "reveal", "path": "x"}, {"op": "open_file", "path": "https://example.com"}]
    refused += [{"op": "settings", "prefix": PREFIX, "pane": p} for p in ["", "a b", "x?y", "é", "a/b", "a:b", "x\ny"]]
    refused += [{"op": "app", "path": "-aCalculator"}, {"op": "app", "path": "Calculator.app"}]
    for browser in "default", "chrome", "safari":
        refused += [{"op": "quicklink", "browser": browser, "url": u, "answers": {"q": "-aCalculator", "e": ""}} for u in ["-aCalculator", "-", "--args", "{q}", "{e}{q}", "{e}-R"]]
    for op in refused:
        want, want_calls, got, calls = s.both(op)
        check(want is None and len(want_calls) == 1, f"{op}: the Rust version refuses it now")
        check(got == {"error": "refused"} and not calls, f"{op}: {got} {calls}")


def every_pane(s):
    check(len(PANES) > 30 and PREFIX.endswith(":"), f"{PREFIX} {PANES}")
    s.reply(["open"])
    for pane in PANES:
        s.same({"op": "settings", "prefix": PREFIX, "pane": pane})
        check(s.calls[0]["call"] == ["open", PREFIX + pane], f"{s.calls}")


def open_fails(s):
    s.reply(["open"], code=1)
    want, _, got, _ = s.both({"op": "open_file", "path": "/gone"})
    check(want is None and "error" in got, f"{want} {got}")


def absurd_numbers(s):
    top = 2**64 - 1
    s.reply(["ps"], f" 100 1 {top}-23:59:59 ttys001 claude claude\n")
    check(len(s.run(BLOOD, {"op": "agents"})) == 1, "agent lost")
    s.reply(["sysctl", "-n", "hw.memsize"], f"{top}")
    s.reply(["vm_stat"], f"Pages active: {top}.\nPages wired down: {top}.\n")
    s.reply(["df"], f"x\na {top} 1 0 4 5 6 7 /\n")
    got = s.run(BLOOD, {"op": "stats"})
    check(got["mem_used"] == top and got["disk_total"] == top, f"{got}")


def short_path(s):
    """As at login or from Finder: PATH has only the system's folders, and the programs are elsewhere."""
    s.drop("docker")
    s.reply(["docker"], '{"ID":"1","Names":"db","Image":"i","Status":"Up","Ports":""}')
    more = [*map(str, OUTSIDE), *(f"{s.home}/{place}" for place in (".rd/bin", ".docker/bin", ".local/bin"))]
    system = ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    for folder in map(Path, more[len(OUTSIDE):]):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "docker").symlink_to(STANDIN)
        for path, want in (":".join(system), system + more), (None, system + more), ("", system + more), (f"{folder}:/bin:{folder}", [str(folder), "/bin", *(m for m in more if m != str(folder))]):
            got = s.run(BLOOD, {"op": "docker"}, path=path)
            check(got and got[0]["name"] == "db", f"docker in {folder} with PATH {path!r}: {got}")
            check(s.calls[0]["path"] == ":".join(want), f"{path!r} became {s.calls[0]['path']}")
        (folder / "docker").unlink()


def nothing_installed(s):
    for p in PROGRAMS + ["fsearch"]:
        s.drop(p)
    ops = [op for op, _ in OPS.values()] + [{"op": "stats"}, {"op": "vite"}, {"op": "git", "dir": "/x"}, {"op": "prs", "repos": ["a/b"]}]
    for op in ops + [{"op": "activate", "terminal": "iTerm2", "tty": "/dev/ttys001"}]:
        s.same(op)


HANGS = [hangs(p, side) for p in OPS for side in (RUST, BLOOD)] + [
    lsof_hangs, gh_search_hangs, gh_lists_hang, script_hangs_then_opens, git_hangs, child_survives_timeout, child_keeps_pipe_open,
    many_repos_hang, many_folders_hang, slow_time_windows, many_agents_hang, many_servers_hang, slow_answers_keep_order, git_config_hangs,
]
SPECIAL = [
    big_output, closed_early, cut_names, sealed_volume, locale, empty_query, similar_home, nested_folders, hostile_tty, hostile_targets,
    every_pane, open_fails, absurd_numbers, nothing_installed, short_path, endless_output, closed_output, filter_that_cannot_be_turned_off,
    hostile_repository,
]


def special(case):
    s = Scene(case.__name__)
    try:
        case(s)
    except Mismatch as e:
        return f"{case.__name__}: {e}"
    return None


only_standins_can_run()
with ThreadPoolExecutor(os.cpu_count()) as pool:
    wrong = [f for f in pool.map(seeded, range(SEEDS)) if f]
    print(f"seeded cases: {SEEDS}, results and recorded arguments compared; mismatches: {len(wrong)}", flush=True)
    failures = [f for f in pool.map(special, SPECIAL) if f]
with ThreadPoolExecutor(len(HANGS)) as pool:
    failures += [f for f in pool.map(special, HANGS) if f]
print(f"special cases: {len(SPECIAL) + len(HANGS)} ({len(HANGS)} about hanging), failed: {len(failures)}")
for f in (failures + wrong)[:10]:
    print(f[:3000])
if failures or wrong:
    print(f"kept: {WORK}")
    sys.exit(1)
shutil.rmtree(WORK)
