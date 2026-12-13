# Frontend architecture (audience: AI coding agents)

Scope: `web/` of the replay / fork / sandbox / live play viewer (`observation-tower.html`, `fork.html`, `reconstruction.html`, `play.html`; `end.html` shows the result of a finished live game; `drawing-board.html` + `js/map_editor.js` is a separate tool that imports the viewer's drawing modules). Other pages (`index`, `guide`, `planning`, `submit`, `import`) are independent and use mainly `style.css` (`submit.html` and `import.html` load `logstore.js` and store the uploaded log, `submit.html` also `progress.js`; `index` / `planning` call their own `/api/` endpoints; `planning.html` is a dev tool that needs `scripts/dev_server.py`; `import.html` is opened only by the browser extension).

## Hard constraints
- Static files served by FastAPI `StaticFiles` from `web/`. **No build step, no bundler, no npm.** JS is native ES modules (`<script type="module" src="/js/main.js">`).
- Visual output must stay as `changelog.md` (the change documentation) describes it; the default look is the Park Poster theme (section 19). Prefer behaviour-preserving moves.
- Backend (`src/`) is owned by someone else. If a frontend change needs a new API field, write "BACKEND NEEDED" in the matching section of `changelog.md`; do not edit `src/`.

## Page -> script wiring
`observation-tower.html`, `fork.html`, `reconstruction.html` load `/js/main.js` as a module; `observation-tower.html` sets no mode flag, `fork.html` sets `window.FORK_MODE = true` (inline script), `reconstruction.html` sets `FORK_MODE` and `SANDBOX_MODE` only when started with `?play=1` and a stored game; `play.html` sets `FORK_MODE` and `PLAY_MODE` once a game id is in the URL (`state.js` exports `PLAY`; PLAY implies FORK). `main.js` does not boot when `window.MAP_EDITOR` is set. `state.js` reads those flags once and exports them as `FORK` / `SANDBOX`. CSS: `/style.css` (site-wide) + `/css/replay.css` (viewer; ~930 lines, deliberately left as one file with later rules overriding earlier "round N" blocks - **do not reorder or merge rules**: an automated merge changed computed layout by 1-4 px) + `/css/table.css` (structure) + `/css/parkposter.css` (the default theme, loaded last; it restyles everything with `body.viewer ...` selectors, see changelog.md section 19; another theme replaces this one file).

## Scaling (changelog.md section 2)
Desktop (window >= 900 px) is laid out at a fixed design viewport of 1920x1080 and zoomed (`body.style.zoom`, `fitScale` in `layout.js`) to the window width. Consequences for every future edit: do not add width / height `@media` queries or raw `vh` / `vw` for desktop styles (use `--vh` / `--vw`); when JS mixes `getBoundingClientRect` / mouse coordinates (zoomed px) with `offsetWidth` / `clientWidth` / CSS px (layout px), divide by `S.scale`. Below 900 px the old responsive rules (`@media (max-width: 899px) and ...`) apply unscaled.

## Page structure (changelog.md sections 3-4)
`.layout` > `main` (move bar with the logo link `a.brand` (`web/brand/`, `scripts/build_logo.py`) at its left, shared area as a grid with equally high display and association elements (fitDisplay), zoos) + `aside.sidebar` (fixed on the right, starting under the top row; the Control | Log switch above the panes; a shaded wall and a dotted rail behind / beside it, changelog.md section 42). The move bar is sticky at the top of `main`: `.movepill` (step text / action bar) + `#hdrstats` (round and break pills); the row spans the full window width, over the sidebar (section 42). Structure CSS lives in `css/table.css`, the look in `css/parkposter.css` (loaded after `replay.css`; replay.css still holds the older component rules that the later files override). `sidebar.js` owns the tabs; `layout.js` owns scaling and the display fit (it accounts for the panels' border and padding).

Interfaces (API calls, URL parameters, browser storage keys): changelog.md section 0.1.

## Data flow
`main.js boot()` -> `load.js fetchReplay()` (API replay, uploaded log via `logstore.js`, fork start state, or sandbox game from `sessionStorage['sandboxGame']`) -> `S.replay` -> `render()` draws step `S.step` from scratch (full re-render, no virtual DOM). Fork/sandbox moves are POSTed with the state they apply to; the server keeps nothing.

## Modules (`web/js/`)
| file | role |
|---|---|
| `state.js` | `params`, `table`, `FORK`, `SANDBOX`, and the single mutable state object `S` (all fields documented there). Every former top-level `let` of the old `replay.js` is now `S.<samename>`. |
| `util.js` | `$`, `el`, `svg`, `title`, `section`, `seatColor`, `mix` |
| `icons.js` | icon/sprite lookup, action icons, worker icons, `pic`, `moneyTile` |
| `pov.js` | point of view (seat 0 / seat 1, never both at once; null only in live play), the board orientation (`S.orient`, `seatOrder()`: the spectated player left / above, chosen in the first-visit dialog `askSpectated()`), what is hidden, the eye toggles (`toggleEye`: opening one eye closes the other, remembered per table in localStorage; the sandbox, which counts as FORK, only reads the `pov` URL parameter), see changelog.md section 8.8 |
| `load.js` | `fetchReplay` |
| `cards.js` | card faces (images from `web/cards`, made by `scripts/build_cards.py`, see changelog 14), preview popup (the 745 x 1040 `web/cards_large` image, chosen by `largeOf`; every place that shows it uses `bindPreview`: mouse = rest 1 s, touch = long press 1 s), `zoneNew` (which cards are new in a zone; the arrival flash and the departure ghosts are switched off, see changelog 27, `.gone` stays empty and `ghost()` is unused), session-only drag-to-reorder of hand / endgame cards (`orderedKeys`, `dragRow`) Hand drag (`dragRow()`): pointer events with move / up listeners on `window` (not the card: capture is unreliable), pointer clamped near the hand, `body.card-dragging` keeps the hand raised. |
| `board.js` | hex maths, map cells, building sprites, `legalPlacement`, `zooBoard` |
| `association.js` | association board / strip, conservation bonus panel |
| `projects.js` | conservation project panel (BGA-like green strips from `web/project_strips`, see changelog 15) and markers |
| `action-bar.js` | the bar of a frame (replay: text / gate / decision; fork/sandbox: playable controls) |
| `fork.js` | fork mode: `initFork`, placement controls, `commitSteps`, `playFork`, `forkBar` |
| `shared.js` | table centre: card folders (zoo place names + numbers like BGA), display, reputation track, thresholds, conservation track |
| `pile.js` | discard / endgame deck popup |
| `side-panel.js` | the two player info boxes (`sidePanel`) and the round (stacked label + number) / break pills of the top bar (`headerStats`, into `#hdrstats`); no deck / discard counters |
| `dock.js` | hand / endgame-card dock: a fan of cards at the bottom left that rises on hover (CSS), per-player buttons; `S.handMode === 'tray'` draws the floating tray instead (`drawTray`, fold with `toggleDock` / key H, hint state in localStorage); `dockIntro` plays how the hand appears (fan: deal at the start of the game, rise and spread otherwise; tray: the starting hand drops in), the `handmode` / `settingsclosed` listeners handle the switch between the two (a raised fan while the settings are open); changelog 20-31 |
| `zoo.js` | one player's zoo |
| `log-labels.js` | move-list label icons and engine badge |
| `layout.js` | `fitScale` (page zoom), `fitDisplay`; registers the resize listener |
| `frames.js` | the frames of a replay step (step text, turn-end gate, decision), see changelog.md section 9 |
| `notips.js` | one rule that removes tooltips from pictures (images, SVG, project panel, image-only elements), see changelog.md section 7 |
| `sidebar.js` | Control / Log tabs, `followLog`, `fitSidebar` (measures the pane's scrollbar gutter; the sidebar content is a fixed 300 px wide, see changelog 42) |
| `playback.js` | autoplay, speed, timeline (shown or hidden by the settings pop-up, changelog.md 8.10), `go(step, frame)`, `stepBy`, move list |
| `settings.js` | settings pop-up (autoplay speed, timeline row on/off; localStorage `settings`), changelog.md 8.10 |
| `shortcuts.js` | keyboard shortcuts pop-up behind the ? button (`#extra`, replay page only) and the ? key; the `D` table must match the keydown handler in `main.js`; changelog.md 49 |
| `nosnake.js` | no-snake mode: `snakeSafe(url)` swaps the 11 snake cards to `<key>_ns` / `_sw` images; used by `cards.js` (small card + `largeOf`); changelog.md 50 |
| `sandbox.js` | sandbox lobby/setup tools |
| `logstore.js` | IndexedDB store for uploaded logs. Stays a CLASSIC script (global `LogStore`), loaded in `observation-tower.html` (before `main.js`) and in `submit.html`; `load.js` reads the global for `source=upload`. Do not convert it. |
| `main.js` | `render()` (redraws only the zones whose position changed, `S.lastBoard`, `reconcile`; changelog.md 13.2), `boot()` |
| `play.js` | live play (play.html; the lobby / create / join form is the inline script of `play.html`): sockets or polling, clocks, game menu, abandon proposals, turn alert, end of game (also for abandoned games; a render error is retried), polling stops when the game is over; state in `S.play`; changelog.md sections 13 and 13.3 |
| `cast.js` | the caster view of a tournament game on the play page (docs/casting_plan.md 7.4; state `S.cast`): a spectator whose account may cast the game gets the casting rows of the settings' Control tab (`#castSettings`, changelog 154; formerly the `#castbar` card in the Control pane (Caster mode -> passphrase -> `POST /api/cast/<id>/unlock`; the cast session in sessionStorage), then the caster socket (`/ws/<id>?cast=1`, the ticket as its first message, renewed every 8 min) or polling of `/api/cast/<id>/view`; each pushed `{seats}` state becomes a spectator push drawn from the chosen side (`merged`: that seat's view + the other player's own record), the two name buttons switch the side and redraw every step (`step.castSeats`); seats and casters get the `Casting now` line (`castersPushed`). The live cursor (7.5): a player's page of a tournament game (`S.play.tournament`, from `GET /api/games/<id>`) sends `{type: "cursor", x, y, t}` over the seat socket while `S.play.casters` is not empty (every 100 ms at most, layout units, target = `data-key` / `data-action-type` / `data-bid` under the cursor); the caster page draws `#castcursor` + label (text only) for the chosen side and outlines the target (`.casthl`); Hide / Show cursor in `localStorage` `cast.cursor`. The log is rebuilt for the chosen side (`rebuild`: seen caster states + `GET /api/cast/<id>/log`) at every side switch, reload and gap (changelog 155). |
| `bonusart.js` | the bonus pictures of the pentagons (5 / 8 conservation, 16 reputation, reputation track, 2 conservation): BGA's pictures in HD (`web/icons_hd`, placed by the generated `bonus_hd_data.js`, made by `scripts/build_bonus_hd.py`) on the vector pentagon, and the vector Multiplier; used by `bonusTile` (shared.js) and `ctrack.js`; changelog.md "Bonus pentagons in HD" |
| `results.js` | the results of a finished replay: the switch Final board | Results in the move bar at the last step, › / ‹ into and out of them (`stepBy` in playback.js), the statistics counted from the raw log (`countStats`), the score race and its enlarged view; changelog.md "Results of a finished replay" |
| `landing.js` | the start page (`web/index.html`, styles `css/landing.css`): the park map drawn in SVG, the five options with their pins, labels and tickets, the replay lookup and the live-game unlock, the account widget moved into the top right; not part of the viewer (no imports); changelog.md "Start page (park map)" |
| `endstats.js` | classic script: the statistics of a finished game (`end.html`, and the play page at the end) |
| `progress.js` | classic script: the progress circle of the loading box (`window.Progress`), loaded before `main.js` in `observation-tower.html` / `fork.html` |

Import graph is cyclic on purpose (e.g. `shared.js` <-> `sandbox.js`). That is safe because modules only use imported *functions* at call time, never at load time. Keep it that way: do not read imported bindings in top-level statements except `state.js` exports.

## Rules for editing
0. `changelog.md` is the change documentation for the agent that ports this frontend to the live site. It describes the final state only. Every frontend task must update it in the same turn: rewrite the section of the feature that changed (delete what became obsolete), or append a new section.
1. New mutable state -> add a field to `S` in `state.js` with a comment. Never create module-level `let` that other modules need.
2. One concern per module; add `// [module] ...` header line to new modules.
3. Only export what another module imports.
4. Never introduce a bundler, TypeScript, or a framework.
5. After any change, verify: load `/observation-tower?table=<id>#<step>`, `/fork.html?table=<id>&step=<n>&seed=1` and `/reconstruction`; zero console errors; compare against the previous version visually at 1600x900 and 700x900.


**Hand size:** `settings.js` owns `S.handScale` (0.5-2, default 1, saved in `localStorage.settings.hand`) and writes it as `--hs` on `body` (`applyHandScale()`); `parkposter.css` derives `--hk = 1.5 * --hs` and sizes the whole dock from it. Do not hard-code pixel sizes in the dock rules.
