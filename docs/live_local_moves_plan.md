# Live play: moves played in the browser (plan, 2026-12-18)

Owner's goal (2026-12-18): every button click of a live game answers in 0.1-0.3 s. A move that needs data only the server has (a draw from the deck, a reveal, the other player's hidden cards) may wait for the server; everything else is played in the page at once, and the server gets it afterwards.

## 1. Where the time goes today (measured on dev, 2026-12-18)

| Part | Time |
|---|---|
| network round trip, this machine (Asia) to us-central1 | ~255 ms per request |
| server work of a move (`/actions`, Cloud Run's own log) | ~230 ms median (engine + views ~30 ms locally, the rest three keeper calls in a row) |
| `/preview` before every move | ~255 ms (5 ms of server work) |
| the page replays the move's log lines before the bar comes back (bar-pass.js) | **1 s per line**: 2-3 s for Animals, supporting a project; up to ~8 s when an effect or the end of a turn writes 8 lines |

Done already (changelog 173, commit a279d1b): one request per move (no `/preview`) and one keeper call per move. That makes the answer ~0.45 s instead of ~0.75 s; it cannot get below one network round trip.

## 2. The engine in the page

- **Pyodide** (CPython 3.13 compiled to WebAssembly) runs the engine unchanged: everything it imports is the standard library. Measured in headless Chromium (800 random moves of two Marine Worlds games): the page's part of a move (apply, the player's view, the next decision) **2.4 ms median, 9 ms p90, 33 ms max**; the whole server-side work (three views, the log, the boards between the lines) 11-25 ms. Loading: Pyodide 2.0 s (first visit; cached afterwards), the engine bundle 0.08 s to unpack + 0.74 s to import, about 0.7 MB zipped.
- Self-hosted under `web/py/` (Pyodide's files and `engine.zip`, built by `scripts/build_engine_bundle.py` from `src/ark_nova`: the engine, the data and the modules of the views and the log), never from a CDN. It runs in a Web Worker so the page never freezes, loaded when the play page opens; until it is ready, moves go to the server as today.
- One engine for both sides: the same Python code decides on the server and predicts in the page, so the two cannot disagree on the rules.

## 3. What the page may know: the seat's engine state

The server sends each seat, with every view, its **seat state**: the engine state (`GameState.to_dict()`) with everything the seat may not see replaced by placeholders:

- the other player's hand, endgame cards, initial offer and the cards under its cards; the main deck, the endgame deck, the discard pile and its fork order; the unused base projects; the draft pools the projection hides;
- `rng` and `seed` (a constant: no draw can be predicted, and none is tried);
- the checkpoint of the turn (`checkpoint.state`, used by Undo / Restart) is cleaned the same way.

The rule is the one of `live/projection.py` (`OWNER_COUNT`, `_mask`, `_project_draft`); a test plays random games and checks, after every move and for both seats, that every card key in the seat state is one the seat's view shows, that `rng` / `seed` are the constant, and that the seat state never carries more than the view.

## 4. A click

1. The page applies the move to its seat state in the worker: the next state, the seat's view, its decision, the log line (`bgalog`) and the questions of `_warnings`.
2. **Local** when the result does not depend on what the page does not know: the engine raised no error (a placeholder card makes the engine fail), `rng` did not move, no placeholder became visible to the seat, and the deck sizes did not change. Then the page shows the result at once (target ≤ 0.1 s), queues the move and sends it in the background.
3. **Server** otherwise (a draw, a reveal, Scavenging, a search through the deck, a move that gives the other player a decision): the move goes to the server as today and the page waits for its answer (~0.45 s).
4. The queue: one request in flight, `POST /api/games/{id}/actions/batch` with every move queued meanwhile (in order, each with its request id and the version it was played on). The server plays them one by one as today (each is checked and stored; the other player sees each move as it is stored) and answers with the seat's view and seat state after the last one.
5. The server's answer is the truth: when it differs from the page's prediction (it should not: same engine, same position), or a move is refused (stale, illegal), the page takes the server's view and seat state and says so in the bar. A move of the other player (pushed over the socket) also brings a new seat state.

## 5. Other parts

- **Your own move's lines** are not replayed in the bar any more: the bar is back at once, the lines are in the log. The other player's moves keep the step-through, but it stops as soon as the viewer has a decision.
- **Clocks**: the server still charges the time when a move reaches it; a queued move arrives up to one round trip late (a few hundred ms more on the clock). The page's clock keeps running between the answers.
- **Undo / Restart** are local too: the checkpoint is part of the seat state.
- **Off switch**: the gear menu row "Play moves in the page" (on by default) and a server flag; with either off the page works as today.

## 6. Steps

| Step | What | Status |
|---|---|---|
| L1 | the bundle (`live/bundle.py`, served as `/py/engine-<hash>.zip`), Pyodide self-hosted (`scripts/fetch_pyodide.py`, `/py/pyodide/`), the worker (`web/js/engine-worker.js`) | built |
| L2 | the seat state (`live/local.py` `seat_state`), sent with every seat view; the leak test | built |
| L3 | the local apply, the queue, `/actions/batch`, the reconciliation (`web/js/localplay.js`); the own lines without the step-through | built |
| L4 | measure on dev (target: ≤ 0.3 s per click, the server moves ~0.45 s); a scripted two-page game checks that both pages end with the server's views | dev 2026-12-18: a local move is on the board in 45-86 ms (median ~55); server moves ~0.4 s (confirm_turn, draft, initial discard), a move with a warning before it ~0.7 s (two requests) |

Built differently from the first draft: the off switch is the game menu's "⚡ Instant moves" (next to the alerts), not a gear row; Pyodide is not committed (pinned hashes, fetched at deploy).
