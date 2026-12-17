# Custom game rulesets: plan and open questions

Status: plan; the first custom game mode, **Ark960** (item 7 for one ruleset: random placement bonuses on a known map), is built, see `engine/ark960.py` and the section at the end of this file. The rest is a plan only. The questions at the end of each item (and the list at the bottom) have to be answered before the design of that item is final.

The rulesets are any combination of:

1. forced upgrades of a specific action card for the 1st (2nd, 3rd, 4th) upgrade, configured before the game;
2. excluding sets of cards by icon before the game;
3. action cards that cannot be upgraded during the game;
4. custom cards added to the decks;
5. custom action card variants;
6. a custom map / map layout;
7. randomized placement bonuses on an existing map (constraints: no clump of 3 or more adjacent bonuses, ...).

(Randomized rock / water hexes were item 8 here; the owner dropped that plan on 2026-12-16.)

## Foundation (needed by everything)

Today the engine reads global, cached data (`data.cards_by_key()` is used in about 45 places, `board(map_id)` in about 28) and `GameConfig` carries no rules. The server is stateless, so a ruleset has to travel inside the state.

1. **`Ruleset`**: a JSON-serializable, validated block in `GameConfig`, with an id derived from a hash. Empty = the standard game. It extends the options of `game.new_game(options)` with a `rules: {...}` block.
2. **Catalog**: a per-ruleset view of the data (cards, boards, action variants), cached by ruleset id.
   - Recommended: `apply`, `legal_actions` and `start_game` set a context variable from `state.config.ruleset`; `data.cards_by_key()` and `board()` read it. No signature of the ~70 call sites changes, and everything defaults to the standard catalog.
   - Alternative: pass the state or the catalog explicitly everywhere. Cleaner, but a very large refactor.
3. **Safety net**: an empty ruleset must give byte-identical states and the differential test must stay at 0 problems. A linter checks every ruleset before the game starts (unknown icons, impossible combinations, a deck that is too small, forced and forbidden upgrades that contradict each other).
4. **Seeding**: every random step (layouts, variant picks) uses its own random stream derived from the seed, as `game._standard_action_cards` does, so the decks keep their order.

## Per item

### 1 and 3. Forced and disallowed upgrades

The cheapest items, and the same mechanism.

- `bonuses.upgradable(p)` is the single filter of every upgrade source (reputation track, conservation 2 choice, the "upgrade" bonuses, the map 11 worker). The harness, the UI texts and `_nothing_to_do` already go through it.
- `Ruleset.upgrades = {"forced": ["animals", null, "build"], "forbidden": ["cards"]}`. `forced` is indexed by "n-th upgrade of this player", null = free choice.
- `upgradable(p)` returns only the forced type for that index, minus the forbidden types. If nothing is left the effect is skipped, as it already is when nothing can be upgraded.
- The number of upgrades done so far is the count of level-2 cards.

Open questions:
- The reputation cap stays at 9 until the Cards action is upgraded (`bonuses.reputation_cap`). If Cards is forbidden the track stops at 9 for good. Is that intended, or should the cap lift another way?
- One forced list for both players, or one per seat?
- "Specific action card": the type (Animals, Build, ...) or a variant?

### 2. Exclude cards by icon

- It runs in `game.deck_cards(deck, mw)`, the single place that builds the three decks.
- A card matches by its tags (including the Marine Worlds variant tags and the rock / water requirement icons). Example: `exclude_icons: ["primate", "reptile"]`.
- The hard part is what depends on a removed icon: base, release and breeding projects, endgame cards that count the icon, sponsors that count it, category universities (the search finds nothing), Monkey Gang.

Open questions:
- Remove a card that has any excluded icon (recommended), or only cards with that icon as their main one?
- Drop the dependent projects, endgame cards and sponsors automatically, or list them by hand? A removed icon whose university tile is still on the board is a dead end.
- Which icons count: animal categories and continents only, or also science, rock and water?

### 4. Custom cards

- A card is a record in the schema of the data files (key, deck, tags, requirements, price, appeal, abilities). Animal abilities and sponsor "programs" are keyword compositions in `animal_abilities.py` and `card_programs.py`. A custom card can combine the existing effect primitives for free; a genuinely new effect needs engine code.
- Needed alongside: a key namespace (`A9xx` / `S9xx`) accepted by the BGA id pattern in `data/__init__.py`, validation, deck counts, card text and art for the viewer (`replay/view.card_catalog`).

Open questions:
- Data only (recombining existing effects), or also a plug-in point for new effect code?
- Can custom projects and endgame cards be added too?
- Where does the art come from, or does the viewer render a text-only card?

### 5. Custom action card variants

- Today the 20 variants (5 actions x variants 1-4) are `if card.variant == 3 and level >= 2:` branches spread over five modules, and `draft.py` hard-codes the pool of 20.
- Plan: first refactor the existing variants into a registry of small hooks (strength modifier, extra effect before / after the action, cost change). The differential test guards the refactor. Then a custom variant is a registry entry composed from those hooks; the draft pool and the card text become dynamic (`build5`, ...).
- The biggest item, and only safe after that refactor.

Open questions:
- Which kinds of custom variants do you have in mind? That decides which hooks to build.
- Level I and level II sides, like the existing ones?
- Is the draft pool the 20 plus the custom ones, or can a ruleset also remove standard variants?

### 6. Custom maps

- A map is the existing geometry schema (hexes with terrain, level-II flags, placement bonuses, notepad bonus slots, in `maps.json` format). A custom map goes into the ruleset, `board()` resolves it from the catalog, and `map_select.pool` can list it.
- Map abilities (tower, restaurants, ...) are code keyed by map id in `map_rules.py`. A custom map starts with no ability or uses one from a small registry. Everything else is data.
- A validator checks the grid (x + y odd, cell count, ...). The viewer has no background image for it, so it needs a plain hex rendering (the map editor already draws one: `web/map_editor/blank_map.png`).

Open questions:
- Does a custom map need its own ability, or are plain maps enough at first?
- Are the 7 notepad slots part of a custom map?
- Is the viewer rendering in scope? (`web/` now has the viewer modules in `web/js` for replay, fork, sandbox and live play, and the map editor `web/map_editor.html` + `web/js/map_editor.js`, which draws a blank 58-hex board and exports the `data_manual/maps_geometry/<id>.json` format. None of it knows about rulesets yet: that is what is left alone.)

### 7. Randomized bonuses

The same generator and the same override mechanism.

- A layout is generated from the seed and stored in the state as an override on top of the base map; `board()` is keyed by (map, layout id).
- Bonuses (7): reposition the existing bonuses, or draw new ones from a pool. Constraints are checkable by rejection sampling, e.g. no connected group of 3 bonus hexes. Map-bound bonuses (the kiosk hexes of maps 7 / 7a, the Worker and store hexes of map 11) probably stay fixed.
- Property tests: for every map and many seeds all constraints hold.

Open questions:
- When both players share a map (`random-mirrored`), the same layout for both? (Assumed yes, for fairness.)
- Bonuses: shuffle only the bonuses of the map, or draw from the full set of placement bonuses?
- Constraints besides "no clump of 3": a minimum distance to the border or between bonuses?
- Can a bonus sit on a rock or water hex?

## Order of work

1. Foundation (the empty ruleset changes nothing).
2. Upgrade rules (items 1 and 3).
3. Card exclusion (item 2).
4. Layout override and random bonuses (item 7).
5. Custom maps (item 6), on the same override.
6. Custom cards (item 4).
7. The variant registry refactor, then custom variants (item 5).

Each step ships with unit tests, and the differential stays at 0 problems.

## Built: Ark960 (a game mode, not yet a general ruleset)

The first custom mode is a game mode (`game_mode: "ark960"`, `engine/map_select.MODES`) rather than a `Ruleset` block: it needs one thing the plan describes under items 7 and 8, a layout generated from the seed and kept in the state, and nothing else of the foundation.

- **Layout**: `engine/ark960.py` generates it (an integer-only local search on `Rng`, so it is reproducible from the seed on any platform) from the rules in `data/ark960.json` and stores it as `PlayerState.bonus_layout` (a list of placement bonus entries; both players get the same one, the map is the same). `board.board_of(player)` replaces the plan's context variable: the call sites that had `board(p.map_id)` now ask the player, so no global state is needed. Rules that read the printed entries (the kiosk hexes of maps 7 / 7a) go through `board.placement_entries(player)`.
- **Answers to the open questions above for this mode**: mirrored maps get the same layout; the bonuses of the map are shuffled (the number and the kinds stay, no new ones are drawn); a bonus never sits on rock or water (`allowed_terrain`, as on every printed map), on an upgrade flag or on a feature of the map; the map-bound bonuses are not fixed (the kiosk hexes move with their bonuses). The constraints are the ones of `data/ark960.json` (columns, rows, adjacent pairs, border, next to rock / water; the limit on pairs with one hex between is off, `max_one_hex_apart_pairs: null`). The roster is the whole of 1-14, the "a" versions and T1; `rules_to_come` lists the maps that wait for rules of their own (3 / 3a and 7 / 7a: bonus rules; 8 / 8a: H hexes and 12: binder are in `map_special`) and `map_overrides` gives 3 / 3a, 8 / 8a and 2a provisional ones.
- **Tuning**: edit the numbers in `src/ark_nova/data/ark960.json` (`layout` for every map, `map_overrides` for one map) and run `python scripts/check_ark960.py [--set layout.max_one_hex_apart_pairs=4]`: it says for every map whether the game's search finds a layout, how often and how fast. `python scripts/solve_ark960.py` (OR-Tools) is the exact check: it finds a layout or proves there is none. The file is part of the rules fingerprint (`engine/version.py`): changing it after a release needs a new engine version.
- **The format of the mode** (all in the config file and the engine): after the map is drawn the starting hands and the endgame cards are dealt but kept face down: they, the base projects and the rewards of the conservation and reputation tracks are revealed only when the action card draft is over (`ark960.pre_draft`, hidden in `live/projection.py` and in the setup call of `live/service.py`; the page learns them from the first view that has them, `learnReveal` in `web/js/play.js`), both players study the map (`study` prompt, `study_ready` / `study_unready` actions: a player may take it back until the other one is ready too, the study is over when both are ready at the same time or when `study_seconds` have passed), then the action card draft (Marine Worlds), then the initial discard. The live service hides the map until both players have joined (`projection.hide_map`, the setup answer), starts the study countdown then (`study_started_at`), keeps it off the clocks, and ends it by its own clock when a page asks (`POST /api/games/{id}/study/expire`). The time control is the mode's (`time_control`: 10 min + 30 s).

## Questions to answer first

1. Context-variable catalog (recommended) or explicit passing?
2. Forced upgrade: the Cards reputation cap, one list or one per seat, action type or variant?
3. Exclusion: any icon or main icon, how to handle dependent cards, which icons count?
4. Custom cards: data only or new effect code, and which decks?
5. Custom variants: examples of what you want, and whether they have two levels.
6. Custom maps: do they need an ability and notepad slots, and is the viewer rendering in scope?
7. Randomization: mirrored layouts, bonus sources, extra constraints.

## Built: the ruleset block and the upgrade rules (items 1 and 3, 2026-12-17)

- `GameConfig.rules` (the option `rules` of `new_game`), normalized and checked by `engine/ruleset.py` (`normalize` is the linter: unknown flags, unknown cards, a card named twice, a card both forced and forbidden); the id is `ruleset_id` (R + a hash; '' for the standard game). The catalog of the foundation (item 2) is not needed yet: these flags read no card data.
- `upgrade_order` (a list of action cards: the n-th upgrade must go to the n-th card while the list is not done; the next card is the first of the list not upgraded yet, so a card already upgraded by other means counts) and `no_upgrade`. `bonuses.upgradable(p, rules)` is the single filter, `bonuses.resolve` refuses another card.
- Answers to the open questions: the Cards reputation cap keeps its printed rule (with Cards in `no_upgrade` reputation stays at 9 all game); one list for both players; the action card type, not a variant.
