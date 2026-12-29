# Speed and memory

Measured on 28 and 29 December 2026 on an Apple M5 (Mac17,2) with 24 GB and macOS 26.6.2, while the Mac was in normal use.

## Results

| | This app | Tauri version |
|---|---|---|
| Processor time per key, all threads | 0.85 ms middle value, 1.25 ms at the slowest 5% | 8.2, 9.4 and 9.1 ms average in three runs |
| Work per key, middle value | 0.8 ms, drawing included | 1 to 2 ms, before drawing |
| Work per key, average | not recorded | 2.7 to 2.8 ms, before drawing |
| Work per key, slowest 5% start at | 1.3 ms, drawing included | 8 to 9 ms, before drawing |
| Finding and sorting only, 400 entries | 0.03 ms middle value, 0.07 ms at the slowest 5% | not separated |
| Opening the panel, middle value | 8 ms, 10 ms after a rest | not measured this way |
| Memory while hidden, just started | 56 MB | not measured |
| Memory while hidden, after use | 71 MB and 82 MB in two running copies | about 423 MB in 4 processes |
| App on disk | 6.6 MB | 16.4 MB |

"Slowest 5% start at" means that 95 of 100 keys were quicker.

## How

**This app.** `native/app/check.sh measure` drives the real app while it is hidden. It presses 320 keys, a mix of letters, deletes and arrows, and stops the clock when the finished frame is handed to macOS. The list was short: the apps of a test folder. `launcher.parity.main bench` times finding and sorting alone, over 400 entries and 18,800 typed letters, three times.

**Tauri version.** Its production page ran in a WebKit view that macOS treated as visible, placed outside the screen. The Rust side was replaced by fixed answers: the same 400 entries and five phrases as in the bench above. The clock stops when the list is right and laid out. Processor time is that of the web page's process, less the cost of measuring. 517 letters over three runs.

**Memory** is the footprint that macOS reports, added up over all processes.

## What this does not show

- How soon the result is on the screen. macOS adds its own delay to both apps, and that is longer than the work above. On the screen, the Tauri version needed 40 to 109 ms for 95 of 100 actions, depending on the action. This app has not had that test.
- An exact ratio. The lists and the mix of keys differ, and the Tauri numbers leave out its drawing, its Rust side and three of its four processes.
