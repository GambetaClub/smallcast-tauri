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

SEEDS = int(sys.argv[3]) if len(sys.argv) > 3 else 200
WORK = Path(tempfile.mkdtemp(prefix="parity-")).resolve()
BLOOD, RUST = (shutil.copy(program, WORK / name) for program, name in zip(sys.argv[1:3], ["blood", "rust"]))
GIT = shutil.which("git")
ME = "[user]\nname = smallcast\nemail = smallcast@local\n"


class Mismatch(Exception):
    pass


def check(ok, what):
    if not ok:
        raise Mismatch(what)


def git(*args, env=None, strict=True):
    env = env or {"HOME": str(WORK), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "file"}
    done = subprocess.run([GIT, *args], env=env, capture_output=True)
    check(done.returncode == 0 or not strict, f"git {args}: {done.stderr.decode()}")
    return done.stdout.decode()


class Machine:
    def __init__(self, world, name, settings=ME):
        self.world = world
        self.name = name
        self.home = world.base / name
        self.root = self.home / "smallcast"
        self.repo = self.root / ".backup-git"
        self.home.mkdir()
        self.root.mkdir(mode=0o700)
        self.settings(settings)
        self.config = {
            "enabled": True, "remote": str(world.remote), "branch": "main", "include_analytics": False, "last_synced_ms": None,
            "last_error": None, "auto_interval_min": 10,
        }
        if sys.platform == "darwin":
            (self.home / "Library").mkdir()
            (self.home / "Library/Application Support").symlink_to(self.home)

    def settings(self, text):
        (self.home / ".gitconfig").write_text(text)

    def env(self, **more):
        # Only local remotes: git itself refuses every other kind.
        return {
            "HOME": str(self.home), "XDG_DATA_HOME": str(self.home), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "file",
        } | more

    def start(self, op, count=0, env={}, **config):
        script = json.dumps({"op": op, "root": str(self.root), "count": count, "config": self.config | config})
        return subprocess.Popen(
            [self.world.program, script], env=self.env(**env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, start_new_session=True,
        )

    def finish(self, child, op):
        out, err = child.communicate(timeout=100)
        check(child.returncode == 0, f"{Path(self.world.program).name} {self.name} {op} exited {child.returncode}: {err}")
        return json.loads(out)

    def run(self, op, **how):
        return self.finish(self.start(op, **how), op)

    def ok(self, op, **how):
        result = self.run(op, **how)
        check(not failed(result), f"{Path(self.world.program).name} {self.name} {op}: {result}")
        return result

    def fails(self, op, why="", **how):
        result = self.run(op, **how)
        check(failed(result) and why in result["error"], f"{Path(self.world.program).name} {self.name} {op}: {result}, not {why!r}")
        return result["error"]

    def git(self, *args, **how):
        return git("-C", self.root, "--git-dir", self.repo, "--work-tree", self.root, *args, env=self.env(), **how)

    def join(self):
        # The old app has no way to connect a second machine to a remote in use, so this does it by hand.
        git("clone", "--quiet", "--separate-git-dir", self.repo, self.world.remote, self.home / "clone", env=self.env())
        for path in (self.home / "clone").iterdir():
            path.rename(self.root / path.name)

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False)).encode())

    def read(self, name):
        return (self.root / name).read_bytes().decode()

    def load(self, name):
        return json.loads(self.read(name))

    def files(self, pattern="*"):
        found = (p for p in self.root.rglob(pattern) if p.is_file())
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(found) if ".backup-git" not in p.parts and p.name != ".git"}

    def sound(self):
        for name, data in self.files("*.json").items():
            try:
                json.loads(data)
            except ValueError as e:
                raise Mismatch(f"{self.name}: {name} is damaged ({e}): {data.decode()}")

    def tidy(self):
        left = [str(p) for p in [self.repo / "merge", *self.repo.glob("worktrees/*"), *self.repo.rglob("*.lock")] if p.exists()]
        check(not left, f"left behind: {left}")


class World:
    def __init__(self, base, program):
        self.base = base
        self.program = program
        base.mkdir(parents=True)
        self.remote = base / "remote.git"
        git("init", "--quiet", "--bare", "--initial-branch=main", self.remote)

    def machine(self, name, settings=ME, joined=False):
        m = Machine(self, name, settings)
        if joined:
            m.join()
        return m

    def first(self, settings=ME):
        m = self.machine("a", settings)
        store_files(m)
        return m

    def two(self, settings=ME):
        a = self.first()
        a.ok("init")
        return a, self.machine("b", settings, joined=True)

    def names(self, branch="main"):
        return git("--git-dir", self.remote, "ls-tree", "-r", "-z", "--name-only", branch, strict=False).split("\0")[:-1]

    def show(self, name, branch="main"):
        return git("--git-dir", self.remote, "show", f"{branch}:{name}")

    def history(self):
        log = git("--git-dir", self.remote, "log", "--all", "--topo-order", "--format=%an %ae %cn %ce %T %D %s")
        return re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d", "TIME", log)


def failed(result):
    return isinstance(result, dict) and "error" in result


def items(*names):
    # What both a snippet and a clipboard entry need.
    old = {"created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z", "copied_at": "2026-01-01T00:00:00Z", "deleted": False, "char_count": 1}
    return [{"id": n, "name": n, "text": f"text of {n}", "rev": 1} | old for n in names]


SNIPPETS = "workspaces/p/snippets.json"


def store_files(m):
    workspace = {"id": "p", "name": "P", "color": "c"}
    m.write("config.json", {"active_workspace": "p", "workspaces": [workspace], "a": 1, "b": 2, "c": 3, "d": 4, "screenshot_dirs": [], "github_repos": []})
    m.write(SNIPPETS, items("one", "two", "three"))
    m.write("clipboard.json", [])


def compare(what, theirs, ours):
    (a, x), (b, y) = theirs, ours
    if failed(x) and failed(y) and not x["error"].startswith("Remote"):
        x = y = "refused"
    if isinstance(x, dict) and "remote" in x and isinstance(y, dict) and "remote" in y:
        x, y = (r | {"remote": r["remote"] and Path(r["remote"]).name} for r in (x, y))
    check(x == y, f"{what}\n  want {theirs[1]}\n  got  {ours[1]}")
    check(a.files() == b.files(), f"{what}: files\n  want {a.files()}\n  got  {b.files()}\n  after {theirs[1]} and {ours[1]}")
    check(a.world.history() == b.world.history(), f"{what}: remote history\n  want {a.world.history()}\n  got  {b.world.history()}")


TEXTS = ["plain", "déjà vu", "日本 😀", 'say "hi"', "two\nlines", "back\\slash", "<<<<<<< HEAD", ""]
EDITS = ["snippet", "snippet", "change", "change", "config", "clip", "theme", "drop_theme", "analytics", "recommender", "ignored", "crlf"]


def edit(r, m):
    kind, number, text = r.choice(EDITS), r.randint(0, 999), r.choice(TEXTS)
    path = f"workspaces/{r.choice('ppw')}/{r.choice(['snippets', 'quicklinks'])}.json"
    old = m.load(path) if (m.root / path).exists() else []
    if kind == "snippet":
        old.insert(r.randint(0, len(old)), items(f"n{number}")[0] | {"text": text})
        m.write(path, old)
    elif kind == "change" and old:
        r.choice(old).update({"text": f"{text}{number}", "rev": number})
        m.write(path, old)
    elif kind == "config":
        m.write("config.json", m.load("config.json") | {r.choice("abcd"): number})
    elif kind == "clip":
        m.write("clipboard.json", (items(f"c{number}") + m.load("clipboard.json"))[:6])
    elif kind == "theme":
        m.write(f"themes/{r.choice(['', 'é '])}{number % 5}.json", {"name": text, "n": number})
    elif kind == "drop_theme" and (m.root / "themes").exists():
        r.choice(sorted((m.root / "themes").iterdir())).unlink()
        if not list((m.root / "themes").iterdir()):
            (m.root / "themes").rmdir()
    elif kind == "analytics":
        m.write("analytics.jsonl", (m.read("analytics.jsonl") if (m.root / "analytics.jsonl").exists() else "") + f'{{"ts":{number}}}\n')
    elif kind == "recommender":
        m.write("recommender_state.json", {"n": number})
    elif kind == "ignored":
        m.write(f"icons/{number}.png", "x")
        m.write("half.json.tmp", "{")
    elif kind == "crlf":
        m.write("notes.txt", f"{number}\r\ntwo\n")


class Pair:
    # The same machine in both worlds.
    def __init__(self, theirs, ours):
        self.both = (theirs, ours)
        self.overwritten = False

    def do(self, op, **config):
        theirs, ours = ((m, m.run(op, **config)) for m in self.both)
        compare(f"{ours[0].name} {op} {config or ''}", theirs, ours)
        return ours[1]

    def unreachable(self, op):
        for m in self.both:
            m.world.remote.rename(m.world.base / "away")
        theirs, ours = ((m, m.run(op)) for m in self.both)
        for m in self.both:
            (m.world.base / "away").rename(m.world.remote)
        compare(f"{ours[0].name} {op} without a remote", theirs, ours)
        check(op == "status" or failed(ours[1]), f"{op} worked without a remote")

    def clean(self):
        return self.do("status")["dirty_count"] == 0


OPS = {"sync": 9, "force": 2, "pull": 3, "status": 1, "unreachable": 2, "init": 1, "due": 2}


def step(r, a, b):
    pair, other = r.choice([(a, b), (b, a)])
    for _ in range(r.choice([0, 1, 1, 2, 3])):
        seed = r.random()
        for m in pair.both:
            edit(random.Random(seed), m)
    if pair.overwritten:
        # The two differ here on purpose: see `overwritten_remote`. A sync that finds no remote still commits, and Rust only pulls then.
        pair.unreachable("sync")
        pair.overwritten = failed(pair.do("pull"))
        return
    op = r.choices(list(OPS), list(OPS.values()))[0]
    if op in ("sync", "status"):
        pair.do(op)
    elif op == "pull" and pair.clean():
        pair.do("pull")
    elif op == "force":
        # Rust pushes only what a sync has committed: see `force_push_with_changes`.
        pair.do("sync")
        other.overwritten |= not failed(pair.do("force"))
    elif op == "unreachable":
        pair.unreachable(r.choice(["sync", "init", "status", "pull" if pair.clean() else "sync"]))
    elif op == "init":
        pair.do("init", **r.choice([{}, {"remote": "  "}, {"remote": str(WORK / "nowhere")}]))
        for m in pair.both:
            m.git("remote", "set-url", "origin", m.world.remote)
    elif op == "due":
        ago = r.choice([None, 0, 50, 70, 590, 610, 10**8])
        pair.do(
            "due", auto_interval_min=r.choice([0, 1, 10]), enabled=r.random() < 0.8, remote=r.choice(["x", "x", "x", " "]),
            last_synced_ms=None if ago is None else int(time.time() * 1000) - ago * 1000,
        )
    pair.do("status")


def sequence(seed):
    r = random.Random(seed)
    base = WORK / f"seed-{seed}"
    try:
        worlds = [World(base / side, program) for side, program in (("rust", RUST), ("blood", BLOOD))]
        a = Pair(*(w.first() for w in worlds))
        if r.random() < 0.3:
            a.do(r.choice(["status", "sync", "pull", "force", "due"]))
        analytics = r.random() < 0.4
        for m in a.both:
            m.config["include_analytics"] = analytics
        a.do("init")
        b = Pair(*(w.machine("b", joined=True) for w in worlds))
        for m in b.both:
            m.config["include_analytics"] = analytics
        for _ in range(r.randint(3, 6)):
            step(r, a, b)
        for pair in a, b:
            pair.both[1].sound()
            pair.both[1].tidy()
    except Mismatch as e:
        return f"seed {seed}: {e}"
    shutil.rmtree(base)
    return None


def worlds(base):
    return World(base / "rust", RUST), World(base / "blood", BLOOD)


def replace_backup(w):
    a = w.first()
    a.ok("init")
    b = w.machine("b")
    b.write("config.json", {"new": 1})
    b.fails("init", "Remote already has commits on `main`. Either start from an empty repo, or click Force Push")
    return a, b


def advice_after_full_remote(base):
    theirs, ours = worlds(base)
    _, b = replace_backup(theirs)
    b.fails("force", "src refspec main does not match any")
    _, b = replace_backup(ours)
    b.ok("force")
    check(ours.names() == [".gitignore", "config.json"] and ours.show("config.json") == b.read("config.json"), f"{ours.names()}")
    b.write("config.json", {"new": 2})
    b.ok("sync")


def overwritten_remote(base):
    theirs, ours = worlds(base)
    a, b = replace_backup(theirs)
    b.fails("sync")
    b.ok("force")
    a.ok("sync")
    check(not (a.root / SNIPPETS).exists(), "the Rust version no longer deletes what another machine left out")

    a, b = replace_backup(ours)
    b.ok("force")
    before = a.files()
    for _ in range(2):
        a.fails("sync", "Another machine replaced the backup.")
        check(a.files() == before, "a refused sync changed files")
    a.write("themes/mine.json", {})
    a.ok("pull")
    check(set(a.files()) == {".gitignore", "config.json", "themes/mine.json"}, f"{a.files().keys()}")
    a.ok("sync")
    b.ok("sync")
    check((b.root / "themes/mine.json").exists(), "the machines did not meet again")


def overwritten_then_put_back(base):
    ours = worlds(base)[1]
    a, b = replace_backup(ours)
    b.ok("force")
    a.fails("sync", "Another machine")
    a.ok("force")
    check(ours.show(SNIPPETS) == a.read(SNIPPETS), "Force Push did not restore the backup")
    b.fails("sync", "Another machine")


def force_push_with_changes(base):
    for w in worlds(base):
        a = w.first()
        a.ok("init")
        a.write("clipboard.json", items("new"))
        a.ok("force")
        check((w.show("clipboard.json") == a.read("clipboard.json")) == (w.program == BLOOD), f"{w.program}: {w.show('clipboard.json')}")


def force_push_is_leased(base):
    for w in worlds(base):
        a, b = w.two()
        b.write("clipboard.json", items("b"))
        b.ok("sync")
        a.write("clipboard.json", items("a"))
        a.fails("force", "stale info")
        check("text of b" in w.show("clipboard.json"), "an unseen push was overwritten")


def pull_with_changes(base):
    for w in worlds(base):
        a, b = w.two()
        b.write("themes/x.json", {})
        b.ok("sync")
        a.write("clipboard.json", items("a"))
        if w.program == RUST:
            a.fails("pull", "You have unstaged changes")
        else:
            a.ok("pull")
            check((a.root / "themes/x.json").exists() and a.load("clipboard.json") == items("a"), "pull lost something")
            check(w.show("clipboard.json") == "[]", "pull pushed")


def analytics_turned_off(base):
    for w in worlds(base):
        a = w.first()
        a.write("analytics.jsonl", "one\n")
        a.ok("init", include_analytics=True)
        a.write("analytics.jsonl", "one\nprivate\n")
        a.ok("sync")
        check(("private" in w.show("analytics.jsonl")) == (w.program == RUST), f"{w.program}: {w.show('analytics.jsonl')!r}")
        check(a.read("analytics.jsonl") == "one\nprivate\n", "the log changed")
        check(w.program == RUST or a.ok("status")["dirty_count"] == 0, "the log still counts as a change")


def private_log_kept(base):
    for w in worlds(base):
        a, b = w.two()
        b.write("analytics.jsonl", "only on b\n")
        b.ok("sync")
        a.write("analytics.jsonl", "from a\n")
        a.ok("sync", include_analytics=True)
        b.write("clipboard.json", items("b"))
        b.ok("sync")
        check(b.read("analytics.jsonl") == ("from a\n" if w.program == RUST else "only on b\n"), f"{w.program}: {b.read('analytics.jsonl')}")
        check(w.show("analytics.jsonl") == "from a\n", "b's log was pushed")


def no_identity(base):
    for w in worlds(base):
        a, b = w.two("[user]\nuseConfigOnly = true\n")
        a.write("themes/a.json", {})
        a.ok("sync")
        b.write("themes/b.json", {})
        b.fails("sync", "Please tell me who you are") if w.program == RUST else b.ok("sync")


def branch_changed(base):
    for w in worlds(base):
        a = w.first()
        a.ok("init")
        a.write("clipboard.json", items("a"))
        if w.program == RUST:
            a.fails("sync", "couldn't find remote ref other", branch="other")
            a.fails("force", "src refspec other does not match any", branch="other")
        else:
            a.ok("sync", branch="other")
            check(w.show("clipboard.json", "other") == a.read("clipboard.json") and w.show("clipboard.json") == "[]", "wrong branch")
            check(a.ok("status", branch="other")["ahead"] == 0, "not up to date")


def branch_names(base):
    for w in worlds(base):
        a, b = w.two()
        b.write("clipboard.json", items("b"))
        b.ok("sync")
        a.write("clipboard.json", items("a"))
        a.fails("sync")
        for bad in ["a b", "main:x", "", "*", "x..y"]:
            for op in "sync", "pull", "force", "init":
                a.run(op, branch=bad) if w.program == RUST else a.fails(op, "Not a branch name", branch=bad)
        check("text of b" in w.show("clipboard.json"), "the remote was overwritten")


def branch_vanished(base):
    for w in worlds(base):
        a = w.first()
        a.ok("init")
        git("--git-dir", w.remote, "update-ref", "-d", "refs/heads/main")
        a.write("clipboard.json", items("a"))
        if w.program == RUST:
            a.fails("sync", "couldn't find remote ref main")
        else:
            a.ok("sync")
            check(w.show("clipboard.json") == a.read("clipboard.json"), "not backed up")


def remote_vanished(base):
    for w in worlds(base):
        a = w.first()
        a.ok("init")
        w.remote.rename(base / f"{Path(w.program).name}-gone")
        a.write("clipboard.json", items("a"))
        before = a.files()
        for op in "sync", "pull", "force", "init":
            a.fails(op, "does not appear to be a git repository")
            check(a.files() == before, f"{op} changed files")
        (base / f"{Path(w.program).name}-gone").rename(w.remote)
        a.ok("sync")
        check(w.show("clipboard.json") == a.read("clipboard.json"), "not backed up")


def remote_runs_program(base):
    allowed = f"{ME}[protocol \"ext\"]\nallow = always\n"
    for w in worlds(base):
        a = w.first(allowed)
        mark = base / f"ran-{Path(w.program).name}"
        address = f"ext::touch {mark}"
        # Git's own rules refuse `ext::`, unless the user's settings allow it.
        why = a.fails("init", remote=address, env={"GIT_ALLOW_PROTOCOL": "file:ext"})
        check(mark.exists() == (w.program == RUST), f"{w.program}: {why}")
        for bad in ["--upload-pack=x", "-x", "fd::3", "a-b::c"]:
            why = a.fails("init", remote=bad)
            check(w.program == RUST or why == f"Not a remote address: {bad}", why)
        for fine in ["user@[::1]:x::y", "me@host::x", "ssh://[::1]/x", "/tmp/a::b"]:
            check("Not a remote address" not in a.fails("init", remote=fine), f"{fine} was refused")


def users_git_settings(base):
    hooks = base / "hooks"
    hooks.mkdir()
    for hook in "pre-commit", "commit-msg", "pre-push", "pre-rebase", "post-checkout":
        (hooks / hook).write_text(f"#!/bin/sh\ntouch {base}/ran-hook\nexit 1\n")
        (hooks / hook).chmod(0o755)
    template = base / "template/hooks"
    shutil.copytree(hooks, template)
    (base / "attributes").write_text("* text=auto eol=crlf\n")
    signing = "[gpg]\nprogram = /nowhere\n"
    cases = {
        "signing": f"{signing}[commit]\ngpgSign = true\n", "hooks": f"[core]\nhooksPath = {hooks}\n",
        "template": f"[init]\ntemplateDir = {template.parent}\n", "sha256": "[init]\ndefaultObjectFormat = sha256\n",
        "crlf": f"[core]\nautocrlf = true\nattributesFile = {base}/attributes\n", "untracked": "[status]\nshowUntrackedFiles = no\n",
        "others": "[pull]\nrebase = false\nff = only\n[push]\ndefault = nothing\n[fetch]\nprune = false\n[rebase]\nautoStash = true\n[merge]\nff = false\n[core]\nfsmonitor = true\n",
    }
    refused = []
    for name, settings in cases.items():
        for w in worlds(base / name):
            a = w.first(ME + settings)
            a.write("notes.txt", "one\ntwo\n")
            results = [a.run("init")]
            if not failed(results[0]):
                b = w.machine("b", ME, joined=True)
                b.write("themes/b.json", {"b": 1})
                b.write("notes.txt", "one\ntwo\nthree\n")
                b.ok("sync")
                a.write("themes/a.json", "{\n}\n")
                results += [a.run("status"), a.run("sync")]
            if w.program == RUST:
                if any(failed(r) for r in results) or a.read("notes.txt") != b.read("notes.txt") or results[1]["dirty_count"] == 0:
                    refused.append(name)
                (base / "ran-hook").unlink(missing_ok=True)
                continue
            check(not any(failed(r) for r in results), f"{name}: {results}")
            check(results[1]["dirty_count"] == 1, f"{name}: {results[1]}")
            check(a.read("notes.txt") == b.read("notes.txt") == w.show("notes.txt"), f"{name}: line ends changed")
            check(set(w.names()) == set(a.files()), f"{name}: {w.names()}")
            check(not (base / "ran-hook").exists(), f"{name}: a hook ran")
    print(f"  user settings that break the Rust version: {', '.join(refused)}")
    check({"signing", "hooks", "crlf", "untracked"} <= set(refused), f"the Rust version now copes with more than {refused}")


def private_files(base):
    for w in worlds(base):
        a, b = w.two()
        for m in a, b:
            for name in m.files():
                (m.root / name).chmod(0o600)
        b.write(SNIPPETS, items("one", "two", "three", "secret"))
        b.write("workspaces/new/snippets.json", items("new"))
        b.ok("sync")
        a.ok("pull")
        modes = {name: (a.root / name).stat().st_mode & 0o777 for name in a.files()}
        wide = [name for name, mode in modes.items() if mode != 0o600]
        check(bool(wide) == (w.program == RUST), f"{w.program}: {modes}")
        if w.program == BLOOD:
            check((a.root / "workspaces/new").stat().st_mode & 0o777 == 0o700, "a new folder can be read by others")
            check(a.repo.stat().st_mode & 0o777 == 0o700, "the repository can be read by others")


def ignored_file_in_the_way(base):
    for w in worlds(base):
        a, b = w.two()
        (b.home / "ignore").write_text("themes/\n")
        b.settings(f"{ME}[core]\nexcludesFile = {b.home}/ignore\n")
        b.write("themes/x.json", {"b": 1})
        b.write("clipboard.json", items("b"))
        a.write("themes/x.json", {"a": 1})
        a.write("themes/y.json", {"a": 1})
        a.ok("sync")
        b.ok("sync") if w.program == RUST else b.fails("sync", "git ignores it")
        check(b.load("themes/x.json") == ({"a": 1} if w.program == RUST else {"b": 1}), "the wrong side won")
        check((b.root / "themes/y.json").exists() == (w.program == RUST), "a refused sync changed files")


def damaged_backup(base):
    for w in worlds(base):
        a, b = w.two()
        b.write("config.json", "<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> x\n")
        b.write("themes/b.json", {})
        b.ok("sync")
        before = a.files()
        if w.program == RUST:
            a.ok("sync")
            check("<<<<" in a.read("config.json"), "the Rust version now looks at what it takes in")
        else:
            a.fails("sync", "config.json is damaged")
            check(a.files() == before, "a refused sync changed files")
            a.ok("force")


def lookalike_files(base):
    for w in worlds(base):
        a = w.first()
        a.write("themes/gone.json", {"x": 1})
        a.ok("init")
        b = w.machine("b", joined=True)
        for m in a, b:
            (m.root / "themes/gone.json").unlink()
            m.write(f"themes/{m.name}.json", {"x": 1})
        a.ok("sync")
        b.fails("sync", "Pull/rebase failed") if w.program == RUST else b.ok("sync")
        check(w.program == RUST or {"themes/a.json", "themes/b.json"} <= set(w.names()), f"{w.names()}")


def unfinished_rebase(base):
    a, b = worlds(base)[1].two()
    b.write("clipboard.json", items("b"))
    b.ok("sync")
    a.write("clipboard.json", items("a"))
    a.git("add", ".")
    a.git("commit", "-qm", "a")
    a.git("pull", "-q", "--rebase", "origin", "main", strict=False)
    before = a.read("clipboard.json")
    check("<<<<<<<" in before, "no conflict")
    for op in "sync", "pull", "force", "init":
        a.fails(op, "unfinished" if op != "init" else "Remote already")
    check(a.read("clipboard.json") == before, "changed")


SHIM = """#!/bin/sh
n=$(($(cat "$SHIM_COUNT") + 1))
echo $n > "$SHIM_COUNT"
if [ $n = "$SHIM_AT" ] && [ $SHIM_WHEN = before ]; then kill -9 $PPID; exit 1; fi
"$SHIM_GIT" "$@"
code=$?
if [ $n = "$SHIM_AT" ]; then kill -9 $PPID; fi
exit $code
"""


def shim(base):
    folder = base / "shim"
    folder.mkdir()
    (folder / "git").write_text(SHIM)
    (folder / "git").chmod(0o755)
    return folder


def killed_run(m, folder, op, at, when):
    count = m.home / "count"
    count.write_text("0")
    how = {"PATH": f"{folder}:{os.environ['PATH']}", "SHIM_COUNT": str(count), "SHIM_AT": str(at), "SHIM_WHEN": when, "SHIM_GIT": GIT}
    child = m.start(op, env=how)
    child.communicate(timeout=60)
    return child.returncode == -signal.SIGKILL


def a_minute_later(m):
    # A git that outlived the killed app is done by now.
    time.sleep(0.05)
    for lock in m.repo.rglob("*.lock"):
        os.utime(lock, (time.time() - 100,) * 2)


def killed_in_conflict(base):
    ours = worlds(base)[1]
    a, b = World(base / "rust-only", RUST).two()
    folder = shim(base)
    (folder / "git").write_text('#!/bin/sh\ncase "$*" in *"rebase --abort"*) kill -9 $PPID; exit 1 ;; esac\nexec "$SHIM_GIT" "$@"\n')
    b.write("config.json", {"b": 1})
    b.ok("sync")
    a.write("config.json", {"a": 1})
    child = a.start("sync", env={"PATH": f"{folder}:{os.environ['PATH']}", "SHIM_GIT": GIT})
    child.communicate()
    check(child.returncode == -signal.SIGKILL and "<<<<<<<" in a.read("config.json"), "the Rust version no longer leaves conflict markers")
    a.write("themes/after.json", {})
    a.fails("sync")
    check(not (a.root / "themes/after.json").exists(), "the Rust version no longer deletes what was saved after a crash")

    (folder / "git").write_text(SHIM)
    a, b = ours.two()
    b.write("config.json", {"b": 1})
    b.ok("sync")
    a.write("config.json", {"a": 1})
    before = a.files()
    at, points = 1, 0
    while killed_run(a, folder, "sync", at, "after"):
        check(a.files() == before, f"killed after git {at}: files changed")
        a_minute_later(a)
        at, points = at + 1, points + 1
    check(points > 10, f"only {points} places to stop at")
    a.fails("sync", "Pull/rebase failed")
    a.tidy()
    check(a.files() == before, "a conflict changed files")


def killed_anywhere(base):
    folder = shim(base)

    def one(job):
        when, first = job
        for at in range(first, 100, 4):
            w = World(base / f"{when}-{at}", BLOOD)
            a = w.first()
            a.write("themes/gone.json", {})
            a.ok("init")
            b = w.machine("b", joined=True)
            shutil.rmtree(b.root / "themes")
            b.write("config.json", b.load("config.json") | {"a": 100})
            b.write("workspaces/w/snippets.json", items("b"))
            b.write("themes/old.json", {})
            b.ok("sync")
            a.write(SNIPPETS, items("one", "two", "three", "mine"))
            if not killed_run(a, folder, "sync", at, when):
                return at
            a.sound()
            check("text of mine" in a.read(SNIPPETS), f"killed {when} git {at}: a snippet is gone")
            a.write("themes/after.json", {})
            a_minute_later(a)
            a.ok("sync")
            a.tidy()
            check(a.load("config.json")["a"] == 100 and a.load("workspaces/w/snippets.json") == items("b"), f"killed {when} git {at}: b's changes are gone")
            check({n: d.decode() for n, d in a.files().items()} == {n: w.show(n) for n in w.names()}, f"killed {when} git {at}: not all backed up")
            themes = {name for name in w.names() if name.startswith("themes/")}
            check(themes == {"themes/after.json", "themes/old.json"}, f"killed {when} git {at}: {themes}")
            check(a.ok("status")["dirty_count"] == 0, "not clean")
            shutil.rmtree(w.base)

    with ThreadPoolExecutor(4) as pool:
        reached = max(pool.map(one, [(when, first) for when in ("before", "after") for first in range(1, 5)]))
    check(reached > 12, f"only {reached} places to stop at")


def killed_while_placing(base):
    r = random.Random(1)
    a, b = World(base / "w", BLOOD).two()
    cut = 0
    for n in range(24):
        for i in range(60):
            b.write(f"workspaces/w{i}/snippets.json", items(f"{n}", *"abcdefgh") * 20)
        b.ok("sync")
        a.write("themes/mine.json", {"n": n})
        child = a.start("sync")
        first = a.root / "workspaces/w0/snippets.json"
        before = first.stat().st_ino if first.exists() else None
        while child.poll() is None and (first.stat().st_ino if first.exists() else None) == before:
            time.sleep(0.0005)
        time.sleep(r.random() * 0.03)
        child.kill()
        child.communicate()
        a.sound()
        new = sum((a.root / f"workspaces/w{i}/snippets.json").exists() and a.load(f"workspaces/w{i}/snippets.json")[0]["id"] == f"{n}" for i in range(60))
        cut += 0 < new < 60
        a_minute_later(a)
        a.ok("sync")
        a.tidy()
        check(all(a.load(f"workspaces/w{i}/snippets.json")[0]["id"] == f"{n}" for i in range(60)) and a.load("themes/mine.json") == {"n": n}, "lost")
        b.ok("sync")
        check(a.files() == b.files(), "the machines differ")
    check(cut >= 5, f"only {cut} runs were killed between two files")


def killed_setup(base):
    theirs = World(base / "rust", RUST).first()
    theirs.repo.mkdir()
    theirs.fails("init", "not a git repository")
    folder = shim(base)
    for when in "before", "after":
        for at in range(1, 100):
            w = World(base / f"{when}-{at}", BLOOD)
            a = w.first()
            if not killed_run(a, folder, "init", at, when):
                break
            a_minute_later(a)
            if failed(a.run("init")):
                check(w.names(), f"killed {when} git {at}: setup is stuck")
            a.ok("sync")
            check(set(w.names()) == set(a.files()), f"killed {when} git {at}: {w.names()}")
        check(at > 8, f"only {at} places to stop at")
    w = World(base / "half", BLOOD)
    a = w.first()
    a.repo.mkdir()
    check(a.ok("status")["initialized"] is False, "an empty folder counts as set up")
    a.ok("init")


def leftover_locks(base):
    for w in worlds(base):
        a = w.first()
        a.ok("init")
        a.write("clipboard.json", items("a"))
        locks = [a.repo / name for name in ["index.lock", "HEAD.lock", "refs/heads/main.lock", "refs/remotes/origin/main.lock"]]
        for lock in locks:
            lock.write_text("")
        a.fails("sync", "index.lock")
        a_minute_later(a)
        if w.program == RUST:
            a.fails("sync", "index.lock")
        else:
            a.ok("sync")
            a.tidy()


def clock_was_wrong(base):
    for w in worlds(base):
        a = w.first()
        a.ok("init")
        a.write("clipboard.json", items("a"))
        check(a.ok("due", last_synced_ms=int(time.time() * 1000) + 10**9) == (w.program == BLOOD), f"{w.program}")


def slow_remote(m, seconds):
    script = m.world.base / "slow"
    script.write_text(f'#!/bin/sh\necho started >> "{m.world.base}/slow-started"\nsleep {seconds} &\necho $! > "{m.world.base}/slow-child"\nwait\nexec "$@"\n')
    script.chmod(0o755)
    m.git("config", "remote.origin.uploadpack", f"{script} git-upload-pack")


def wait_for(path):
    end = time.monotonic() + 20
    while not path.exists():
        check(time.monotonic() < end, f"no {path.name}")
        time.sleep(0.01)


def saves_during_slow_network(base):
    a, _ = World(base / "w", BLOOD).two()
    slow_remote(a, 3)
    child = a.start("sync")
    wait_for(a.world.base / "slow-started")
    started = time.monotonic()
    a.ok("churn", count=1)
    took = time.monotonic() - started
    check(child.poll() is None and took < 1.5, f"a save took {took:.1f}s while the network was slow")
    check(a.finish(child, "sync") is None, "sync failed")
    check(a.files().keys() == set(a.world.names()) | {"analytics.jsonl"}, f"{a.world.names()}")
    check("mine 0" in a.world.show(SNIPPETS), "what was saved during the fetch waits for the next sync")


def hanging_network(base):
    a, _ = World(base / "w", BLOOD).two()
    slow_remote(a, 70)
    a.write("clipboard.json", items("a"))
    started = time.monotonic()
    a.fails("sync", "timed out after 30s")
    took = time.monotonic() - started
    pid = int((a.world.base / "slow-child").read_text())
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    check(30 <= took < 33 and (not state or state.startswith("Z")), f"took {took:.1f}s and left {state!r}")
    a.git("config", "--unset", "remote.origin.uploadpack")
    a.ok("sync")
    a.tidy()


ROUNDS = 500


def saves_during_syncs(base):
    a, b = World(base / "w", BLOOD).two()
    a.write("config.json", {"active_workspace": "p", "workspaces": [{"id": "p", "name": "P", "color": "c"}], "screenshot_dirs": ["1", "2", "3"], "github_repos": []})
    # So that the store has written every setting once, and b's change is not next to them.
    a.ok("churn", count=1)
    a.ok("sync")
    b.ok("sync")
    saving = a.start("churn", count=ROUNDS)
    n = met = 0
    while saving.poll() is None:
        n += 1
        a.sound()
        snippets = b.load(SNIPPETS)
        snippets[0]["text"] = f"from b {n}"
        b.write(SNIPPETS, snippets)
        config = b.load("config.json")
        config["workspaces"][0]["color"] = f"from b {n}"
        b.write("config.json", config)
        b.ok("sync")
        a.ok("sync")
        met += a.load(SNIPPETS)[0]["text"] == a.load("config.json")["workspaces"][0]["color"] == f"from b {n}"
    check(a.finish(saving, "churn") is None, "a save failed")
    check(met == n >= 5, f"{met} of {n} changes from b arrived")
    a.ok("sync")
    b.ok("sync")
    saved = [0, *range(ROUNDS)]
    for m in a, b:
        m.sound()
        check([x["name"] for x in m.load(SNIPPETS)[3:]] == [f"mine {i}" for i in saved], f"{m.name}: {len(m.load(SNIPPETS)) - 3} of {ROUNDS + 1} snippets")
        check(m.load("config.json")["github_repos"] == [f"mine/{i}" for i in saved], f"{m.name}: settings were lost")
        check([x["text"] for x in m.load("clipboard.json")] == [f"mine {i}" for i in range(ROUNDS - 1, ROUNDS - 201, -1)], f"{m.name}: clipboard entries were lost")
    check(len(a.read("analytics.jsonl").splitlines()) == ROUNDS + 1, "events were lost")


def what_is_pushed(base):
    everything = [
        "config.json", "config.json.corrupt", "clipboard.json", "recommender_state.json", "analytics.jsonl", "apps_cache.json", "icons/x.png",
        "instance.lock", "lock", "x.tmp", "workspaces/p/snippets.json", "workspaces/p/quicklinks.json", "workspaces/deleted/snippets.json", "themes/x.json", ".DS_Store",
    ]
    left_out = {"analytics.jsonl", "apps_cache.json", "icons/x.png", "x.tmp"}
    for analytics in False, True:
        for w in worlds(base / str(analytics)):
            a = w.machine("a")
            for name in everything:
                a.write(name, "{}")
            a.ok("init", include_analytics=analytics)
            want = {".gitignore", *everything} - left_out | ({"analytics.jsonl"} if analytics else set())
            check(set(w.names()) == want, f"{w.program}: {set(w.names()) ^ want}")


SPECIAL = [
    advice_after_full_remote, overwritten_remote, overwritten_then_put_back, force_push_with_changes, force_push_is_leased, pull_with_changes,
    lookalike_files, analytics_turned_off, private_log_kept, no_identity, branch_changed, branch_names, branch_vanished, remote_vanished, remote_runs_program,
    users_git_settings, private_files, ignored_file_in_the_way, damaged_backup, unfinished_rebase, killed_in_conflict,
    killed_anywhere, killed_while_placing, killed_setup, leftover_locks, clock_was_wrong, saves_during_slow_network, hanging_network,
    saves_during_syncs, what_is_pushed,
]


def special(case):
    base = WORK / case.__name__
    base.mkdir()
    try:
        case(base)
    except (Mismatch, OSError, LookupError, ValueError) as e:
        return f"{case.__name__}: {type(e).__name__} {e}"
    return None


with ThreadPoolExecutor(1) as alone, ThreadPoolExecutor(os.cpu_count()) as pool:
    waiting = alone.submit(special, hanging_network)
    wrong = [f for f in pool.map(sequence, range(SEEDS)) if f]
    print(f"sequences: {SEEDS}, results, data folders and remote history compared after every step; mismatches: {len(wrong)}", flush=True)
    failures = [f for f in pool.map(special, [c for c in SPECIAL if c != hanging_network]) if f] + [f for f in [waiting.result()] if f]
print(f"special cases: {len(SPECIAL)}, failed: {len(failures)}")
for f in (failures + wrong)[:10]:
    print(f[:3000])
if failures or wrong:
    print(f"kept: {WORK}")
    sys.exit(1)
shutil.rmtree(WORK)
