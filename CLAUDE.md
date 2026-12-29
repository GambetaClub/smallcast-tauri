# CLAUDE.md

smallcast is a keyboard launcher for macOS, written in Blood. The app is in `native/`.

The old Tauri app is not in the repository any more, but the comparison harnesses still run its code. `native/old-app.sh` takes it from git, at a fixed commit, and puts it in `desktop/`, which git ignores. Each harness calls it first. Never install the old app, and never commit `desktop/`. The commit has to be in the clone; in a shallow one the script says how to fetch it. There is no CI and no release workflow, so run the checks below yourself.

Words are in `GLOSSARY.md`, decisions in `docs/adr/`. What the app can do is listed once, in `native/pkg/reports/help.blood`, which Show Help draws. Change it in the same commit as the feature. `README.md` is the public page. `PLAN.md` and `FEATURES_PLANNED.md` are about the old app.

## What lives where

| Folder | What it does |
|---|---|
| `native/app` | The program: window, drawing, workers, files. `mac/` is the Objective-C, `check/` the app check |
| `native/old-app.sh` | Brings back the old app's code for the harnesses |
| `native/pkg/launcher` | Lists, search, keys and actions, without a window |
| `native/pkg/rank` | Search order, sums, the model that learns |
| `native/pkg/store` | Every file in the data folder: format, lock, atomic write |
| `native/pkg/live` | Other programs: `fsearch`, `gh`, `docker`, `ps`, `git` |
| `native/pkg/backup` | The git backup |
| `native/pkg/preferences`, `forms`, `reports` | Preferences; the snippet and quicklink forms; help, stats and analytics |
| `native/pkg/look` | Colours and controls that those screens share |
| `native/pkg/shortcuts` | The two global shortcuts and their labels |
| `native/pkg/migrate` | The one copy of the old app's data, at the first start |
| `docs/readme` | `render.sh` draws the README pictures from the real app |

## Commands

Blood is pinned to 0.0.19 in `native/workspace.blood`. Do not upgrade it.

```sh
export PATH="$HOME/.blood/bin:$PATH"
cd native && blood check                                   # types, ownership and lints
native/app/check.sh                                        # the app check: the real app, hidden, on made-up data
PYTHON=/opt/homebrew/bin/python3 native/pkg/store/parity/run.sh
native/app/bundle.sh                                       # build, sign and verify native/app/build/smallcast.app
just install                                               # bundle.sh, then replace /Applications/smallcast.app
```

- `check.sh` needs the `scripts` folder of gambeterm-blood. Set `HIDDEN_KIT` if it is somewhere else.
- `backup`, `forms`, `launcher`, `live`, `migrate`, `preferences`, `rank`, `reports` and `store` each have a `parity/run.sh`. Run the one of each package you change.
- The harnesses of `backup`, `live`, `migrate` and `store` need Python 3.10 or newer in `PYTHON`; the `python3` of macOS is 3.9. All but `forms`, `preferences` and `reports` need cargo. `forms`, `launcher`, `preferences`, `rank` and `reports` need node.
- `just` may be missing. Then follow the `install` recipe in `justfile` by hand, in its order.

## Rules that are easy to break

- **One keeper owns the saved files.** Only `app/keeper.blood` writes snippets, settings, history and the search log. Send it a `Chore`. The copy of the old data runs before it starts, and the backup writes under the store's lock.
- **The main thread never waits.** Programs, the network and the disk go to a lane in `app/desk.blood`. Each kind of work has its own, so a hung `docker` holds up only its own lane.
- **Private data never reaches the backup.** A new private file goes into `PRIVATE` in `pkg/backup/private.blood`. Sensitive snippets are in `snippets.private.json`, never in `snippets.json`. See `docs/adr/0002-private-data-in-its-own-files.md`.
- **The search log gets no clipboard text and no snippet text.** It does hold what was typed and the names of what was run.
- **Labels of the global shortcuts come from `pkg/shortcuts`.** Do not write `⌘ Space` in app code.
- **The check never touches the user's things.** It has its own key chords, its own pasteboard, a made-up home, and stand-ins for `open`, `osascript`, `gh` and the rest. Keep `/usr/bin` out of its `PATH`.
- **The data folder is `~/Library/Application Support/smallcast-blood`.** The old app's `smallcast` folder is only read.
- **The bundle id is `com.smallcast.blood`, and the signature is ad hoc.** Changing the id loses the Accessibility permission and the login item. macOS may ask for Accessibility again after a rebuild.

## Installing

Claude may build and install without asking. Replace `/Applications/smallcast.app` only once the new bundle exists and verifies. Keep exactly one copy: delete `native/app/build/smallcast.app` afterwards. Then this must list only the one in `/Applications` (Spotlight does not list the app, so `mdfind` proves nothing). A path that is gone from the disk does not count:

```sh
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -dump | grep '^path:.*/smallcast\.app'
```

## Git

- Never push to `upstream` (`davidbroza/davidcast`, someone else's repo). Push only to `origin`, by name: `git push origin <branch>`.
- Commit messages never mention Claude Code as the tool.
