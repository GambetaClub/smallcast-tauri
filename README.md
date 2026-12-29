<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.webp">
    <img src="docs/assets/banner-light.webp" alt="smallcast: one shortcut for apps, files, snippets and links. Beside it, the panel with the results for the word notes." width="100%">
  </picture>
</p>

<h1 align="center">smallcast</h1>

<p align="center">
  A keyboard launcher for macOS. Press <kbd>⌘</kbd> <kbd>Space</kbd>, type a few letters, press <kbd>↵</kbd>.
</p>

<p align="center">
  <a href="#the-numbers">The numbers</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#features">Features</a> ·
  <a href="#install">Install</a> ·
  <a href="#before-and-after">Before and after</a> ·
  <a href="#shortcuts">Shortcuts</a> ·
  <a href="#privacy-and-storage">Privacy</a> ·
  <a href="#credits">Credits</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-15%2B-3b3b3b?style=flat" alt="macOS 15 or later">
  <img src="https://img.shields.io/badge/written%20in-Blood-3b3b3b?style=flat" alt="Written in Blood">
  <img src="https://img.shields.io/badge/app%20size-6.6%20MB-3b3b3b?style=flat" alt="App size 6.6 MB">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/demo-dark.gif">
    <img src="docs/assets/demo-light.gif" alt="Typing notes finds an app, files, a quicklink and snippets. Going down to a snippet and pressing Return copies it." width="100%">
  </picture>
</p>

## The numbers

smallcast used to be a [Tauri](https://tauri.app) app. This is what changed when it was rewritten in Blood.

| | Before (Tauri) | After (Blood) | |
|---|---|---|---|
| Processor time per key | 8 to 9 ms | 0.85 ms | about 10 times less |
| Memory while hidden, after use | about 423 MB, 4 processes | 71 to 82 MB, 1 process | 5 to 6 times less |
| App on disk | 16.4 MB | 6.6 MB | 2.5 times smaller |
| Typing a letter: the final list is on the screen | 59 ms | 27 ms | about twice as fast |
| Typing a letter: something changes on the screen | 27 ms | 14 ms | about twice as fast |
| Opening the panel | 25 ms | 28 ms | not faster |

The goal was ten times faster, lighter and smaller. Only the processor time got there.

<sub>Measured on 28 and 29 December 2026 on one Mac: Apple M5 (Mac17,2), 24 GB, macOS 26.6.2. The times on the screen are middle values of 136 letters and 16 openings for each app, taken back to back. [All results, and how they were measured](docs/speed.md).</sub>

## How it works

1. Press <kbd>⌘</kbd> <kbd>Space</kbd> in any app. The panel opens on the display with the pointer.
2. Type. One search covers apps, commands, System Settings pages, snippets, quicklinks and files.
3. Press <kbd>↵</kbd>. The app opens, the snippet is pasted, the link opens in your browser. The panel hides.

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/files-dark.webp"><img src="docs/assets/files-light.webp" alt="Files found for the word plan, with small pictures of the images"></picture>
      <br><b>Files</b><br>Search your home folder, narrow it with <code>:png</code> or <code>:newest</code>, and drag a row into any app.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/snippets-dark.webp"><img src="docs/assets/snippets-light.webp" alt="A list of snippets with their keywords"></picture>
      <br><b>Snippets and quicklinks</b><br>Paste saved text at the cursor, or open a saved address that asks for its <code>{words}</code> first.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/clipboard-dark.webp"><img src="docs/assets/clipboard-light.webp" alt="The clipboard history with the age of each entry"></picture>
      <br><b>Clipboard history</b><br><kbd>⌘</kbd> <kbd>⇧</kbd> <kbd>V</kbd> lists the last 200 texts you copied, and <kbd>↵</kbd> pastes one again.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots-dark.webp"><img src="docs/assets/screenshots-light.webp" alt="A list of screenshots with a large preview of the selected one"></picture>
      <br><b>Screenshots</b><br>See the newest first with a preview, and press <kbd>↵</kbd> to copy the picture.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/agents-dark.webp"><img src="docs/assets/agents-light.webp" alt="Running Claude Code sessions with folder, branch, terminal and running time"></picture>
      <br><b>Claude Code agents</b><br>See each running session with its folder and branch, and press <kbd>↵</kbd> to bring its terminal forward.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/pulls-dark.webp"><img src="docs/assets/pulls-light.webp" alt="Open pull requests of two repositories"></picture>
      <br><b>GitHub</b><br>List open pull requests and search issues in the repositories you choose, or see what is assigned to you.
    </td>
  </tr>
</table>

**Also built in:** sums (`1280 * 0.75`), Vite servers, shells and logs of Docker containers, Claude Code skills, system stats, lock, sleep, restart and empty trash, ranking that learns from your use (off by default), import from Raycast, backup to a git repository, start at login.

## Install

There is no download yet, so you build it. You need a Mac with Apple silicon, macOS 15 or later, the Xcode command line tools, and [Blood](https://github.com/anomalyco/blood). This repository uses Blood 0.0.19.

```sh
git clone https://github.com/GambetaClub/smallcast.git
cd smallcast
just install
open /Applications/smallcast.app
```

`just install` also replaces an earlier smallcast. Without [`just`](https://just.systems), quit and delete the earlier app first, then use these two lines in place of `just install`:

```sh
native/app/bundle.sh
mv native/app/build/smallcast.app /Applications/
```

- **Shortcut.** Spotlight uses <kbd>⌘</kbd> <kbd>Space</kbd> too. Turn it off in System Settings → Keyboard → Keyboard Shortcuts → Spotlight.
- **Accessibility.** Allow smallcast in System Settings → Privacy & Security → Accessibility, so it can paste for you and lock the screen. Without it, snippets still land on the clipboard. macOS may ask again after each rebuild, because the app is signed ad hoc, without a developer certificate.
- **File search** needs [fsearch](https://github.com/noahdunnagan/fsearch) at `~/.local/bin/fsearch`. **GitHub** needs the [`gh`](https://cli.github.com) command, signed in.

If you used the Tauri version, the first start copies your snippets, links and settings, and leaves the old folder as it is.

## Before and after

Until December 2026 smallcast was a [Tauri](https://tauri.app) app: a web page in a window, with a Rust program behind it. It is now one native program written in Blood, with the same panel, shortcuts and data. [The numbers](#the-numbers) are at the top.

**Stack**

| | Before | After |
|---|---|---|
| Languages | Rust, TypeScript, CSS | Blood, and about 500 lines of Objective-C for macOS |
| Window and drawing | React 19 in a WebKit web view | Blood's `ui` package, with no web view |
| Between screen and system | Messages from the web page to Rust | Direct calls in one program, with slow work on background workers |
| Search and ranking | Fuse.js and TypeScript | Blood, with the same order of results |
| Packages from others | 631 entries in `Cargo.lock` and 182 in `pnpm-lock.yaml`, build tools included | None besides the ones that come with Blood |
| Build | Vite, pnpm, Cargo and the Tauri command | `blood build`, called by one script |
| Own code | about 15,700 lines | about 13,900 lines |

**What we did**

1. Rebuilt the app in parts: storage, search, live lists, backup, screens, then the window.
2. Ran each part next to the old code on the same input until the results matched, for example 600 series of file changes and 200 series of backups with no difference.
3. Drove the finished app through its screens while hidden: 689 checks, 0 failed.
4. Made the first start copy the old data once, and only read the old folder.
5. Kept clipboard text, sensitive snippets and the learned ranking out of the git backup. The old app included them.
6. Measured both apps, then removed the old one from this repository.

**Left behind:** custom theme files and the update check. [Why Blood, and what was rejected](docs/adr/0001-rewrite-in-blood-beside-the-tauri-app.md).

## Shortcuts

| Keys | What they do |
|---|---|
| <kbd>⌘</kbd> <kbd>Space</kbd> | Open or hide the panel, in any app |
| <kbd>⌘</kbd> <kbd>⇧</kbd> <kbd>V</kbd> | Open the clipboard history, in any app |
| <kbd>↑</kbd> <kbd>↓</kbd> | Move through the list |
| <kbd>↵</kbd> | Run the selected row |
| <kbd>esc</kbd> | Close |

<details>
<summary>All shortcuts</summary>

| Keys | What they do |
|---|---|
| <kbd>⌃N</kbd> <kbd>⌃P</kbd> or <kbd>⌃J</kbd> <kbd>⌃K</kbd> | Move down and up |
| <kbd>⌃U</kbd> | Empty the search field |
| <kbd>⌘N</kbd> | New snippet, starting with the text on the clipboard |
| <kbd>⌘E</kbd> | Edit the selected snippet or quicklink |
| <kbd>⌘⌫</kbd> twice | Delete the selected snippet or quicklink, with the search field empty |
| <kbd>⌘⌫</kbd> | Remove a clipboard entry, with the search field empty |
| <kbd>⌘,</kbd> | Preferences |
| <kbd>⌘+</kbd> <kbd>⌘-</kbd> <kbd>⌘0</kbd> | Larger, smaller, normal size |
| <kbd>⌘C</kbd> | Copy the path of a file or skill |
| <kbd>⌘⇧C</kbd> | Copy the picture itself, or the text of a skill |
| <kbd>⌘↵</kbd> | Open the file |
| <kbd>⌘R</kbd> | Show the file in Finder |
| <kbd>/</kbd> as the first letter | Search folders only |
| <kbd>:png</kbd> <kbd>:img</kbd> <kbd>:newest</kbd> | Only that file type, only images, newest first |

</details>

## Privacy and storage

Everything is in `~/Library/Application Support/smallcast-blood`, in plain files that only your user account can read:

- `workspaces/default/snippets.json` and `quicklinks.json`, `config.json`, `recents.json`, `zoom.json`.
- `snippets.private.json`, next to `snippets.json`, has the snippets you mark sensitive. They are hidden on screen, but not encrypted on disk.
- `clipboard.json` has the last 200 texts you copied. Texts over 50,000 bytes and copies that a password manager marks as secret are not kept.
- `analytics.jsonl` is the search log. It can hold what you typed in the search field, and it holds the names of what you ran, snippets included. smallcast writes no clipboard text to it, but lines copied from the Tauri version can have some. Show Analytics reads it and can delete it.
- `recommender_state.json` exists only if you turn on the ranking that learns.

smallcast has no telemetry and no update check. It uses the network in two cases:

- **GitHub.** When you open a GitHub list or search issues, it runs `gh` with the login you already have.
- **Git backup.** Only if you set it up, it pushes this folder to the repository you name. Use a private one. Clipboard history, snippets marked sensitive and the learned ranking are never backed up. The search log, with what you typed, is backed up only if you include it.

## Credits

smallcast is a fork of **[davidcast](https://github.com/davidbroza/davidcast)** by **[David Broza](https://github.com/davidbroza)**. The idea, the panel, the store, the ranking, the clipboard history, the agents, Docker and Vite lists, analytics and backup all come from David's app. This fork trims it, changes the file search and rewrites the app in Blood. If you want themes, workspaces, window management or automatic updates, use the original.

File search is [fsearch](https://github.com/noahdunnagan/fsearch) by Noah Dunnagan. Icons are adapted from [Lucide](https://lucide.dev), and the brand marks come from [Simple Icons](https://simpleicons.org).

The upstream repository has no license file, so this one has none either. All original code is © David Broza.
