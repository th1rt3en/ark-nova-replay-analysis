// [module] Shared viewer state: URL params, the FORK / SANDBOX mode flags and the mutable state object `S` (all former top-level `let`s of the old replay.js).
export const params = new URLSearchParams(location.search);
export const table = params.get('table');

// Fork mode (fork.html): the same viewer on a position taken from a replay, played on for both seats. The server keeps nothing: every step carries its engine state,
// every move is posted with the state it applies to.
export const FORK = !!window.FORK_MODE;
export const PLAY = !!window.PLAY_MODE;                                         // play.html: a live game (fork mode: the bar is the way to play; the steps are the states the server pushes)
export const MINIGAME = !!window.MINIGAME_MODE;                                 // arcade/<key>.html: one redacted position of a finished game, no stepping, no point of view switch (js/minigames/)
export const SHOW_ELO = false;                                                // the Elo pills (player box, zoo tab) are switched off for now: set to true to show them again
export const SANDBOX = !!window.SANDBOX_MODE;                                   // reconstruction.html: one player alone, everything on the table can be changed (fork mode + sandbox.js, sandbox-edit.js)
// Mutable viewer state shared by the modules: `S.replay` (the loaded replay package), `S.step` (the index of the step on show), `S.pov` and the fork / sandbox
// bits. Everything here used to be a `let` inside the one big function of the old replay.js.
export const S = {
  forkInfo: null,
  forkAt: 0,         // a fork: the index of its first step (the position it was forked at). The steps before it are the game it was forked from, shown read-only (the history the server sends)
  minigame: null,    // a mini game page sets {decorate(row, 'seat:kind')}: dock.js calls it for every row of cards it draws (js/minigames/daily_hand.js)
  lastBoard: null,   // replay: {st, pov} the boards on show were drawn from (render() skips redrawing identical boards)
  animalEnc: null,   // {card, x, y}: the enclosure clicked for the animal that is selected (not yet confirmed)
  // live play (play.js): the game id, the seat token and seat, the last version pushed, the socket / poll, the status, the abandon proposal, the clocks and the map picked but not confirmed
  play: { id: null, token: null, seat: null, version: -1, socket: null, poll: null, status: 'playing', backoff: 1000, leaving: false, abandon: { proposal: null, cooldown: {}, skew: 0 }, stop: { request: null, halted: false, idle_ms: 120000, skew: 0 }, concedeMin: 40,
          clock: null, clockSkew: 0, mapPick: null, endShown: false, study: null, studySkew: 0, studyAsked: false, started: true,
          casters: [], watch: [false, false], tournament: false },     // casters: the names of the casters in the caster view now, watch: the seats whose cursor a caster follows (a tournament game: pushed to the seats and the casters, cast.js)
  cast: { can: false, on: false, session: null, pov: 0, socket: null, refresh: null, latest: null },     // the caster view of a tournament game (cast.js): can = the account may unlock it; on = unlocked; session = the cast session token (sessionStorage); pov = the seat whose view is the base; latest = the newest pushed caster message
  forkBusy: false,
  wantHash: null,    // replay: {hash, step} a move typed into the address while only the quick view (the draft and the first moves) was there; the full replay goes to it if the viewer is still on `step`
  // Placing a building in a fork: { seat, type, extra, x, y, rot } - the piece is chosen in the move panel, a click on a hex of the zoo sets its anchor, the two buttons round
  // the building turn it, green / red tells whether that placement is legal, the check mark places it. null while no building is being placed.
  placement: null,
  preview: null,              // the building preview (right click on a sponsor building card of a hand): see bpreview.js; always null in a replay step that is not the one it was started on
  encBorders: false,          // the setting "Show enclosure borders" (Board tab, settings.js)
  workerStrip: false,         // the setting "Show workers on association board" (Board tab, settings.js; workerstrip.js)
  winterTheme: false,         // the setting "Winter theme" (Board tab, settings.js): BGA's winter skin; sets <html data-theme="winter">, the art follows step by step
  previewBuilding: true,      // the setting "Building preview" (Cards tab, settings.js)
  replay: null,
  step: 0,
  phase: 0,   // replay: the frame of the step on show (index into framesOf(step): text, gate, decision - see frames.js)
  // ---- point of view: null = everything is visible (god mode), 0 / 1 = what the player of that seat sees ------------------------------------------------------
  // Only the information of the other player is hidden: the cards of the hand and the endgame cards (shown as card backs), what was pouched or stored face down, the draw
  // pile and the endgame deck (counts only), the action card draft choices of the other player, and the words of the move list that name such cards.
  pov: null,
  // A card that was not in its zone (hand, endgame cards, animals, sponsors, display, projects...) at the previous render is `isNew` (class `card-new`: a green border
  // that fades like the changed numbers of the player tracker, --flash-duration; switched off in parkposter.css for now, changelog 27). `zoneNew(zone, keys)` returns the test for each card of the zone;
  // its `.gone` (the cards that left, drawn as red fading "ghosts") is not filled at the moment.
  prevZones: {},
  curZones: {},
  prevZoneData: {},
  curZoneData: {},   // (the Data ones keep the objects of the zones that need them to draw a ghost)
  iconSizes: {},   // web/icons/icons.json: id -> [width, height]
  // the money icon is a square picture: clip it to a rounded square and outline it in white, like BGA (no square grey corners sticking out of the border)
  clipCount: 0,
  sprites: {},   // web/enclosures/sprites.json: id -> {image, anchor: [x, y] of the anchor hex in the image, size}
  forkClaimed: new Set(),
  forkMenu: null,
  tradeMode: false,
  takeOpen: null,                                                           // the break's income bar: the card take (Science Lab, the map's Snapping, map T1's card) whose choice is open (its effect index; action-bar.js `incomeBar`); a display card is then selected and confirmed
  incomeMenu: false,                                                        // the break: the All income button's list is open (action-bar.js `allIncomeButton`)
  notPlayed: false,                                                         // the last move the page tried was not played: declined in a warning, or an error (action-bar.js `moveCame`)
  incomeAllRun: false,                                                      // the All income button is taking the money incomes one by one
  pickOpen: null,                                        // the Digging effect (its index) whose card choice is open: it opens when the player clicks the Digging button
  snapMode: null,                                        // Sponsors variant 4: null | 'discard' (choose the sponsor to discard) | 'snap' (choose the sponsor of the display); level II after the break: 'mk_discard' (the card to discard) | 'mk_play' (the sponsor to play)
  snapCard: null,
  forkError: '',
  forkDockStep: -1,   // fork: the legal actions the controls of the bar stand for / the choices of a button with several / the last error
  thresholdMode: null,   // fork: the upgrade / worker choice the viewer opened ({index, stage: 'choose' | 'upgrade'})
  marketMode: null,
  snapPick: null,      // fork / sandbox / live: the step on which Snap opened the pick of the Cards action (action-bar.js `takeBar`)
  sponsorPick: null,   // fork / sandbox / live: the step on which Play a sponsor opened the pick of the Sponsors action (action-bar.js `sponsorsBar`)
  unstoreMode: null,   // fork / sandbox / live, map 11 (Caves): the seat whose unstore view is open (the one icon button at the right end of the move bar was clicked): stored cards are picked, then Confirm / Cancel
  harborMode: null,    // fork / sandbox / live: the seat whose Commercial Harbor sale is open ("Sell 1 card for 3" was clicked): a hand card is picked, then Confirm Sell
  autoMarket: null,
  tokenUsed: null,          // fork.js: {step, token} of the token button just clicked (sandbox / live steps do not carry their move)
  choiceAuto: null,         // fork.js: the step made by a notepad token: its Marketing / map choice opens by itself, no Cancel back to the effects, Undo / Restart instead
  autoOne: -1,        // fork / live game: the step whose sole decision button was clicked by itself (action-bar.js `tickSole`): once per step
  autoHold: -1,       // fork / live game: the step where placement bonuses without a choice do NOT resolve by themselves (taken back / the player declined the warning)
  autoOpened: null,   // gameplay modes: {step} of a view the page opened by itself (lone-button rule, a bonus it clicked): no Cancel there (fork.js `dropAutoCancel`)
  autoChain: false,   // fork / live game: a placement bonus was just resolved by itself (the worker that follows it is resolved too)
  autoOpen: null,     // fork / live game: {from, type, map}: one of several placement bonuses was clicked, its effect's view opens by itself (action-bar.js `autoOpenBonus`)
  autoBack: null,     // fork / live game: {step, from}: that view's Cancel goes back to the bonus list (`autoCancel`)
  autoReveal: null,   // fork / live game: {step, index}: the reveal of a Scuba Dive chosen on the Marine Research Expedition is played by itself on that step   // fork / live game: the step at which the Marketing choice opens by itself (the marketing bonus was taken with the Marketing button)
  autoPlace: false,       // fork: the building bonus that was just clicked starts its placement by itself (set by the bonus button, used by fork.js `startAutoPlace`)
  animalsMode: null,      // fork: 'two' once the player chose "Play 2 animals" with Ignore Animals (the choice is not asked again in the step)
  bpick: null,            // fork: the map choice that is open ({kind: cut_down | enlarge | reposition | move_in | archaeologist, index, sel, opt}), opened by the effect's button
  lbClosed: null,     // fork / live game: '<step>:<index>' of the shown effect whose lightbox was closed with Cancel (Assertion): its button opens it again
  soleRun: null,      // fork / live game: the run a move played by itself (action-bar.js `tickSole`) joins, { len: the step count before it, group }
  assertOpen: null,       // fork: the Assertion effect (its index) whose base projects are shown, opened by its button
  slot1Mode: null,        // fork: the Clever effect (its index) whose action card the viewer is choosing
  multiplierMode: null,   // fork: the Multiplier effect (its index) whose action card the viewer is choosing
  assocSpecies: null,   // fork: the Marketing effect the viewer opened (its index) / the generic university whose species is being chosen
  slotPick: null,    // fork / sandbox / live play: the slot choice of a conservation project, {key, slots, pick}: its free slots on the project's strip can be clicked (projects.js `slotTargets`)
  assocMode: null,   // fork: 'partner' | 'university' once the viewer clicked that task of the Association action
  assocLast: null,   // fork / sandbox / live play: {at, mode, species}: the step a university / partner zoo / project task of the Association made, the list it was taken from (`mode`) and the species choice that was open (null: none): Cancel and Undo there reopen it (action-bar.js `assocBack`)
  assocPending: null,   // the same, from the moment the move is sent until its step is pushed (fork.js `commitSteps`, play.js `pushLive`)
  dockHold: -1,       // fork: the step whose grown hand (not the chooser's) the dock holds open while the card arrives (dock.js autoSeat, fork.js)
  dockHandStep: -1,   // fork: the last step whose changed hand the dock was pointed at
  forkSpend: 0,
  keepSpend: 0,      // fork, map T1: the X tokens selected for the action's strength survive the discard step (set by `t1Bar`'s Confirm, read by playback.js on the step change)
  t1Mode: false,     // fork / sandbox / live, map T1: the pick of the hand card for the discard (+1 strength) is open (`t1Button`, action-bar.js)
  skipMode: false,   // fork: the X tokens the viewer spends on the chosen action card / puts a card back instead of acting
  iconNames: {},   // web/icons/names.json: BGA icon name -> icon id
  // number changes in the tracker flash green (up) or red (down); the length is --flash-duration in replay.css
  lastNums: {},
  // The hands and the endgame cards of both players are not part of the zoos: they sit in a floating dock at the bottom left corner of the screen. A round button
  // for each (hand: r4c7, endgame cards: r4c11, ringed in the colour of the player) opens that player's cards above the dock; the same button closes them.
  dockSel: null,
  dockHidden: false,   // the panel is folded away (the selection stays)
  dockActive: null,    // fork: the seat whose turn it was at the last render (the hand of the seat whose turn starts opens by itself, dock.js `autoSeat`)
  // Scaled desktop mode (see fitScale in layout.js): the page is laid out at DESIGN_W px and zoomed by `scale` to fill the window. scale = 1 / scaled = false on phones.
  scale: 1,
  scaled: false,
  // ---- autoplay: one step a second at 1x ------------------------------------------------------------------------
  sbTab: 'control',   // sidebar tab: 'control' | 'log' (log below the info boxes: the part of the control pane on show, sidebar.js)
  logPos: 'tab',      // setting "Log": 'tab' (a tab of its own) | 'below' (under the info boxes; sidebar.js `placeLog`)
  logOrder: { tab: 'oldest', below: 'newest' },      // setting "Log order", one per place of the log: 'oldest' | 'newest' (the move listed first; sidebar.js `logNewest`)
  results: false,     // replay: the results of the finished game are on show instead of the boards (› on the last step, the switch in the move bar; results.js)
  postStats: null,    // replay: the statistics counted from the raw log once the last step is reached (results.js `loadStats`): {loading} | {error} | {players, first, ender, conceded}
  timer: null,
  speed: 1,
  animationSpeed: 1,                                    // saved animation multiplier (.25/.5/.75/1/1.25/1.5/1.75/2), independent of autoplay; 1x is half the original pace
  animations: 'all',                                    // 'all' | 'standard' (no thematic animations: sunbathing, pouching, gliding, targeted draw play like a plain draw / discard) | 'none' (nothing moves), settings.js / card-motion.js
  backStep: false,                                      // one step back by the arrow key / Previous button (set around the `go` of `stepBy`, read by animal-sounds.js `stepSounds`: the step sound of the step that is taken back)
  cardMotionForward: false,                             // one forward navigation, consumed by card-motion after rendering (seeking stays instant)
  handScale: 1,                                          // size of the cards in the hand, 0.5 ... 2 (settings pop-up, settings.js; --hs on body)
  s274: 'victory',                                       // 'victory' | 'mascot': the sponsor S274 under its BGA name Victory Column (default) or as the Mascot Statue, see cards.js `info` / settings.js
  vcSeason: null,                                       // the Emu Cup winner on the Victory Column: a season number, or null = the newest winner (the default), see winner-picker.js / cards.js `victoryOf`
  animalSounds: false,
  animalFor: 'all',                                      // the setting "Calls for" (Sound tab, More): 'all' players or 'me' (the followed / own seat only)
  animalVolume: 0.5,                                     // the setting "Animal volume" (on top of Volume): 0-1, default 0.5 (= the level the calls had before)
  shoebillKey: true,                                     // the setting "Ctrl + S" (Sound tab, More): Ctrl + S plays the Shoebill's call; on by default
  snakeSounds: true,                                     // the setting "Snake sounds" (Sound tab, under Animal sounds): the calls of the snake animals; on by default
  music: 'off',                                          // the setting "Ambience" (Sound tab): 'off' or a soundscape of ambience.js AMBIENCE
  musicVolume: 0.5,                                      // the setting "Ambience volume" (on top of Volume): 0-1, default 0.5
  soundVolume: 0.5,                                      // the volume of all sounds (setting "Volume", Sound tab): 0-1, default 0.5
  volBack: 0.5,                                         // the volume the M key brings back after muting (settings.js `toggleMute`, saved with the settings)
  stepSound: true,                                       // the setting "Animation sounds" (step-sound.js), on by default (animal sounds, "animalSounds" above, are off by default)
  noSnake: 'show',                                       // 'show' | 'hide' | 'worm': the cards with a snake photo, see nosnake.js / settings.js
  handMode: 'tray',                                      // how the hand is shown: 'fan' (at the screen edge) or 'tray' (floating container), see settings.js
  zooLayout: 'side',                                     // the zoo boards: 'side' (side by side), 'tabs' (one, with arrows) or 'stack' (one above the other); settings.js, replay only
  playedMode: 'drawer',                                  // where the played cards are shown: 'below' (under the map), 'tray' (a button in the hand dock), 'drawer' (a chip on the top edge + a sheet pulled out over the map, narrow or expanded: `drawerFull`); settings.js, zoo.js
  drawerFull: {},                                        // 'drawer': seat -> true while that board's drawer is expanded over its whole map (missing / false = narrow beside the map); every board has its own size (kept in the settings)
  drawerAnim: null,                                      // 'drawer': { seat, t, kind? } of the drawer that was just opened (it slides in once) or, with kind 'resize', of a size switch (only the drawer of that seat wipes to the new size)
  drawerSeats: {},                                       // 'drawer': seat -> true while that board's sheet is open
  zooTab: null,                                          // 'tabs': the seat on show (null = the first of seatOrder())
  applyDiscounts: true,        // animals show their price after the partner zoo / Expert discounts (price.js; settings pop-up, Cards tab)
  endgameLive: true,           // the live count of the endgame points (violet +X under the appeal and conservation tiles, side-panel.js; settings pop-up, settings.js)
  keOrder: [0, 1, 2, 3, 4, 5, 6, 7, 8],  // the Key events graph of the results (results.js keView): the order of the nine event types (upgrades, workers, Association, placement bonuses, enclosures, species / continent / terrain / science icons), settings.js
  keOpen: [],               // the open types (lanes); the others are folded to strips
  showTimeline: false,         // the timeline row in the control panel (settings pop-up, settings.js)
  deckFrom: null,      // sandbox: where the flight of a card from the deck beside the trash begins ({x, y}, only while that edit is put on the board)
  sbQuiet: false,      // sandbox: an edit is being put on the board (no walk through its lines, no flights)
  sbMapList: null,     // sandbox: the list of maps offered
};

