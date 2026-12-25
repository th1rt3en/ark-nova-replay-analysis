// [module] The action bar at the top (replay: current action; fork / sandbox: the playable controls), prompts and draft marks.
import { $, el, onColour, seatColor, seatName, seatText, svg } from './util.js';
import { FORK, PLAY, S, SANDBOX } from './state.js';
import { canChoosePov, curState, seatOrder } from './pov.js';
import { bindPreview, cardMarks, cardName, orderedKeys } from './cards.js';
import { ACTION_ICON, ICON_IDS, iconUrl, pic } from './icons.js';
import { placementBonusName } from './bonus-names.js';
import { amountIcon, labelNode } from './log-labels.js';
import { HD_VERSION, hdUrl } from './icons.js';
import { renderDock } from './dock.js';
import { bonusTile } from './shared.js';
import { placementCells } from './board.js';
import { CARD_TOKEN_ICON, CARD_TOKEN_TEXT } from './side-panel.js';
import { forkBar, keepSel, playFork, takeBack } from './fork.js';
import { saveFork } from './forksave.js';
import { render } from './main.js';
import { atEnd, atStart, go, stepBy } from './playback.js';
import { frameKind } from './frames.js';
import { onPassEnd, passBusy } from './bar-pass.js';
import { centerNav, clearReveal, forkReveal, lbHeld, noteLightbox, openFx, revealAt, showReveal } from './reveal.js';
import { showPlayed } from './zoo.js';


// the bar above the boards, like BGA's: what the active player can do now. Before an action card is chosen: the five action cards (the number is the
// strength of its space) and the X tokens that could raise it
// The decision comes from the rules engine (`step.options`: its prompt and a summary of legal_actions) on the steps the engine played; on the other
// steps the bar is guessed from the log-built state (only the choice of an action card).
export const PROMPT_TEXT = {
  build_place: 'must build', cards_take: 'must take cards', cards_discard: 'must discard cards', sponsors_play: 'may play a sponsor',
  animals_play: 'may play an animal', association_tasks: 'may choose an association task to perform', effects: 'must resolve an effect', confirm_turn: 'must confirm the turn',
};
// The first sentence of a decision follows what the engine offers, not only the kind of decision (Fork UI audit: "must place a building" while ending the action was
// offered, "may play an animal" while it was not, "must play one sponsor card ... or break for money" after the break). `skippable`: the effect can be passed (the fork:
// a Skip / Pass is among the legal moves; the replay: the engine's `optional`).
export const skippable = (e) => !!e && (FORK ? forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index).length > 0 : !!e.optional);
const BUILD_EFFECTS = new Set(['build', 'pbonus', 'project_bonus']);
export function promptSentence(o) {
  const k = (o && o.kinds) || {};
  if (o.prompt === 'build_place') return k.finish_build ? 'may build' : 'must build';          // (owner 2026-12-11: "X must build", the piece buttons follow)
  if (o.prompt === 'animals_play') {                                         // "must play an animal from hand (1/2)": where by the card's side (I: the hand, II: the hand or the display), not by what can be played;
    const an = o.animals || {}, where = an.level ? (an.level >= 2 ? ' from hand or display' : ' from hand') : '';          // the count only when the action plays two (BGA's "(1/2)", "(2/2)"; owner 2026-12-10)
    const count = an.max > 1 && an.n <= an.max ? ' (' + an.n + '/' + an.max + ')' : '';
    return (k.finish_animals ? 'may play an animal' : 'must play an animal') + where + count;
  }
  if (o.prompt === 'effects' && o.pieces && o.pieces.length) {                // (a building from an effect: a placement bonus, a project, Construction...)
    const builds = (o.effects || []).filter((e) => BUILD_EFFECTS.has(e.kind) && (e.kind === 'build' || /^size-\d|kiosk|pavilion/.test(String((e.bonus || {}).type || e.type || ''))));
    const may = builds.length ? builds.every(skippable) : !!k.skip_effect && !k.choose_effect;
    return may ? 'may place a building' : 'must place a building';
  }
  if (o.venom_short) return 'need ' + o.venom_short + ' money for Venom';          // (the turn is over but cannot be confirmed: only Undo and Restart, engine/venom.py `unpaid`)
  return PROMPT_TEXT[o.prompt] || 'must decide (' + o.prompt + ')';
}
const KIND_LABEL = {
  draft_pick: 'Pick an action card', draft_keep: 'Keep two action cards', initial_discard: 'Initial discard',
  place_building: 'Place a building', finish_build: 'Done building', take_cards: 'Take a card', play_animal: 'Play an animal', finish_animals: 'Done with animals',
  play_sponsor: 'Play a sponsor', sponsor_break: 'Advance the break', finish_sponsors: 'Done with sponsors', association_task: 'Association task', donate: 'Donate',
  finish_association: 'Done with association', discard_cards: 'Discard', choose_effect: 'Resolve an effect', take_instead: 'Take a card instead',
  self_clever: 'Do nothing (Self-clever)', skip_extra: 'No second action', sponsor_side: 'Sponsors side action', animals_single: 'Play a single animal', choose_slot: 'Choose a slot',
  choose_bonus: 'Choose a bonus', upgrade_action_card: 'Upgrade an action card',
};
// The action card draft: each player is offered variants of the action cards (full card pictures) and selects the ones to keep; the replay shows what the
// players were offered and what they chose (a green frame with a check mark). Both players choose at the same time, so both groups are shown.
function draftCardUrl(v) { const m = /^([a-z]+)(\d)$/.exec(v); return m ? '/action_cards/' + m[1] + '_' + m[2] + '_1.webp' : ''; }
// Map T2: the animal of a placement bonus (`play_animal` with the effect's `index`, engine/bonus_animal.py) is chosen in the hand once its bonus is open: its button was clicked
// (S.pickOpen), or it is the only decision there is. Until then its moves are hidden (`closedAnimal`), so the hand and the zoo offer nothing beside the other effects.
const stepActs = () => (FORK && !pastStep() && S.replay.steps[S.step].actions) || [];
const bonusAnimal = (a) => a.kind === 'play_animal' && !!a.args && a.args.index !== undefined;
export const bonusAnimalActs = (index) => stepActs().filter((a) => bonusAnimal(a) && a.args.index === index);
const FREE_KINDS = new Set(['skip_effect', 'confirm_turn', 'undo_last', 'restart_turn', 'use_token', 'harbor_sell', 'unstore', 't1_discard', 'pay_venom']);
export function openAnimal() {
  const acts = stepActs(), first = acts.find(bonusAnimal);
  if (!first) return null;
  if (S.pickOpen !== null && S.pickOpen !== undefined) return bonusAnimalActs(S.pickOpen).length ? S.pickOpen : null;
  return acts.every((a) => FREE_KINDS.has(a.kind) || (bonusAnimal(a) && a.args.index === first.args.index)) ? first.args.index : null;
}
export const closedAnimal = (a) => bonusAnimal(a) && a.args.index !== openAnimal();
export const forkActs = (pred) => stepActs().filter((a) => !closedAnimal(a)).filter(pred || (() => true));          // (a finished step of the fork / sandbox has none: `pastStep`)
// a control of the bar plays the legal action it stands for (with several: a row of buttons for them appears)
export function bindActs(node, acts) {
  if (!FORK || !acts.length) return node;
  for (const a of acts) S.forkClaimed.add(a);
  node.classList.add('choosable');
  node.onclick = () => {
    if (S.forkBusy) return;
    if (acts.length === 1) playFork(acts[0]);
    else { S.forkMenu = { label: node.title || '', acts }; refreshBar(); }
  };
  return node;
}
// a card is chosen to be played (an animal, a sponsor, a Marketing sponsor...): only one can be selected at a time
// an effect that takes one card of the hand or of the display (digging, ...): the card is selected with a click, then confirmed (see forkBar)
export const effectKindOf = (a) => { const e = (((S.replay.steps[S.step].options || {}).effects) || []).find((x) => x.index === a.args.index); return e ? e.kind : ''; };
export const GATED_PICKS = new Set(['digging', 'pouch', 'store']);          // effects whose card is chosen once their button has been clicked (S.pickOpen), with the rest of the bar out of the way
export const pickCardOf = (a) => (typeof a.args.display === 'string' ? a.args.display : typeof a.args.hand === 'string' ? a.args.hand : a.kind === 'choose_effect' && typeof a.args.card === 'string' && ['mark', 'pouch'].includes(effectKindOf(a)) ? a.args.card : a.kind === 'choose_effect' && typeof a.args.store === 'string' ? a.args.store : null);       // (Mark: the animal of the display to mark; Pouch / Store: the card of the hand. Pilfering has no card pick: the card given is a random one, `give_random`)
export const cardPickAct = (a) => a.kind === 'choose_effect' && typeof a.args.index === 'number' && !Array.isArray(a.args.cards) && !!pickCardOf(a) && effectKindOf(a) !== 'marketing' && !(GATED_PICKS.has(effectKindOf(a)) && S.pickOpen !== a.args.index);       // (Digging / Pouch / Store: the card is chosen once its button has been clicked)
export const sharkActs = () => forkActs((a) => a.kind === 'choose_effect' && Array.isArray(a.args.cards) && effectKindOf(a) === 'shark');       // (Shark Attack: the animals of the display it can eat)
// effects whose choice is made on the zoo map or among the bonuses of the map: Cut Down / Enlarge / Reposition click the enclosures, Move in picks an animal, Archaeologist a bonus (fork.js `bpickBar`, board.js)
export const CARD_PICKS = new Set(['sell', 'glide', 'shark']);          // effects that take cards (Sunbathing, Glide, Shark Attack): a button on the bar, the card choice opens when it is clicked (S.pickOpen)
export const MAP_PICKS = new Set(['cut_down', 'enlarge', 'reposition', 'move_in', 'archaeologist', 'continent', 'extra_shift', 'symbiosis', 'pilfer', 'waza', 'threshold_bonus', 'release']);          // (+ the person sponsor of the Marine Research Expedition, `expedition` with option `send`)
// Move in / Symbiosis: the animals that can be chosen are lit among the played cards of the zoo (the stacks under the map), the others dimmed; a click selects one
export function decorateBpick(row, seat) {
  const bi = bpickInfo();
  if (!bi || bi.seat !== seat || !['move_in', 'symbiosis', 'release'].includes(bi.kind) || (bi.stage && bi.stage !== 'animal')) return row;
  const ok = new Set(bi.acts.map((a) => a.args.move || a.args.animal || a.args.release).filter(Boolean));
  for (const c of row.querySelectorAll('.card[data-key]')) {
    const k = c.dataset.key;
    if (!k.startsWith('A')) continue;
    if (ok.has(k)) {
      c.classList.add('bppick'); if (bi.sel[0] === k) c.classList.add('on');
      c.addEventListener('click', () => { S.bpick.sel = [k]; S.bpick.enc = null; render(); });
    } else c.classList.add('bpdim');
  }
  return row;
}
// Ignore Animals (variant 1 of the Animals action, strength for 2 animals): before the first animal the player says how they play, "Play 2 animals" or "Play 1 animal and ignore 1 condition" (the engine's `animals_single`)
export const animalsChoicePending = () => FORK && S.animalsMode !== 'two' && forkActs((a) => a.kind === 'animals_single').length > 0;
export function bpickInfo() {                                              // the open map choice with its legal moves, null when none is open
  if (!FORK || !S.bpick) return null;
  const acts = S.bpick.project ? forkActs((a) => a.kind === 'choose_release') : forkActs((a) => a.kind === 'choose_effect' && a.args.index === S.bpick.index);          // (`project`: the Release project's animal, chosen in the bar, can leave several enclosures: they are clicked on the map, fork.js)
  if (!acts.length) return null;
  if (S.bpick.kind !== 'enlarge') return { ...S.bpick, seat: acts[0].player, acts };
  const seen = new Set(), own = curState().players[acts[0].player].buildings;          // (Enlarge: the engine lists every rotation; the same enclosure with the same covered spaces is one shape)
  const shapes = acts.filter((a) => {
    if (!a.args.building) return true;
    const b = own.find((q) => q.x === a.args.building[0] && q.y === a.args.building[1]);
    if (!b) return true;
    const id = a.args.building.join(',') + '>' + placementCells('size-' + (+b.type.slice(5) + 1), a.args.x, a.args.y, a.args.rotation).map((c) => c.join(',')).sort().join('|');
    if (seen.has(id)) return false;
    seen.add(id);
    return true;
  });
  return { ...S.bpick, seat: acts[0].player, acts: shapes };
}
export function animalSelection() {                                       // the animal selected in the hand / display with the enclosures it can go to
  if (!FORK) return null;
  const acts = forkActs((a) => a.kind === 'play_animal' && 'x' in a.args);
  if (!acts.length) return null;
  const st = curState(), seat = acts[0].player, picked = [];          // [card, from the storage]
  orderedKeys(seat + ':hand', st.players[seat].hand).forEach((k, i) => { if (cardMarks.has(seat + ':hand#' + i)) picked.push([k, false]); });
  st.display.forEach((k, i) => { if (k && cardMarks.has('display#' + i)) picked.push([k, false]); });
  if (S.unstoreMode === null) orderedKeys(seat + ':stored', st.players[seat].stored || []).forEach((k, i) => { if (cardMarks.has(seat + ':stored#' + i)) picked.push([k, true]); });          // (map 11: an animal of the storage is played from there, `stored`; owner 2026-12-07)
  const mineOf = ([k, sto]) => acts.filter((a) => a.args.card === k && !!a.args.stored === sto);
  const hit = picked.find((p) => mineOf(p).length);
  return hit ? { seat, card: hit[0], acts: mineOf(hit) } : null;
}
export const forkSingleSelect = () => S.t1Mode || S.marketMode !== null || S.harborMode !== null || !!S.snapMode || forkActs((a) => a.kind === 'choose_effect' && typeof a.args.card === 'string' && effectKindOf(a) === 'endgame_discard').length > 0 || forkActs(cardPickAct).length > 0 || forkActs((a) => a.args && a.args.card && !a.args.from_display && ['play_animal', 'play_sponsor', 'sponsor_side'].includes(a.kind)).length > 0;
// The cursor follows it: a card that cannot be clicked shows the arrow, not the hand (class `nopick`, set while the pointer is over it).
if (FORK) document.addEventListener('pointerover', (e) => {
  const n = e.target.closest && e.target.closest('.card.markable, .markable, .draftcard');
  if (!n) return;
  let no;
  if (n.classList.contains('draftcard')) no = !n.classList.contains('choosable');
  else { const k = n.dataset.key || (n._mark && n.querySelector('[data-key]') && n.querySelector('[data-key]').dataset.key); no = !!k && !(n._mark && cardMarks.has(n._mark)) && !(n.classList.contains('marked')) && !forkCardChoosable(k); }
  n.classList.toggle('nopick', no);
});
// Fork, sandbox, live play: a card can only be selected when a decision takes it (a legal move names it); the free highlight of a click is the replay's.
// The sale of Commercial Harbor, the Sponsors discards and the card picks that open with a button (Sunbathing, Glide, Shark Attack, Digging...) only count once they are open.
export function forkCardChoosable(key) {
  if (!FORK) return true;
  const keys = new Set();
  for (const a of forkActs()) {
    const g = a.args || {};
    if (a.kind === 'harbor_sell' && S.harborMode === null) continue;
    if (a.kind === 'unstore' && S.unstoreMode === null) continue;          // (a stored card is picked for Unstore only in its view; outside it only a play from the storage makes it clickable)
    if (a.kind === 't1_discard' && !S.t1Mode) continue;          // (map T1: the hand card for +1 strength is clickable only once the discard button opened the pick, `t1Bar`)
    if (!takeAllowed(a)) continue;                                              // (the break's income bar: a card take counts once its button opened it)
    if (a.kind === 'sponsor_side' && /^discard_/.test(g.op || '') && !S.snapMode) continue;
    if (a.kind === 'sponsor_side' && g.op === 'discard_play') {                  // (Sponsors variant 4 level II: the card to discard, then the sponsor to play)
      if (S.snapMode === 'mk_discard' && g.play) keys.add(g.card);
      else if (S.snapMode === 'mk_play' && g.play && g.card === S.snapCard) keys.add(g.play);
      continue;
    }
    if (a.kind === 'play_sponsor' && (sponsorGated() || S.snapMode)) continue;                    // (the Sponsors choice: a sponsor is clickable once Play a sponsor opened the pick)
    if (a.kind === 'choose_effect' && (CARD_PICKS.has(effectKindOf(a)) || GATED_PICKS.has(effectKindOf(a))) && S.pickOpen !== g.index) continue;
    for (const f of ['card', 'cards', 'keep', 'take', 'play', 'display', 'hand', 'discard', 'store']) {
      const v = g[f];
      if (typeof v === 'string') keys.add(v); else if (Array.isArray(v)) for (const x of v) if (typeof x === 'string') keys.add(x);
    }
    const pc = a.kind === 'choose_effect' ? pickCardOf(a) : null;          // (the card a card pick names is always clickable: the bar's pick and this list cannot disagree, a pick whose card could not be selected froze the game, E37)
    if (pc) keys.add(pc);
  }
  return keys.has(key);
}
// Sunbathing (Commercial Harbor's sale: 1 card; the Sponsors action card variant 3: 1 card; the Sunbathing ability of an animal / sponsor / project: up to its X, e.g. 2 for the Sea Turtle Tank):
// the most cards the open choice takes, or null. With that many selected, a click on another card deselects the earliest selection (cards.js).
export const markLimit = () => {
  if (S.t1Mode || S.harborMode !== null || S.snapMode === 'sun_money' || S.snapMode === 'sun_strength' || S.snapMode === 'mk_discard' || S.snapMode === 'mk_play') return 1;
  const sell = forkActs((a) => a.kind === 'choose_effect' && Array.isArray(a.args.cards) && a.args.index === S.pickOpen && effectKindOf(a) === 'sell');
  return sell.length ? Math.max(...sell.map((a) => a.args.cards.length)) : null;
};
// The starting hand (initial selection): the number of cards the seat of this hand zone ("<seat>:hand") keeps (4, 5 on map 14), or null when no initial selection is open for it.
export function initKeep(zone) {
  const m = /^(\d+):hand$/.exec(zone || ''); if (!m) return null;
  const mine = forkActs((a) => a.kind === 'initial_discard' && a.player === +m[1]);
  if (!mine.length) return null;
  const offer = new Set(mine.flatMap((a) => a.args.cards));
  return offer.size - mine[0].args.cards.length;
}
export function afterMark() {                                             // a card was (de)selected: an animal's selection also changes the enclosures of the zoo
  if (forkActs((a) => a.kind === 'play_animal' && 'x' in a.args).length) render(); else refreshBar();
}
// A step text with a shorter form (`data-short`): the short one is used only when the long one makes the move bar wrap to a second line and the short one keeps it on one;
// otherwise the long text stays (owner 2026-12-17: "Support a project" with many projects). Checked after layout and again when the window is resized.
function barWraps(bar) {
  for (const box of [bar, bar.parentElement]) {
    if (!box) continue;
    const r = [...box.children].filter((n) => n.offsetParent !== null && n.getBoundingClientRect().height > 0).map((n) => n.getBoundingClientRect());
    if (r.length > 1 && Math.max(...r.map((x) => x.top)) >= Math.min(...r.map((x) => x.bottom)) - 1) return true;          // (one line: every item overlaps every other vertically)
  }
  return false;
}
export function fitShortText(bar = $('actionbar')) {
  const n = bar && bar.querySelector('[data-short]'); if (!n) return;
  if (!n.dataset.long) n.dataset.long = n.textContent;
  n.textContent = n.dataset.long;
  if (!barWraps(bar)) return;
  n.textContent = n.dataset.short;
  if (barWraps(bar)) n.textContent = n.dataset.long;                    // (two lines either way: the normal text)
}
addEventListener('resize', () => fitShortText());
export function refreshBar() { actionBar(curState()); if (FORK) forkBar(); }
// The bar of a step of a fork's history (the steps of the game before the fork point): what happened in that step, marked as the game's history, and the way to the fork's
// first step. Nothing can be played there. One line, so the page keeps its height when stepping from the history into the fork.
function historyBar(bar) {
  const s = S.replay.steps[S.step];
  bar.hidden = false;
  bar.classList.add('historybar');
  const go1 = el('button', 'turnbtn histgo', 'Go to the fork');
  go1.type = 'button';
  go1.onclick = () => go(S.forkAt);          // (into the fork: an open turn there is entered at its newest step, playback.js `go`)
  const text = el('span', 'histtext');
  text.append(labelNode(String(s.label || '').split('\n').filter(Boolean).join(' \u00b7 ') || '\u2026', s));
  bar.append(el('span', 'histnote', 'History'), text, go1);
}
// Undo / Restart of the fork: undo goes back one step, restart to the choice of the action card at the start of the turn; neither goes back over a step that
// cannot be taken back (cards drawn, a search / pilfer choice: `irreversible` from the server). The turn waits at the engine's `confirm_turn` (the sandbox's and live play's Confirm),
// so its steps all carry its own turn and player; the step that confirmed the turn before carries this turn's numbers and is its start (the card chosen next can be taken back to it).
function turnTargets(turn, active) {
  const at = S.step;
  const round = S.replay.steps[at].state.round;
  const same = (k) => k >= S.forkAt && S.replay.steps[k].state.turn === turn && S.replay.steps[k].state.active_player === active && S.replay.steps[k].state.round === round;          // (never back into the history of a fork: the game it was forked from; never back into the break before the turn, owner 2026-12-11: the break's steps carry the same turn and, for its second income, the same player, only the round tells them apart)
  const irrev = (k) => !!S.replay.steps[k].irreversible;
  const prev = (k) => { k--; while (k >= S.forkAt && S.replay.steps[k].sub) k--; return k; };          // (the step of the move before: the lines of a move, fork.js `expandSubSteps`, are not moves)
  if (at <= S.forkAt || irrev(at) || !same(prev(at))) return { undo: null, restart: null };
  let j = prev(at);
  for (let k = prev(at); same(k); k = prev(k)) {
    const sk = S.replay.steps[k];
    if (sk.options && sk.options.prompt === 'choose_action_card' && !sk.options.only) j = k;
    if (irrev(k)) { j = k; break; }
  }
  while (j < at && autoStep(j)) j = nextMain(j);          // (a Restart onto a step the page acted on by itself (after a draw: a lone button, an effect that can do nothing) goes on to where the player decided)
  const u = undoTarget(at);          // (Undo: back to the player's own decision, never past a move that cannot be taken back: owner 2026-12-17, F3 / F6)
  return { undo: u !== null && same(u) ? u : null, restart: j < at ? j : null };
}
// the first choice of an action card in a turn (not one of an extra action of the same turn, Determination...): nothing of the turn can be taken back yet
function turnStart(turn, active) {
  const steps = S.replay.steps, cur = steps[S.step];
  if (!cur || !cur.options || cur.options.prompt !== 'choose_action_card') return false;
  for (let k = S.step - 1; k >= 0 && steps[k].state.turn === turn && steps[k].state.active_player === active; k--) {
    if (steps[k].options && steps[k].options.prompt === 'choose_action_card') return false;          // (an action card was already chosen in this turn)
  }
  return true;
}
// The Undo / Restart of the fork's turn (the page steps back itself, `takeBack`) and, while the turn waits for its Confirm, the Confirm: the engine's `confirm_turn` (`confirm`, an action of the step).
export function turnButtons(bar, turn, active, confirm = null) {
  if (!confirm && ((S.replay.steps[S.step] || {}).options || {}).in_break) return;          // (the break: nothing of it can be taken back, as on BGA and in live play; Fork UI audit)
  const t = turnTargets(turn, active);
  if (!confirm && t.undo === null && t.restart === null && turnStart(turn, active)) return;          // (the start of a turn: no Undo / Restart, there is nothing to take back)
  for (const [cls, label, target] of [...(confirm ? [['confirm', 'Confirm', 0]] : []), ['undo', 'Undo', t.undo], ['restart', 'Restart', t.restart]]) {
    const b = el('button', 'turnbtn ' + cls, label);
    b.type = 'button';
    const pickOpen = cls === 'undo' && !confirm && ((S.sponsorPick !== null && S.sponsorPick === S.step) || snapPickOpen());          // (the Sponsors pick is open: Undo closes it and shows the choice again)
    b.disabled = cls === 'confirm' ? !!S.forkBusy : target === null && !pickOpen;
    if (pickOpen) { b.onclick = () => { S.sponsorPick = null; S.snapPick = null; for (const m of [...cardMarks]) if (/:hand#|^display#/.test(m)) cardMarks.delete(m); S.forkDockStep = -1; render(); }; bar.append(b); continue; }
    b.onclick = () => { if (cls === 'confirm') playFork(confirm); else { const re = cls === 'undo' ? reopenAfterUndo() : null; takeBack(target, cls === 'undo'); if (re) re(); } };          // (Undo / Restart drop the steps after the target: fork.js `takeBack`)
    if (cls === 'confirm') venomNote(bar);
    bar.append(b);
  }
}
// Venom was paid this turn: its icon with the 2 money beside Confirm (the engine takes them back when a Venom token is removed later in the turn, then there is no note)
export function venomNote(bar) {
  const n = ((S.replay.steps[S.step] || {}).options || {}).venom_paid;
  if (!n) return;
  const w = el('span', 'venomnote'), i = el('img', 'icon');
  i.src = iconUrl(CARD_TOKEN_ICON.Venom); i.alt = 'Venom'; i.height = 28; i.decoding = 'sync';
  w.append(i, el('b', '', '-' + n + ' money'));
  bar.append(w);
}
// the lightbox of the action card draft in the replay (a layer of its own under the sidebar's side of the page: the sidebar with the playback buttons stays usable)
function draftPopup() {
  let box = $('draftbox');
  if (!box) { box = el('div', 'draftbox'); box.id = 'draftbox'; box.hidden = true; document.body.append(box); }
  return box;
}
// Does the action card draft have a frame on step `i`? While it runs (pick1 | pick2 | keep) and on the step in which the last keep is made: the stage turns 'done' there, but the
// cards that player kept have to be shown first (the keep and the deal of the starting hands are one step in the data; the draft frame comes first, the deal after it).
export function draftOpen(st, i = S.step) {
  const d = st && st.phase === 'setup' && st.draft;
  if (!d) return false;
  if (d.stage !== 'done') return true;
  if (PLAY || FORK) return false;                                           // (a live game / a fork has no frames: the state after the last keep is the starting hand selection, with the action card order drawn)
  const prev = i > 0 ? S.replay.steps[i - 1].state : null;
  return !!prev && !!prev.draft && prev.draft.stage !== 'done';
}
// The Back / Next buttons at the sides of the draft lightbox (the real control panel lies under the dim and looks out of use): a round button and under it the word with a keycap
// of the arrow key that does the same (ArrowLeft / ArrowRight step through the frames, main.js).
const NAV_ARROW = { '-1': '<path d="M17 3v14l-9-7zM8 3v14l-9-7z" transform="translate(2 0)"/>', '1': '<path d="M3 3l9 7-9 7zM11 3l9 7-9 7z" transform="translate(-1 0)"/>' };       // (the double arrows of the control box's Back / Forward buttons, 20 x 20)
const NAV_KEY = { '-1': '<path d="M19 12H6m5-6-6 6 6 6"/>', '1': '<path d="M5 12h13m-5-6 6 6-6 6"/>' };
function draftNav(d, labels = true) {          // (`labels`: the word and the key cap under the button, only in the action card draft)
  const b = el('button', 'draftnav ' + (d < 0 ? 'back' : 'next'));
  b.type = 'button';
  b.disabled = d < 0 ? atStart() && !canChoosePov() : atEnd();          // (the first step of a replay: Back goes on to the choice of the spectated player)
  b.innerHTML = '<span class="dnbtn"><svg class="dnglyph" viewBox="0 0 20 20" aria-hidden="true">' + NAV_ARROW[d] + '</svg></span>'
    + (labels ? '<span class="dnlab">' + (d < 0 ? 'Back' : 'Next') + '<kbd><svg viewBox="0 0 24 24" aria-hidden="true">' + NAV_KEY[d] + '</svg></kbd></span>' : '');
  b.onclick = () => { stepBy(d); };
  return b;
}
// The fork's action card draft (owner 2026-12-13): both players choose at once, in the lightbox of the replay. The two players' cards lie side by side under one header (a name ribbon
// for each player and the title between them); a click selects a card (the player's colour on its frame and star seal), one Confirm plays both choices. The card a player picked in the first
// round stays on the left of its dashed line with a padlock. Live play uses the same lightbox (owner 2026-12-18): the viewer's own half is real, the opponent's offers are hidden (projection.py
// `_project_draft`), so their half shows face-down cards and their ribbon turns 'chosen' when they have chosen (`d.chosen`); Confirm plays the viewer's choice alone. The sandbox has no draft.
const draftWho = (seat) => seatName(seat);
function simulDraft(pop, d) {
  const step = S.replay.steps[S.step], keepRound = d.stage === 'keep';
  const info = seatOrder().map((seat) => {
    const mine = (step.actions || []).filter((a) => a.player === seat && (a.kind === 'draft_pick' || a.kind === 'draft_keep'));
    const done = d.choice && d.choice[seat] ? [].concat(d.choice[seat]) : [];          // (this seat has already chosen: the card stays marked and cannot be changed)
    const sel = mine.length ? (keepSel.get('d' + seat) || []) : done;
    if (mine.length) keepSel.set('d' + seat, sel);
    const hidden = PLAY && !(d.offers[seat] || []).length;                       // (live play: the other seat's offers are secret until the draft is over)
    return { seat, mine, sel, offers: d.offers[seat] || [], hidden, done: (!!done.length && !mine.length) || (hidden && !!(d.chosen || [])[seat]) };
  });
  if (!info.some((i) => i.offers.length)) return false;
  const shown = Math.max(...info.map((i) => i.offers.length + (d.stage === 'pick2' && (d.picked[i.seat] || []).length ? 1 : 0)));        // (with the card the viewer picked in the first round)
  for (const i of info) if (i.hidden) i.offers = Array.from({ length: shown }, (_, k) => '?' + k);
  const match = (i) => i.mine.find((a) => (keepRound ? [...a.args.keep].sort().join() === [...i.sel].sort().join() : a.args.variant === i.sel[0]));
  const ready = (i) => i.done || !!match(i);
  const cn = Math.max(...info.map((i) => i.offers.length + (d.stage === 'pick2' && (d.picked[i.seat] || []).length ? 1 : 0)));
  pop.classList.add('simul');
  pop.style.setProperty('--cw', (cn <= 3 ? 188 : cn === 4 ? 160 : 140) + 'px');
  const ribbon = (i, side) => {
    const w = el('div', 'sdribw ' + side), r = el('div', 'sdrib');
    const dot = el('span', 'sdswatch'); dot.style.setProperty('--c', seatColor(i.seat));
    r.append(dot, el('span', 'sdname', draftWho(i.seat)));
    w.append(r);
    return w;
  };
  const hrow = el('div', 'sdhead');
  hrow.append(ribbon(info[0], 'l'), el('div', 'sdtitle', '<span>Action card draft</span>'), ribbon(info[1], 'r'));
  hrow.querySelector('.sdtitle').innerHTML = '<span>Action card draft</span>';
  pop.append(hrow);
  const confirm = el('button', 'sdconfirm'), dots = el('span', 'sdots');
  confirm.type = 'button';
  const dotEls = info.map((i) => { const dEl = el('span', 'sddot'); dEl.style.setProperty('--c', seatColor(i.seat)); dEl.style.setProperty('--ct', onColour(seatColor(i.seat))); dots.append(dEl); return dEl; });
  const label = el('span', 'sdlabel', 'Confirm');
  confirm.append(dots, label);
  const refresh = () => {
    info.forEach((i, k) => dotEls[k].classList.toggle('ok', ready(i)));
    const own = info.filter((i) => !i.hidden);                                   // (live play: only the viewer's choice is confirmed here)
    confirm.disabled = S.forkBusy || !(PLAY ? own : info).every(ready) || !info.some((i) => i.mine.length);
    if (PLAY) {
      const other = info.find((i) => i.hidden);
      label.textContent = info.some((i) => i.mine.length) ? 'Confirm' : 'Waiting…';
    }
    hrow.querySelectorAll('.sdribw').forEach((w, k) => w.classList.toggle('chosen', ready(info[k])));
  };
  info.forEach((i, k) => {
    const half = el('div', 'sdhalf ' + (k === 0 ? 'l' : 'r'));
    half.style.setProperty('--pk', seatColor(i.seat));
    const row = el('div', 'draftcards');
    if (d.stage === 'pick2' && (d.picked[i.seat] || []).length) {          // the card of the first round: locked on the left of the dashed line
      const zone = el('div', 'draftkept'), v = d.picked[i.seat][0], card = el('div', 'draftcard kept');
      const img = el('img'); img.src = draftCardUrl(v); img.alt = v;
      card.append(img);
      bindPreview(card, () => draftCardUrl(v));
      zone.append(card); row.append(zone);
    }
    for (const v of i.offers) {
      if (i.hidden) { row.append(el('div', 'draftcard facedown')); continue; }          // (live play: the opponent's offer, face down)
      const card = el('div', 'draftcard' + (i.sel.includes(v) ? ' sel' : '') + (i.mine.length ? ' choosable' : ' locked'));
      const img = el('img'); img.src = draftCardUrl(v); img.alt = v; img.loading = 'lazy';
      card.append(img);
      bindPreview(card, () => draftCardUrl(v));
      if (i.mine.length && i.mine.some((a) => (a.kind === 'draft_keep' ? a.args.keep.includes(v) : a.args.variant === v))) {
        card.addEventListener('click', () => {
          const at = i.sel.indexOf(v);
          if (at >= 0) i.sel.splice(at, 1);
          else if (!keepRound) i.sel.splice(0, i.sel.length, v);
          else {                                                                     // keep round: only pairs the engine allows (two cards of one type are not): a card that does not go with the selected one replaces it
            const pairs = (x, y) => i.mine.some((a) => a.args.keep.includes(x) && a.args.keep.includes(y));
            const partner = i.sel.find((x) => pairs(x, v));
            i.sel.splice(0, i.sel.length, ...(partner ? [partner, v] : [v]));
          }
          for (const n of row.querySelectorAll('.draftcard.choosable')) n.classList.toggle('sel', i.sel.includes(n.firstChild.alt));
          refresh();
        });
      } else card.classList.remove('choosable');
      row.append(card);
    }
    half.append(row);
    if (i.offers.length + (d.stage === 'pick2' && (d.picked[i.seat] || []).length ? 1 : 0) <= 3) half.classList.add('short');          // (3 cards: centred on the name of the ribbon, see the css)
    half.style.gridColumn = k === 0 ? '1' : '3';
    if (k === 1) pop.append(el('div', 'sdmid'));
    pop.append(half);
  });
  const row = el('div', 'sdconfirmrow');
  row.append(confirm);
  pop.append(row);
  confirm.onclick = async () => {
    const acts = info.filter((i) => i.mine.length && !i.done).map(match);
    if (!acts.length || acts.some((a) => !a)) return;
    for (const a of acts) { await playFork(a); }          // (one move for each player: the first one only stores the choice, the second one resolves the round)
  };
  refresh();
  return true;
}
export const draftMarks = new Set();                                          // the cards the viewer highlighted with a click: cleared at every step
function draftBar(bar, d) {
  const groups = [], choosers = [];
  for (const seat of seatOrder()) {
    const offers = d.offers[seat] || [];
    if (!offers.length) continue;
    const keeping = d.stage === 'keep' || d.stage === 'done';
    const chosen = keeping ? (d.kept[seat] || []) : (d.picked[seat] || []).slice(d.stage === 'pick2' ? 1 : 0);          // (the choices of this round only)
    const need = keeping ? 2 : 1;
    const group = el('div', 'draftgroup');
    const mine = FORK ? (S.replay.steps[S.step].actions || []).filter((a) => a.player === seat && (a.kind === 'draft_pick' || a.kind === 'draft_keep')) : [];       // the fork lets the viewer choose
    const sel = mine.length ? (keepSel.get('d' + seat) || []) : [];
    if (mine.length) keepSel.set('d' + seat, sel);
    const head = el('div', 'drafthead actionhead', 'Action card draft');       // (always this text, in the teal ribbon of parkposter.css)
    const row = el('div', 'draftcards');
    if (d.stage === 'pick2' && (d.picked[seat] || []).length) {          // the second pick: the card picked in the first round stays in a green zone to the left
      const zone = el('div', 'draftkept');
      const v = d.picked[seat][0];
      const card = el('div', 'draftcard picked');
      const img = el('img'); img.src = draftCardUrl(v); img.alt = v;
      card.append(img, el('span', 'draftcheck', '✓'));
      bindPreview(card, () => draftCardUrl(v));
      zone.append(card);
      row.append(zone);
    }
    for (const v of offers) {
      const mark = seat + ':' + v;
      const card = el('div', 'draftcard' + (chosen.includes(v) ? ' picked' : chosen.length ? ' passed' : '') + (draftMarks.has(mark) ? ' marked' : ''));
      if (!FORK) card.addEventListener('click', () => { if (draftMarks.has(mark)) draftMarks.delete(mark); else draftMarks.add(mark); card.classList.toggle('marked'); });          // (the replay's free highlight; a fork chooses with `choosable` below)
      if (mine.length && mine.some((a) => (a.kind === 'draft_keep' ? a.args.keep.includes(v) : a.args.variant === v))) {
        card.classList.add('choosable');
        card.classList.toggle('marked', sel.includes(v));
        choosers.push([card, v]);
      }
      const img = el('img'); img.src = draftCardUrl(v); img.alt = v; img.loading = 'lazy';
      card.append(img);
      if (chosen.includes(v)) card.append(el('span', 'draftcheck', '✓'));
     
      bindPreview(card, () => draftCardUrl(v));
      row.append(card);
    }
    const hrow = el('div', 'headrow noicon'); hrow.append(head);          // (the row draws the gold ends of the ribbon, as in the reveals)
    group.append(hrow, row);
    if (mine.length) {
      const keepRound = mine[0].kind === 'draft_keep';
      const confirm = el('button', 'forkmove forkconfirm');
      confirm.type = 'button';
      confirm.style.setProperty('--pc', seatColor(seat));
      const match = () => mine.find((a) => (keepRound ? [...a.args.keep].sort().join() === [...sel].sort().join() : a.args.variant === sel[0]));
      const refresh = () => { confirm.textContent = 'Confirm'; confirm.disabled = S.forkBusy || !match(); };
      for (const [card, v] of choosers.splice(0)) {
        card.addEventListener('click', (ev) => {
          ev.stopImmediatePropagation();
          const i = sel.indexOf(v);
          if (i >= 0) sel.splice(i, 1);
          else if (!keepRound) sel.splice(0, sel.length, v);
          else {                                                                     // keep round: only pairs the engine allows (two cards of one type are not): a card that does not go with the selected one replaces it
            const partner = sel.find((x) => mine.some((a) => a.args.keep.includes(x) && a.args.keep.includes(v)));
            sel.splice(0, sel.length, ...(partner ? [partner, v] : [v]));
          }
          for (const n of row.querySelectorAll('.choosable')) n.classList.toggle('marked', sel.includes(n.firstChild.alt));
          refresh();
        }, true);
      }
      confirm.onclick = () => { const act = match(); if (act) playFork(act); };
      refresh();
      group.append(confirm);
    }
    groups.push(group);
  }
  if (!groups.length) return false;
  bar.hidden = false;
  bar.classList.add('draftbar');
  bar.append(...groups);
  return true;
}
// Simultaneous decisions: the replay shows one of them at a time, the point of view's player first, else the player whose zoo is on the left (seat 0)
export function prioritySeat(seats) {
  if (!seats.length) return null;
  return S.pov !== null && seats.includes(S.pov) ? S.pov : Math.min(...seats);
}
// Fork and sandbox (owner, 2026-12-02): the turn that is not finished yet (not confirmed and passed on), a break or the setup in progress, is one block. Its steps before the newest one
// cannot be stepped into (playback.js `go`): stepping back lands on the last finished step, anything else (forward, the log, the timeline, the jump box, the address) on the newest step. Finished steps are shown like the replay, their text and no live buttons (`pastStep`, `forkActs`). The step that confirms the turn (`turnEnds`) belongs to
// the turn it ends; the Confirm is a move of the engine (`confirm_turn`), in a fork, the sandbox and live play alike.
function blockKey(i, last) {
  const steps = S.replay.steps, st = steps[i].state;
  if (st.phase !== 'turn' && st.phase !== 'final_turns') return st.phase;
  if (turnEnds(i)) { const b = steps[i - 1].state; return 'T' + b.turn + ':' + b.active_player + ':' + b.round; }
  return 'T' + st.turn + ':' + st.active_player + ':' + st.round;          // (the round too: a break's steps already carry the next player's turn and only the round tells them from that turn, which starts after it)
}
export function openTurnStart() {                                          // the first step of the open block (it ends on the newest step), -1 when nothing is open
  if (!FORK || PLAY || SANDBOX || !S.replay) return -1;                                  // (the sandbox: every step can be looked at, also those of the open turn, where most of its changes are made; owner 2026-12-24)
  const steps = S.replay.steps, L = steps.length - 1, st = L >= 0 && steps[L].state;
  if (!st || !['turn', 'final_turns', 'break', 'setup'].includes(st.phase)) return -1;          // (the game is over: everything is finished)
  if (turnEnds(L)) return -1;                                                            // (the turn was just confirmed: the next one has no step yet)
  const k = blockKey(L, L), from = Math.max(0, S.forkAt || 0);
  let a = L;
  while (a - 1 >= from && blockKey(a - 1, L) === k) a--;
  return a;
}
export function pastStep(i = S.step) {                                     // a finished step of the fork / sandbox (not its history): looked at only
  if (!FORK || PLAY || !S.replay || i < (S.forkAt || 0)) return false;
  const L = S.replay.steps.length - 1, a = openTurnStart();
  return i < L && i < (a < 0 ? L : a);
}
// the bar of a finished step: what happened in it, one line, nothing to click
function doneBar(bar) {
  const s = S.replay.steps[S.step];
  bar.hidden = false;
  bar.classList.add('historybar');
  const text = el('span', 'histtext');
  const label = String(s.label || '').replace(/^Fork of (?:fork #\d+ of )?table #\d+ after (?:step|move) [\d.]+: /, '');          // (the fork's first step: the server's prefix, main.js hides it too)
  text.append(labelNode(label.split('\n').filter(Boolean).join(' \u00b7 ') || '\u2026', s));
  bar.append(text);
}
// the step that puts the action card back on slot 1 ends the turn: the state already passes it on to the other player
export function turnEnds(i) {
  const steps = S.replay.steps, st = steps[i].state, before = i > 0 ? steps[i - 1].state : null;
  return !!before && st.turn > before.turn && (SANDBOX || st.active_player !== before.active_player) && (before.phase === 'turn' || before.phase === 'final_turns');
}
// Draws the bar of the frame `kind` (frames.js) into `bar`: 'text' (replay: the step text is on show, no bar), 'draft' (the action card draft), 'gate' (live play: the step that ends a turn, drawn like a decision), 'decision' (what the
// engine says is pending after the step) or 'both' (fork / sandbox, and the action card draft: the bar is shown with the step text). Other bars than the #actionbar
// can be drawn into (frames.js asks whether a decision frame has anything to show).
export function actionBar(st, kind = frameKind(), bar = $('actionbar')) {
  if (bar === $('actionbar')) release();
  S.forkClaimed = new Set();
  bar.replaceChildren();
  if (bar === $('actionbar')) { for (const n of document.querySelectorAll('.movepill > .sellbtn, .movepill > .rightdock')) n.remove(); bar.classList.remove('hassell'); }          // (the Harbor's "Sell 1 card for 3" sits beside the bar: fork.js `sellButton`)
  bar.classList.remove('draftbar', 'historybar');
  if (bar === $('actionbar')) { noteLightbox(); clearReveal(); }                                  // (the lightbox of a Perception / Scavenging / Hunter / Scuba Dive reveal, reveal.js: drawn again below when it is still on show)
  const simul = FORK && !SANDBOX && bar === $('actionbar') && st.phase === 'setup' && !!st.draft && st.draft.stage !== 'done';          // (the fork's and the live game's draft: both players at once, `simulDraft`)
  const popup = bar === $('actionbar') && (!FORK || simul) ? draftPopup() : null;       // replay: the action card draft is not drawn into the move bar (the cards are far too high for it) but into a lightbox over the boards
  if (popup) { popup.hidden = true; popup.replaceChildren(); popup.classList.remove('lbhide'); }
  if (FORK && !popup && bar === $('actionbar')) { const box = $('draftbox'); if (box && box.querySelector('.draftpop.simul')) { box.hidden = true; box.replaceChildren(); } }          // (the fork's draft is over: its lightbox goes away)
  const cur = S.replay.steps[S.step], o = cur.options;
  if (kind === 'text') { bar.hidden = true; return; }
  if (FORK && !PLAY && !SANDBOX && S.step < S.forkAt && bar === $('actionbar')) { historyBar(bar); return; }
  if (bar === $('actionbar') && pastStep()) { doneBar(bar); return; }          // a finished step of the fork / sandbox: its text only          // a fork's history: the game it was forked from, to look at only
  if (popup && kind === 'reveal') {                                              // replay: the cards of a reveal-and-keep effect in a lightbox (like the action card draft), the step text stays in the bar above
    const r = revealAt(S.step);
    if (r) { showReveal(r, draftNav); bar.hidden = true; return; }
  }
  if (PLAY && S.cast && S.cast.on && bar === $('actionbar') && cur.castReveal) showReveal(cur.castReveal, () => el('span'));          // (the caster view: the cards a seat revealed, to look at only; cast.js `revealOf`, owner 2026-12-21)
  if (FORK && bar === $('actionbar') && o) forkReveal(o, cur.actions || [], (a) => { if (!S.forkBusy) playFork(a); }, () => { const ax = (o.effects || []).find((x) => x.kind === 'assertion'); if (ax) S.lbClosed = S.step + ':' + ax.index; S.assertOpen = null; clearReveal(); refreshBar(); });       // fork / live game: choose the cards to keep in the lightbox
  // The action card draft (a Marine Worlds mechanism) has its own frame in the replay, 'draft': the bar alone, without step text, with the cards on offer and what each
  // player picked / kept so far (point of view: only the viewer's own offers). The fork shows it together with the step text, like every bar.
  if (popup && (kind === 'draft' || simul) && draftOpen(st)) {
    const pop = el('div', 'draftpop');
    if (simul ? simulDraft(pop, st.draft) : draftBar(pop, st.draft)) {
      pop.style.setProperty('--cn', String(Math.max(3, ...[0, 1].map((i) => (st.draft.offers[i] || []).length + (st.draft.stage === 'pick2' ? 1 : 0)))));
      const wrap = el('div', 'draftwrap');
      if (PLAY) wrap.append(pop); else wrap.append(draftNav(-1), pop, draftNav(1));          // (live play: nobody steps back or forward)
      const hide = el('button', 'drafthide');                                 // the lightbox dims the whole page, the Fork button included: this hides it (and brings it back) without leaving the step
      hide.type = 'button';
      const sync = () => { popup.classList.toggle('lbhide', !!S.draftHidden); hide.textContent = S.draftHidden ? 'Show Draft' : 'Hide Draft'; hide.setAttribute('aria-pressed', String(!!S.draftHidden)); };
      hide.onclick = () => { S.draftHidden = !S.draftHidden; sync(); };
      sync();
      popup.append(wrap, hide); popup.hidden = false; bar.hidden = true;
      centerNav(wrap);
      openFx(popup);
      return;
    }
  }
  if ((FORK ? st.phase === 'setup' && st.draft && st.draft.stage !== 'done' : kind === 'draft' && draftOpen(st)) && draftBar(bar, st.draft)) return;
  if (!FORK && st.phase === 'setup') {                                          // the starting hand: 8 cards drawn, 4 to discard (initial selection)
    const seat = prioritySeat([0, 1].filter((i) => S.replay.steps[S.step].state.players[i].hand.length > 4));
    if (seat !== null) {
      const who = el('span', 'who', seatName(seat));
      who.style.color = seatText(seat);
      bar.hidden = false;
      bar.append(who, el('b', '', ' must discard ' + (S.replay.steps[S.step].state.players[seat].hand.length - 4) + ' cards (initial selection)'));
      return;
    }
  }
  const fromEngine = cur.engine && cur.engine.source === 'engine';
  const seat = o ? o.seat : st.active_player;
  const choosing = o ? true : !fromEngine && (st.phase === 'turn' || st.phase === 'final_turns') && !st.current_action && st.players[seat] && st.players[seat].action_cards;
  bar.hidden = !choosing;
  if (!choosing) return;
  if (o && o.prompt !== 'choose_action_card') { genericBar(bar, st, o, seat); return; }
  const p = st.players[seat];
  // X tokens already paid for this action ("pays 1 xtoken for increasing card strength" comes before the card is chosen): they raise every strength
  let spent = 0;
  for (let j = S.step; j >= 0; j--) {
    const lab = S.replay.steps[j].label || '';
    if (/ for Map T1 effect/.test(lab)) { spent += 1; continue; }          // (map T1: the discarded card's +1, a step of its own before the card choice)
    const m = /pays (\d+) xtoken for increasing card strength/.exec(lab);
    if (!m) break;
    spent += +m[1];
  }
  const fa = FORK ? (cur.actions || []) : [];                           // the fork: the bar is the way to play (the engine's legal actions are compiled from the clicks)
  const hyp = !!(o && o.hypnosis);                                       // Hypnosis: the cards to choose from (or to put back for an X token) are the first 3 of the other player
  const cardsShown = hyp ? st.players[1 - seat].action_cards : p.action_cards;          // (Hypnosis: all five cards of the other player; only the first three, at strength 1-3, can be used, the other two are greyed out)
  const t1Acts = FORK ? fa.filter((x) => x.kind === 't1_discard') : [];          // (map T1: the discard for +1 strength is a move of its own: ONE button, `t1Button`, then the pick of the card, `t1Bar` in fork.js)
  const mayChoose = (type) => fa.some((x) => x.kind === 'choose_action_card' && x.args.spend === S.forkSpend && x.args.type === type && !!x.args.hypnosis === hyp);
  const maySkip = (type) => fa.some((x) => x.kind === 'skip_action' && x.args.type === type && !!x.args.hypnosis === hyp);
  if (FORK) spent += S.forkSpend;
  if (FORK && S.skipMode) { skipView(bar, cardsShown, fa, hyp); return; }
  // the X-back's own view (BGA's): which card goes back to slot 1 for an X token, or Cancel
  const who = el('span', 'who', seatName(seat));
  who.style.color = seatText(seat);
  bar.append(who, el('b', '', o && o.xback ? ' may use the action card ' + o.only[0].charAt(0).toUpperCase() + o.only[0].slice(1)          // (a Multiplier after an X-back, BGA's words: only another X-back or Pass, the cards greyed out)
    : o && o.only ? ((o.kinds || {}).skip_extra ? ' may' : ' must') + ' choose the second action' : hyp ? ((o.kinds || {}).skip_extra ? ' may' : ' must') + " use one of the opponent's first three action cards" : ' must choose an action card'));
  cardsShown.forEach((a, i) => {
    const b = el('span', 'abtn acbtn' + (a.level === 2 ? ' lvl2' : '') + (o && (!o.cards[a.type] || (FORK && (o.unusable || []).includes(a.type))) ? ' off' : ''));       // (greyed out: the engine does not offer it)
    const cut = 2 * (a.tokens || []).filter((t) => t === 'Constriction').length;                     // (each Constriction token on the card takes 2 strength, never below 1: engine/venom.py)
    const base = (!hyp && p.slot_numbers && p.slot_numbers[i]) || i + 1;          // (map 12: the binders raise a slot's strength, `slot_numbers` as in the player box; Hypnosis uses the other player's first three slots at 1-3)
    const str = Math.max(1, base + spent - cut);
    b.append(pic(ACTION_ICON[a.type], 22), el('b', '', str));
    (a.tokens || []).forEach((t, k) => {                                 // the tokens that lie on the card (Venom, Constriction, Multiplier), as in the tracker
      const id = CARD_TOKEN_ICON[t]; if (!id) return;
      const tk = el('img', 'actoken'); tk.src = iconUrl(id); tk.alt = t; tk.style.setProperty('--k', String(k));
      tk.dataset.actionToken = t; tk.dataset.tokenIndex = k;          // (the Multiplier is drawn as BGA's blue disc, like in the player box: parkposter.css)
      b.append(tk);
    });
    const dead = !S.skipMode && o && (o.unusable || []).includes(a.type);                    // (Association with nothing to do)
    if (FORK && !dead && (S.skipMode ? maySkip(a.type) : mayChoose(a.type))) {
      b.classList.add('choosable');
      b.onclick = () => {
        const pool = fa.filter((x) => (S.skipMode ? x.kind === 'skip_action' && x.args.type === a.type && !!x.args.hypnosis === hyp
                                                : x.kind === 'choose_action_card' && x.args.type === a.type && x.args.spend === S.forkSpend && !!x.args.hypnosis === hyp));
        if (pool.length && !S.forkBusy) playFork(pool[0]);
      };
    } else if (FORK) b.classList.add('off');
    if (S.replay.marine_worlds && a.variant) {          // the variant's silver effect badge, like on the action card in the tracker
      const v = el('img', 'variant');
      v.src = '/action_icons/' + a.type + '_' + a.variant + '_' + (a.level === 2 ? 2 : 1) + '.webp'; v.alt = 'Variant ' + a.variant;
      b.append(v);
    }
    bar.append(b);
  });
  if (!FORK) return;                                                    // the replay shows no X token controls (the log already tells what was spent); fork / sandbox / live keep them
  // spending X tokens raises the strength of the chosen card: - (nothing spent yet, so greyed out) | X tokens | + (greyed out without tokens)
  const xs = (sign, label, off) => {
    const btn = el('button', 'xstep', sign);
    btn.type = 'button'; btn.disabled = off; btn.setAttribute('aria-label', label);
    return btn;
  };
  const maxSpend = o ? Math.max(0, ...Object.values(o.cards).flat()) : p.x_tokens;       // the most X tokens the engine lets the player spend
  const x = el('span', 'abtn xbtn');
  x.append(el('b', '', FORK ? S.forkSpend : spent), pic('xtoken_ns', 26));          // (the X tokens that will be spent on this action, 0 to start with: not the ones the player has)
  const minus = xs('−', 'Spend one X token less', FORK ? S.forkSpend === 0 : spent === 0);
  const plus = xs('+', 'Spend one more X token to raise the strength', FORK ? !fa.some((x) => x.kind === 'choose_action_card' && x.args.spend > S.forkSpend) : o ? maxSpend - spent <= 0 : p.x_tokens === 0);
  if (FORK) {
    minus.onclick = () => { S.forkSpend--; refreshBar(); };
    plus.onclick = () => { S.forkSpend++; refreshBar(); };
  }
  const xgroup = el('span', 'xgroup');                                  // (− | the X token with the number on it | +, one framed control as on BGA)
  xgroup.append(minus, x, plus);
  bar.append(xgroup);
  // or put one of the action cards back to slot 1 and gain an X token (not possible at the maximum of 5)
  const canGain = FORK ? fa.some((x) => x.kind === 'skip_action' && !!x.args.hypnosis === hyp) : o ? (hyp ? (o.skip_hypnosis || []).length > 0 : o.skip.length > 0) : p.x_tokens < 5;
  const gain = el('span', 'abtn gainx' + (canGain ? '' : ' off') + (FORK && S.skipMode ? ' on' : ''));
  if (FORK && canGain) {
    gain.classList.add('choosable');
    gain.onclick = () => { S.skipMode = !S.skipMode; refreshBar(); };
  }
  const rawIcon = (id, h) => { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = h; return i; };
  gain.append(rawIcon('r6c6', 30), el('b', '', ':'), rawIcon('r5c6', 26));
  bar.append(gain);
  // (map T1's discard button is in the right dock now: fork.js `t1Button`, owner 2026-12-08)
}

// Map T1 (owner 2026-12-08): "Discard a card: +1 strength" is ONE icon button after the X-back (the trash can, a colon, the strength box with +1), only in the step that chooses the action
// card. A click opens BGA's view (`S.t1Mode`, `t1Bar` in fork.js: the hand card to discard, Confirm / Cancel / Undo / Restart); Confirm plays the engine's `t1_discard` (a step of its own,
// "You discard X for Map T1 effect"), after which the engine no longer offers it (the button is gone) and every strength is +1 (the loop above counts that step).

// The X-back (BGA: "Which card do you want to place in slot 1 to gain 1 X?"): a view of the move bar while S.skipMode is on, not a step of the game: the question, the action
// cards in slot order without strength (with their tokens; none greyed out, every card can go back), Cancel. A click plays the engine's skip_action; its lines follow as before.
function skipView(bar, cards, fa, hyp) {
  const xi = el('img', 'icon'); xi.decoding = 'sync'; xi.src = iconUrl('r5c6'); xi.alt = 'X token'; xi.height = 26;
  xi.style.verticalAlign = 'calc(.355em - 13px)';          // (the token's middle on the middle of the capitals: cap height .71em, token 26 px) xi.style.margin = '0 1px 0 4px';
  const q = el('b', 'skipq');                                           // (one piece of text, the X token inside it: no gaps of the bar around the icon)
  q.append(document.createTextNode('Which card do you want to place in slot 1 to gain 1'), xi, document.createTextNode('?'));
  bar.append(q);
  cards.forEach((a) => {
    const pool = fa.filter((x) => x.kind === 'skip_action' && x.args.type === a.type && !!x.args.hypnosis === hyp);
    const b = el('span', 'abtn acbtn skipcard' + (a.level === 2 ? ' lvl2' : '') + (pool.length ? ' choosable' : ' off'));
    b.append(pic(ACTION_ICON[a.type], 22));
    (a.tokens || []).forEach((t, k) => {
      const id = CARD_TOKEN_ICON[t]; if (!id) return;
      const tk = el('img', 'actoken'); tk.src = iconUrl(id); tk.alt = t; tk.style.setProperty('--k', String(k));
      tk.dataset.actionToken = t; tk.dataset.tokenIndex = k;
      b.append(tk);
    });
    if (pool.length) b.onclick = () => { if (!S.forkBusy) playFork(pool[0]); };          // (the view stays until the move's steps come: going to them ends S.skipMode, playback.js `go`)
    bar.append(b);
  });
  const cancel = el('button', 'forkmove passbtn skipcancel xbackcancel', 'Cancel');          // (BGA's grey Cancel with blue text: the Pass button's look; the rightmost button of this view, `.xbackcancel`, parkposter.css)
  cancel.type = 'button';
  cancel.onclick = () => { S.skipMode = false; refreshBar(); };
  bar.append(cancel);
}

// taking cards: what it is for, and the button to draw from the deck; the display cards that can be taken are the ones not greyed out
const SOURCE_TEXT = { bonus: 'placement bonus', 'reputation track': 'reputation bonus', association4: 'association', map13: 'map bonus' };          // (a bonus that is not a placement bonus has its own words in `origin`: conservation bonus, reputation bonus (16), project bonus, association, species bonus; owner 2026-12-11)
// the action card of the running action with its strength, as in front of BGA's prompt: the action icon, then the strength icon of the log (BGA's black tag with the serrated edge)
function actionBadge(st) {
  const ca = st.current_action || {};
  const holder = ca.owner != null ? ca.owner : ca.seat;                                          // (Hypnosis: the card is in the other player's row)
  const card = (st.players[holder] && st.players[holder].action_cards[ca.slot - 1]) || {};      // (the log-built state only knows the slot of the card)
  const type = ca.type || card.type, level = ca.level || card.level;
  const b = el('span', 'acbadge');                                 // (not a button: the action icon and the strength icon of the log, as on BGA)
  const o = (FORK && S.replay.steps[S.step].options) || {};          // (live / fork: the bonuses of the running action)
  const left = o.sponsors && typeof o.sponsors.strength === 'number' ? o.sponsors.strength + (o.sponsors.bonus || 0)          // (Sponsors: the card's strength (+2 for the discard of Sunbathing Sponsors II), never the engine's budget `left`, which is strength + 1 on side II; owner 2026-12-11)
    : ca.strength + (o.build && o.build.variant === 3 ? 1 : 0) + (hire2(o) ? 2 * assocExtra() : 0);          // (the strength of the action with its bonuses: +1 Build, 2 per extra worker of Hire Association II; never what is left, owner 2026-12-22)
  if (!type) return document.createTextNode('');                  // (a build from a bonus / effect has no action card: no empty chip)
  b.append(pic(ACTION_ICON[type], 36), amountIcon('STRENGTH', left) || el('b', '', left));
  return b;
}
// Hire Association II (variant 2, side II): extra workers lower the strength a task needs by 2 each (engine `association._extra_options`, one move per number: `extra`).
// The counter of the bar (like the X token counter) says how many go on the next task: the task buttons, tiles and projects play the move with that number; back to 0
// after each task (a new step). At most one worker less than the free ones (owner 2026-12-21).
const hire2 = (o) => !!(o && o.association && o.association.variant === 2 && o.association.level >= 2);
export function assocExtra() {
  const o = (FORK && S.replay.steps[S.step] && S.replay.steps[S.step].options) || {};
  return hire2(o) && S.assocExtra && S.assocExtra.step === S.step ? S.assocExtra.n : 0;
}
const withExtra = (a) => (a.args.extra || 0) === assocExtra();
// the Association action: one button per kind of task (fork, sandbox, live: all four always, greyed out when not possible now; owner 2026-12-21)
const TASK_TEXT = { partner: 'Take a partner zoo', university: 'Take a university', conservation: 'Support a conservation project', hire: 'Hire a worker' };
// A blank university was clicked: the species that nobody has taken yet (a button each), or null. This view has no Undo / Restart (up to six species and longer names need the room, owner 2026-12-10).
function speciesChoice() {
  const chosen = FORK && S.assocMode && forkActs((a) => a.kind === 'association_task' && a.args.task === S.assocMode && withExtra(a));
  const list = FORK && S.assocMode === 'university' && S.assocSpecies !== null && chosen && chosen.filter((a) => a.args.category && (a.args.kind + (a.args.supply ? ':supply' : '')) === S.assocSpecies);
  return list && list.length ? list : null;
}
export const speciesChoiceOpen = () => !!speciesChoice();
function associationBar(bar, o) {
  const chosen = FORK && S.assocMode && forkActs((a) => a.kind === 'association_task' && a.args.task === S.assocMode && withExtra(a));
  const species = speciesChoice();
  if (species) {
    bar.append(el('b', '', ' must choose a university'));                  // (the same words as the choice between the kinds of university)
    for (const a of species) {
      const b = el('span', 'abtn deckbtn tilebtn');
      const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['fac-science-' + a.args.category] || ICON_IDS['bonus:Fac']); i.alt = a.args.category; i.height = 44;
      b.append(i);
      bindActs(b, [a]);
      bar.append(b);
    }
    const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');
    back.type = 'button';
    back.onclick = () => { S.assocSpecies = null; refreshBar(); };
    bar.append(back);
    return;
  }
  if (chosen && chosen.length && S.assocMode === 'conservation') {          // Support a conservation project, first step: the projects, a button each with the project's name (the slot is chosen next)
    const txt = el('b', '', ' must choose a project to support');
    txt.dataset.short = ' must choose a project';                         // (shortened only when that keeps the bar on one line, `fitShortText`; owner 2026-12-17)
    bar.append(txt);
    requestAnimationFrame(() => fitShortText(bar));                     // (after the whole bar is built: Undo / Restart are added by fork.js in the same task)
    const byProject = new Map();
    for (const a of chosen) { if (!byProject.has(a.args.project)) byProject.set(a.args.project, []); byProject.get(a.args.project).push(a); }
    for (const [project, list] of byProject) {
      const b = el('span', 'abtn deckbtn');
      b.append(el('b', '', cardName(project)));
      bindActs(b, list);
      bar.append(b);
    }
    const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');          // (the project choice: BGA's Cancel look, like every other Cancel of the move bar; owner 2026-12-09)
    back.type = 'button';
    back.onclick = () => { S.assocMode = null; refreshBar(); };
    bar.append(back);
    return;
  }
  if (chosen && chosen.length) {                                  // the fork: the tiles that can be taken, as buttons (the tiles of the board can be clicked too)
    bar.append(el('b', '', ' must choose a ' + (S.assocMode === 'partner' ? 'partner zoo' : 'university')));
    const groups = new Map();
    for (const a of chosen) {
      const key = (a.args.continent || a.args.kind) + (a.args.supply ? ':supply' : '');
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(a);
    }
    const twoRows = [...groups.values()].some((l) => l[0].args.supply);          // (Duplicate Association II: the tiles of the board and those of the supply, each group with its word in front; owner 2026-12-22)
    let group = null;
    for (const [key, list] of [...groups].sort((x, y) => !!x[1][0].args.supply - !!y[1][0].args.supply)) {
      const name = list[0].args.continent || list[0].args.kind, from = list[0].args.supply ? 'Supply' : 'Board';
      if (twoRows && from !== group) { bar.append(el('b', 'tilegroup', from)); group = from; }
      const b = el('span', 'abtn deckbtn tilebtn');
      const i = tilePic(name);
      if (twoRows) i.setAttribute('height', Math.round(parseFloat(i.getAttribute('height')) * .72));                                             // (eight tiles and the two words on one line)
      b.append(i);
      if (list.some((a) => a.args.category)) { b.classList.add('choosable'); b.onclick = () => { S.assocSpecies = key; refreshBar(); }; for (const a of list) S.forkClaimed.add(a); }
      else bindActs(b, list);
      bar.append(b);
    }
    const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');
    back.type = 'button';
    back.onclick = () => { S.assocMode = null; refreshBar(); };
    bar.append(back);
    return;
  }
  const ak = o.kinds || {}, tasks = Object.keys(o.association.tasks).length;          // (what is offered: a task, a donation, ending the action)
  bar.append(!tasks && ak.donate ? donateWords(o) : el('b', '', tasks ? ((o.association.done !== undefined ? o.association.done > 0 : ak.finish_association) ? ' may choose an association task to perform' : ' must choose an association task to perform')
    : ak.self_clever ? ' may do nothing and take another action' : ' must end the Association action'));          // (Self-clever Association I without a task: owner 2026-12-21)
  const taskBtns = [], taskWrap = FORK ? el('span', 'assoctasks') : bar;          // (fork: the four icon task buttons sit in one grid whose columns are equal, so they are as wide as the widest by CSS alone; a text task like Hire a Worker stays outside it; owner 2026-12-09)
  const ICON_TASKS = ['reputation', 'partner', 'university', 'conservation'];
  if (FORK) bar.append(taskWrap);
  const ALL = FORK && tasks ? ['reputation', 'partner', 'university', 'conservation', ...(o.association.variant === 2 && o.association.level === 1 ? ['hire'] : [])] : Object.keys(o.association.tasks);
  for (const task of ALL) {
    const b = el('span', 'abtn deckbtn');
    const can = !FORK || forkActs((a) => a.kind === 'association_task' && a.args.task === task && withExtra(a)).length > 0;
    const tile = (id, tip) => { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = tip; i.height = 34; return i; };
    if (FORK && task === 'reputation') { b.classList.add('assocrep'); b.append(amountIcon('reputation', 2) || el('b', '', 'Take 2')); }                      // (owner 2026-12-09: just the icon with its 2, no "Take 2")
    else if (task === 'reputation') b.append(el('b', '', 'Take 2'), pic('reputation', 26));
    else if (FORK && task === 'conservation') { const i = pic('place-cube', 34); i.classList.add('assocproj'); i.alt = TASK_TEXT.conservation; b.append(i); }          // (the cube-into-project icon of Migration Recording / Veterinarian, sheet cell r7c4 "place-cube"; owner 2026-12-09: no "Support a Conservation Project")
    else if (FORK && task === 'partner') { b.append(tile(ICON_IDS['bonus:Partner-Zoo'], TASK_TEXT.partner)); }
    else if (FORK && task === 'university') { b.append(tile(ICON_IDS['bonus:Fac'], TASK_TEXT.university)); }
    else if (FORK && task === 'hire') {                                  // Hire Association: the worker icon of Full-throated (34 px like the task icons, so the button is as high as theirs) and "Hire" (owner 2026-12-21)
      const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:Worker']); i.alt = ''; i.height = 34;          // (the worker icon of Full-throated's button)
      b.classList.add('assochire'); b.append(i, el('b', '', 'Hire'));
    }
    else b.append(el('b', '', TASK_TEXT[task] || task));
    if (FORK && task === 'conservation') for (const a of forkActs((x) => x.kind === 'association_task' && x.args.task === task)) S.forkClaimed.add(a);          // (the projects are chosen after the button was clicked)
    if (FORK && !can) { b.classList.add('off'); for (const a of forkActs((x) => x.kind === 'association_task' && x.args.task === task)) S.forkClaimed.add(a); }          // (not possible with this many workers: greyed, its moves stay off the bar)
    else if (FORK && (task === 'partner' || task === 'university' || task === 'conservation')) {
      b.classList.add('choosable');
      b.onclick = () => { S.assocMode = task; refreshBar(); };
      for (const a of forkActs((x) => x.kind === 'association_task' && x.args.task === task && !withExtra(x))) S.forkClaimed.add(a);
    } else { for (const a of forkActs((x) => x.kind === 'association_task' && x.args.task === task && !withExtra(x))) S.forkClaimed.add(a); bindActs(b, forkActs((a) => a.kind === 'association_task' && a.args.task === task && withExtra(a))); }
    if (ICON_TASKS.includes(task)) { taskWrap.append(b); taskBtns.push(b); } else bar.append(b);
  }
  if (FORK && !ALL.includes('hire')) for (const a of forkActs((x) => x.kind === 'association_task' && x.args.task === 'hire')) S.forkClaimed.add(a);          // (Hire Association II has no Hire button: the counter replaces it)
  if (FORK && !taskBtns.length) taskWrap.remove();
  if (FORK && tasks && hire2(o)) {                                      // Hire Association II: the worker counter (the X token counter's look, the worker of Full-throated without its +)
    const n = assocExtra(), most = Math.max(0, (o.association.free || 0) - 1);
    const step = (sign, label, off, d) => { const s = el('button', 'xstep', sign); s.type = 'button'; s.disabled = off; s.setAttribute('aria-label', label); s.onclick = () => { S.assocExtra = { step: S.step, n: n + d }; S.assocMode = null; render(); }; return s; };
    const w = el('span', 'abtn xbtn wbtn');
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = '/icons_256/worker_plain.webp'; i.alt = ''; i.height = 28;
    w.append(el('b', '', n), i);
    const g = el('span', 'xgroup');
    g.append(step('\u2212', 'One extra worker less', n === 0, -1), w, step('+', 'One more extra worker: 2 strength less for the next task', n >= most, 1));
    bar.append(g);
  }
  for (const kind of Object.keys(o.kinds)) {
    if (kind === 'association_task') continue;
    const b = el('span', 'abtn gen');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    bar.append(b);
  }
}
// The donation (the Association's at the end of the action, Publications'): " may spend <money icon> to donate once", the icon with the price the engine counts (Publications and
// X Association discounts, never below 0: `donation_cost` of the options), owner 2026-12-16.
function donateWords(o) {
  const b = el('b', '', ' may spend ');
  const cost = o && typeof o.donation_cost === 'number' ? o.donation_cost : null;
  b.append(cost === null ? '' : (amountIcon('money', cost) || cost + ' money'), ' to donate once');
  return b;
}
// the Sponsors action (owner 2026-12-11, every mode): first the choice "must break or play sponsors" with two buttons, Play a sponsor (always shown; the not-doable
// style `.off` without a sponsor that can be played) and Break for <money> (the mug of the break counter, as a vector: the picture is 96 x 108 px). Play a sponsor opens
// the pick (`S.sponsorPick` = the step); the sponsors of the hand / display are clickable in the choice too (a click = Play a sponsor + that card), with Cancel back to the choice. A card
// clicked in the pick is confirmed as before (fork.js). After a sponsor was played (level II: another one) the cards are clickable at once, as before.
export const sponsorChoice = (o) => !!(o && o.sponsors && o.sponsors.can_break && !o.sponsors.played);
export const sponsorGated = () => false;          // (owner 2026-12-11, later: no gate any more: the sponsors that can be played are lit and clickable already in the choice, like on BGA; a click is the same as Play a sponsor + that card. The callers stay)
const MUG_PATH = 'M15.1 107.7C15.0 107.5 14.8 107.0 14.5 106.7C13.7 105.8 11.0 101.6 10.0 99.6C9.8 99.1 9.3 98.3 9.0 97.7C8.0 96.2 6.0 92.1 5.5 90.6C4.2 86.9 3.2 82.7 2.4 77.8C2.3 77.4 2.2 76.4 2.1 75.6C2.1 74.7 1.9 73.6 1.9 72.9C1.8 72.3 1.7 71.1 1.6 70.3C1.5 69.5 1.4 68.3 1.4 67.7C1.1 65.0 1.0 56.0 1.0 43.8C1.1 34.2 1.1 31.0 1.2 30.7C1.6 29.9 -1.2 30.0 38.8 30.0C77.4 30.0 76.0 30.0 76.3 30.5C76.4 30.6 76.5 31.2 76.5 31.9C76.6 33.0 76.6 33.1 76.9 33.3C77.3 33.6 77.4 33.6 78.5 33.6C80.1 33.6 82.9 33.8 84.0 34.1C85.0 34.3 86.9 34.9 87.7 35.3C88.7 35.8 90.6 37.3 91.3 38.0C92.4 39.2 93.4 40.7 93.9 42.1C94.6 43.8 94.6 43.8 94.8 45.4C95.1 47.5 95.1 63.8 94.8 65.8C94.7 66.5 94.6 67.5 94.5 68.1C94.4 69.3 93.3 73.4 92.8 74.8C91.9 77.1 90.3 79.6 88.9 81.1C88.0 82.1 86.5 83.4 85.1 84.3C83.0 85.6 78.6 87.0 76.2 87.0C75.1 87.0 74.5 87.4 74.3 88.4C74.1 89.4 72.7 92.6 71.1 95.8C69.4 99.1 68.5 100.7 67.2 102.6C66.8 103.1 66.2 104.0 65.8 104.6C65.4 105.2 64.8 106.1 64.4 106.5C64.0 107.0 63.6 107.5 63.6 107.7L63.5 108.0L39.3 108.0L15.2 108.0L15.1 107.7ZM78.0 76.9C80.5 76.1 82.0 74.7 83.3 71.9C84.1 70.3 84.5 68.9 85.0 65.8C85.3 63.7 85.3 63.3 85.3 58.2C85.3 51.9 85.2 46.7 85.0 46.2C84.8 45.5 84.5 45.0 84.0 44.6C83.0 43.7 80.9 43.2 78.7 43.3C77.3 43.3 76.9 43.5 76.6 44.0C76.6 44.1 76.5 48.1 76.4 55.1C76.4 65.7 76.3 69.6 76.0 74.0C75.9 76.0 75.9 76.3 76.1 76.6C76.3 76.9 76.6 77.1 77.0 77.1C77.0 77.1 77.5 77.0 78.0 76.9Z';
let mugIds = 0;
function breakMug() {                                                             // the break counter's mug (r3c14: its steam as the picture, the cup as a vector so it stays sharp), 32 px high like the counter's
  const NS = 'http://www.w3.org/2000/svg', id = 'spmugclip' + (++mugIds);
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('class', 'spmug'); s.setAttribute('viewBox', '0 0 96 108'); s.setAttribute('aria-hidden', 'true');
  const cp = document.createElementNS(NS, 'clipPath'); cp.id = id;
  const r = document.createElementNS(NS, 'rect'); r.setAttribute('width', '96'); r.setAttribute('height', '29.5'); cp.append(r);
  const im = document.createElementNS(NS, 'image'); im.setAttribute('href', '/icons/r3c14.webp'); im.setAttribute('width', '96'); im.setAttribute('height', '108'); im.setAttribute('clip-path', 'url(#' + id + ')');
  const cup = document.createElementNS(NS, 'path'); cup.setAttribute('fill', '#211e21'); cup.setAttribute('d', MUG_PATH);
  s.append(cp, im, cup);
  return s;
}
function sponsorsBar(bar, o) {
  const sp = o.sponsors;
  const k = o.kinds || {}, canPlay = !!((sp.hand || []).length || (sp.display || []).length), where = canPlay ? (sp.level >= 2 ? 'hand or display' : 'hand') : '';          // (where by the card's side, as for animals: I the hand, II the hand or the display; owner 2026-12-10)
  const side = { 1: 'Trade', 3: 'Sunbathing', 4: 'Marketing' }[sp.variant] || 'Sponsors';
  if (S.sponsorPick !== null && S.sponsorPick !== S.step) S.sponsorPick = null;          // (the pick belongs to the step it was opened on)
  const again = FORK && !!sp.played && canPlay && !!k.play_sponsor;            // (upgraded Sponsors after a sponsor: another one can be played (strength, requirements, money of the display): the Play a sponsor button again, never the break (owner 2026-12-16))
  if (sponsorChoice(o) || again) {
    if (FORK && canPlay && S.sponsorPick === S.step) {                          // the pick is open: the sponsors are clicked in the hand / display; Undo goes back to the choice
      bar.append(el('b', '', ' must play a sponsor from ' + where));
      for (const a of forkActs((x) => ['sponsor_break', 'sponsor_side', 'finish_sponsors'].includes(x.kind))) S.forkClaimed.add(a);          // (only the pick: the break and the side action wait behind Cancel)
      return;                                                                  // (no Cancel: Undo closes the pick, `turnButtons`; owner 2026-12-11)
    }
    bar.append(el('b', '', again ? ' may play another sponsor card' : ' must break or play sponsors'));
    const play = el('span', 'abtn deckbtn spbtn keepcase');
    const ic = el('img', 'spic'); ic.src = '/icons/r7c6.webp'; ic.alt = ''; ic.draggable = false;
    play.append(ic, el('b', '', 'Play a sponsor'));
    if (!canPlay) play.classList.add('off');
    else if (FORK) {
      for (const a of forkActs((x) => x.kind === 'play_sponsor')) S.forkClaimed.add(a);
      play.classList.add('choosable');
      play.onclick = () => { if (S.forkBusy) return; S.sponsorPick = S.step; S.forkDockStep = -1; render(); };
    }
    bar.append(play);
    if (again) {                                                               // (no break after a sponsor; ending the action is the Pass of finish_sponsors, fork.js)
      for (const kind of Object.keys(o.kinds)) if (kind !== 'play_sponsor' && kind !== 'sponsor_break') { const b = el('span', 'abtn gen'); b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' '))); bar.append(b); }
      return;
    }
    const brk = el('span', 'abtn deckbtn spbtn');
    brk.append(breakMug(), el('b', '', 'Break for'), amountIcon('money', sp.gain) || el('b', '', String(sp.gain)));
    bindActs(brk, forkActs((a) => a.kind === 'sponsor_break'));
    bar.append(brk);
  } else {
    const text = where ? (k.finish_sponsors ? ' may play another sponsor card' : ' must play ' + (sp.level >= 2 ? 'sponsor cards' : 'one sponsor card') + ' from ' + where)          // (what is offered: a sponsor that can be played, the side action, ending the action)
      : k.sponsor_side ? ' may use the side action (' + side + ')'
      : ' must end the Sponsors action';
    bar.append(el('b', '', text));
  }
  for (const kind of Object.keys(o.kinds)) {
    if (kind === 'play_sponsor' || kind === 'sponsor_break') continue;
    const b = el('span', 'abtn gen');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    bar.append(b);
  }
}
// The Snapping bonus (a project's "1 snap", the map's bonus space in the break) has a bar of its own, as on BGA (owner 2026-12-09): "Snapping: You must snap one card", the same line
// while a card of the display is selected (Confirm / Cancel are added). "You" in live play and in the sandbox, the player's name in a fork.
export const snapWho = (seat) => (SANDBOX ? 'You' : seatName(seat));
export const snapPrompt = (seat, verb = 'must', small = null) => {          // (`small`: Small Animal Program's effect, a small animal of the display)
  const w = el('span', 'who', snapWho(seat));
  w.style.color = seatText(seat);
  const line = el('b', 'snapline', small ? cardName(small.source) + ': ' : 'Snapping: ');          // (one element: the bar's gap between its children would split "Snapping:" from the name)
  line.append(w, ' ' + verb + (small ? ' take a small animal' : ' snap one card'));
  return [line];
};
// The project's Snapping button was clicked (`S.autoOpen`, set by its button): the engine made it a pending snap, and this view opens (no button of the bonus list stays, and nothing else
// can be resolved meanwhile). Like the other bonuses the click and the snap are ONE decision for Undo (`S.autoBack`, markAutoRun); Undo goes back to the bonus list.
export function snapViewActive(o) {
  if (!FORK || !o || !o.take || !o.take.is_snap || o.take.remaining !== undefined) return false;
  const ao = S.autoOpen;
  if (ao && ao.type === 'Snapping' && !S.forkBusy && S.step > ao.from && S.step === S.replay.steps.length - 1) {
    S.autoOpen = null;
    if (S.replay.steps.slice(ao.from + 1, S.step).every((x) => x.sub || x.log_only)) {
      const prior = S.replay.steps[ao.from].allGroup, byPage = !!prior && S.replay.steps[ao.from + 1].allGroup === prior;          // (the page clicked the bonus: its run goes on, as in `autoOpenBonus`)
      const group = byPage ? prior : Math.random();          // (the click's own steps are one Undo; the snap is a step of its own: no `group` in autoBack, so markAutoRun does not join it to the click and Undo after the snap returns to this view)
      for (let k = ao.from + 1; k <= S.step; k++) S.replay.steps[k].allGroup = group;
      S.autoBack = { step: S.step, from: byPage ? (undoTarget(S.step) ?? ao.from) : ao.from, snap: true };
      if (byPage) S.autoOpened = { step: S.step };
      saveFork();
    }
  }
  return !!(S.autoBack && S.autoBack.snap && S.autoBack.step === S.step);
}
// A take that the player's "Draw from deck" button of the effect list made (Excavation Site: two card bonuses, a building over several bonuses, a project's bonus) is shown in its own view
// ("must take 1 card from deck or display (placement bonus)", no other effect buttons) until it is resolved; then the list comes back with the bonuses left (owner 2026-12-12: the click
// kept "must choose an effect" with both buttons). Read from the steps: one draw bonus fewer than the step before and a take of a bonus now. A take nobody clicked (a conservation
// or reputation bonus among other effects) keeps its button among the others.
const isDrawBonus = (e) => (e.kind === 'pbonus' || e.kind === 'project_bonus') && e.bonus && e.bonus.type === 'take-in-range-or-deck';
function chosenTake(o) {
  const t = o.take;
  if (!t || t.remaining !== undefined || t.is_snap || t.source !== 'bonus' || t.origin || S.step < 1) return false;
  const prev = (S.replay.steps[S.step - 1] || {}).options;
  if (!prev) return false;
  const before = (prev.effects || []).filter(isDrawBonus).length, now = (o.effects || []).filter(isDrawBonus).length;
  return before > 0 && now === before - 1;
}
// Snap Cards II: one card was snapped, only the second snap is left (it can be passed)
export const secondSnap = (o) => !!(o && o.take && o.take.snapping && o.kinds && o.kinds.skip_snap);
function takeBar(bar, o, seat) {
  const t = o.take;
  let text;
  if (t.remaining !== undefined) {                      // the Cards action: draw (and discard) or snap
    if (S.snapPick !== null && S.snapPick !== undefined && S.snapPick !== S.step) S.snapPick = null;          // (the pick belongs to the step it was opened on)
    const snapActs = forkActs((a) => a.kind === 'take_cards' && a.args.mode === 'snap');
    if (FORK && snapPickOpen() && snapActs.length) {                       // the pick is open: a card of the display is snapped; Undo goes back to the buttons
      bar.append(el('b', '', secondSnap(o) ? ' may snap a second card' : ' must snap 1 card from the display'));
      for (const a of forkActs((x) => x.kind === 'take_cards' && x.args.mode !== 'snap')) S.forkClaimed.add(a);
      return;
    }
    const got = t.taken || 0;
    bar.append(el('b', '', secondSnap(o) ? ' may snap a second card' : ' must draw cards (' + got + '/' + (got + t.remaining) + ')'));          // (owner 2026-12-11: the cards drawn so far of those that can be drawn; the buttons say the rest)
    const pic = (src, cls) => { const i = el('img', 'spic' + (cls ? ' ' + cls : '')); i.src = src; i.alt = ''; i.draggable = false; return i; };
    const drawIc = () => pic(iconUrl(ICON_IDS['bonus:take-in-range-or-deck']));
    const live = FORK && !pastStep();                                       // moves to play: the buttons come from them; replay / a finished step show the same buttons from the step's take options, not clickable
    if (t.snapping && (live ? snapActs.length > 0 : (t.snap || []).length > 0 && (t.snaps_left === undefined || t.snaps_left > 0))) {
      const b = el('span', 'abtn deckbtn spbtn keepcase');
      b.append(pic(iconUrl(ICON_IDS['bonus:Snapping'])), el('b', '', 'Snap'));
      if (live) {
        for (const a of snapActs) S.forkClaimed.add(a);
        b.classList.add('choosable');
        b.onclick = () => { if (S.forkBusy) return; S.snapPick = S.step; S.forkDockStep = -1; render(); };
      }
      bar.append(b);
    }
    const deckActs = t.deck ? forkActs((a) => a.kind === 'take_cards' && a.args.mode === 'deck') : [];
    const most = Math.min(t.deck || 0, t.remaining || 0);
    const counts = live ? deckActs.map((a) => a.args.count || 1) : most < 1 ? [] : t.all_at_once || most < 2 ? [most] : [1, most];
    if (counts.length) {
      const mx = Math.max(...counts);
      for (const a of deckActs) S.forkClaimed.add(a);
      if (counts.includes(1) && mx > 1) {
        const b1 = el('span', 'abtn deckbtn spbtn keepcase');
        b1.append(drawIc(), el('b', '', 'Draw 1 from deck'));
        bindActs(b1, live ? [deckActs[counts.indexOf(1)]] : []);
        bar.append(b1);
      }
      const all = live ? deckActs[counts.indexOf(mx)] : null;
      const b2 = el('span', 'abtn deckbtn spbtn keepcase');
      b2.append(mx > 1 ? pic('/icons_256/take-all-fan.webp?v=' + HD_VERSION, 'spfan') : drawIc(), el('b', '', mx > 1 ? 'Draw all from deck' : 'Draw 1 from deck'));
      bindActs(b2, all ? [all] : []);
      bar.append(b2);
    }
    return;
  }
  else if (t.of > 1 && !t.is_snap) {                   // a bonus of several cards (the conservation tile "3 cards" at 5 / 8 CP or 16 reputation): the upgraded Cards action's words and buttons (owner 2026-12-16)
    const got = (t.nth || 1) - 1, left = t.of - got;
    bar.append(el('b', '', ' must draw cards (' + got + '/' + t.of + ')'));
    const pic = (src, cls) => { const i = el('img', 'spic' + (cls ? ' ' + cls : '')); i.src = src; i.alt = ''; i.draggable = false; return i; };
    const live = FORK && !pastStep();
    const deckActs = live ? forkActs((a) => a.kind === 'take_cards' && a.args.mode === 'deck') : [];
    if (!t.deck && !deckActs.length) return;                                     // (an empty deck: the display cards in range only)
    for (const a of deckActs) S.forkClaimed.add(a);
    if (left > 1) {
      const b1 = el('span', 'abtn deckbtn spbtn keepcase');
      b1.append(pic(iconUrl(ICON_IDS['bonus:take-in-range-or-deck'])), el('b', '', 'Draw 1 from deck'));
      bindActs(b1, deckActs.slice(0, 1));
      bar.append(b1);
    }
    const b2 = el('span', 'abtn deckbtn spbtn keepcase');
    b2.append(left > 1 ? pic('/icons_256/take-all-fan.webp?v=' + HD_VERSION, 'spfan') : pic(iconUrl(ICON_IDS['bonus:take-in-range-or-deck'])), el('b', '', left > 1 ? 'Draw all from deck' : 'Draw 1 from deck'));
    if (left > 1) { if (live && deckActs.length) { b2.classList.add('choosable'); b2.onclick = () => drawAllBonusCards(); } }
    else bindActs(b2, deckActs.slice(0, 1));
    bar.append(b2);
    return;
  }
  else {
    const src = t.srcLabel || t.origin || (t.source ? (SOURCE_TEXT[t.source] || (/^[ASPF]\d{3}$/.test(t.source) ? cardName(t.source) : t.source)) : '');          // (`srcLabel`: the income bar's name of the source)
    const eff = t.index !== undefined ? (o.effects || []).find((e) => e.index === t.index) : (o.effects || []).find((e) => e.kind === 'take' && (e.source || '') === (t.source || '')), from = [t.deck && !t.range_only ? 'deck' : '', t.range.length ? 'display' : ''].filter(Boolean).join(' or ');
    text = ' ' + (skippable(eff) ? 'may' : 'must') + ' ' + (t.is_snap ? 'snap 1 card from the display' + (t.small ? ' (a small animal)' : '') : 'take 1 card from ' + (from || 'display')) + (src ? ' (' + src + ')' : '');
  }
  bar.append(el('b', '', text));
  if (t.deck && !t.range_only) {
    const b = el('span', 'abtn deckbtn');
    const deckActs = forkActs((a) => a.kind === 'take_cards' && a.args.mode === 'deck');
    const counts = deckActs.map((a) => a.args.count || 1);
    if (!t.all_at_once && t.deck > 1 && deckActs.length > 1) {       // (owner, 2026-11-25: two buttons, "draw 1" and "draw all", each does what it says; no menu of 1 / 2 / 3)
      const one = deckActs[counts.indexOf(Math.min(...counts))], all = deckActs[counts.indexOf(Math.max(...counts))];
      b.append(el('b', '', 'Draw 1 card from deck'));
      bindActs(b, [one]);
      bar.append(b);
      const b2 = el('span', 'abtn deckbtn');
      b2.append(el('b', '', 'Draw all ' + (all.args.count || t.deck) + ' cards from deck'));
      bindActs(b2, [all]);
      if (FORK) for (const a of deckActs) S.forkClaimed.add(a);      // (the in-between counts get no button of their own)
      bar.append(b2);
      return;
    }
    if (t.deck > 1) b.append(el('b', '', t.all_at_once ? 'Draw ' + t.deck + ' cards from deck' : 'Draw 1 to ' + t.deck + ' cards from deck'));
    else {          // (one card: the draw icon and "Draw from deck", the same on every prompt, the Reef Dweller's too, and as in the opened income take; owner 2026-12-11)
      const di = el('img', 'icon'); di.decoding = 'sync'; di.src = iconUrl(ICON_IDS['bonus:take-in-range-or-deck']); di.alt = ''; di.height = 28;
      b.classList.add('keepcase');
      b.append(di, el('b', '', t.source === 'association4' ? 'Draw 1 card from deck' : 'Draw from deck'));
    }
    bindActs(b, deckActs);
    bar.append(b);
  }
}

// the buttons of the pending effects. Reputation, appeal and conservation gains, project rewards, placement bonuses and animal abilities are choices of the
// player; money and X token gains happen by themselves (no button).
const EFFECT_TEXT = {
  build: 'Build', take: 'Take a card', reveal: 'Reveal cards', sell: 'Sell cards', mark: 'Mark', marketing: 'Marketing', donation: 'Donation', digging: 'Digging',
  scavenge: 'Scavenge', glide: 'Glide', glide_gain: 'Glide', shark: 'Shark Attack', symbiosis: 'Symbiosis', cut_down: 'Cut down', trade: 'Trade', extra_shift: 'Extra Shift',
  assertion: 'Assertion', dominance: 'Dominance', pilfer: 'Pilfer', venom: 'Venom', constrict: 'Constriction', hypnosis: 'Hypnosis', pay_appeal: 'Pay appeal', slot1: 'Card to slot 1', boost: 'Boost',
  waza: 'WAZA', reposition: 'Reposition', pouch: 'Pouch a card', search_discard: 'Search the discard pile', upgrade: 'Upgrade', threshold2: 'Upgrade or worker',
  threshold_bonus: 'Conservation bonus', endgame_discard: 'Discard an endgame card', adapt: 'Adapt', break_discard: 'Discard to the hand limit', take_tile: 'Take a tile',
  move_in: 'Move in', archaeologist: 'Archaeologist', species_bonus: 'Species bonus', income_appeal: 'Income', project_bonus: 'Project bonus', tutor: 'Search for a card', search_sponsor: 'Find a Sponsor', reef: 'Reef', ability: 'Animal ability',
  bonus_animal: 'Play an animal',
};
// The pictures of the placement bonuses that do not fit a button as the bare icon (the pentagon is NOT drawn: owner 2026-12-06): Adapt (the approved Adapt 1 artwork, as inside the pentagon of
// the zoo map), Scavenging (the card with the amount small and white on its black part, as the map draws it: board.js) and the Wave (a wide banner: a square-ish crop of it, `WAVE_LOOK`).
const BONUS_PIC = new Set(['wave', 'adapt', 'Scavenging']);
const WAVE_LOOK = () => window.__waveLook || 'crop';                         // 'crop' = rounded square on the curl, 'round' = circle on the curl, 'fit' = the whole banner small
// The picture of an association tile in a button: every university tile at the same scale. The sprite of the species university (and of every science one) is smaller than the
// other tiles' (121 x 86 against 137 x 104): the same height for all blew it up (owner 2026-12-10). The button keeps its height (44 px of picture box); a partner zoo is 44 px high.
function tilePic(key) {
  const id = ICON_IDS[key] || ICON_IDS['bonus:Fac'], fac = /^fac-/.test(key);
  const i = el('img', 'icon'); i.decoding = 'sync'; i.src = fac ? iconUrl(id) : iconUrl(id).replace('.webp', '_plain.webp'); i.alt = key; i.height = 44;       // (a partner zoo button keeps the plain sprite: the board's thicker outline is too heavy at this size)
  const [, h0] = S.iconSizes[id] || (id === ICON_IDS['fac-generic'] || /^r8c[1-57]$/.test(id) ? [121, 86] : [137, 104]);
  if (fac && h0 > 90) {          // every university at the scale of the species ones (owner 2026-12-11: 44 px for their 86 sprite pixels). The 137 x 104 sprites (Reputation + hand, the two sciences...) hold the same building (about 121 x 87) inside a transparent margin with a shadow: drawn at the same scale, the margin is pulled back so the buttons are as large as the species buttons
    const k = 44 / 86;
    i.height = Math.round(h0 * k * 10) / 10;
    const top = 5 * k, left = 6 * k;          // (the building's box in the sprite: x 6-127, y 5-92; the layout box is made exactly the species picture's 121 x 86 at this scale: 61.9 x 44)
    i.style.margin = (-top).toFixed(2) + 'px ' + (-(137 * k - 121 * k - left)).toFixed(2) + 'px ' + (-(i.height - 44 - top)).toFixed(2) + 'px ' + (-left).toFixed(2) + 'px';
  }
  return i;
}
function bonusPic(type, value, h = 30) {
  const put = (s, tag, a, text) => { const n = svg(tag, a); if (text !== undefined) n.textContent = text; s.append(n); return n; };
  if (type === 'adapt') {                                                    // (the Adapt 1 artwork without its "1x 1x" labels: the picture from y 322 down, 1350 x 843)
    const s = svg('svg', { viewBox: '0 322 1350 843', height: h, width: h * 1350 / 843, class: 'icon bonuspic' });
    put(s, 'image', { href: '/icons_256/adapt-1.webp?v=' + HD_VERSION, x: 0, y: 0, width: 1350, height: 1165 });
    return s;
  }
  if (type === 'Scavenging') { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:Scavenging']); i.alt = ''; i.height = h; return i; }          // (the plain icon: the amount is in the name, "Scavenging 3")
  const look = WAVE_LOOK(), src = '/icons_256/wave.webp?v=' + HD_VERSION, blue = '#3668b0';
  if (look === 'fit') {                                                      // the whole banner, small (38 x 13)
    const s = svg('svg', { viewBox: '0 0 100 34', height: h * 0.5, width: h * 1.25, class: 'icon bonuspic' });
    put(s, 'image', { href: src, x: 0, y: 0, width: 100, height: 33.6, preserveAspectRatio: 'none' });
    return s;
  }
  const s = svg('svg', { viewBox: '0 0 100 100', height: h, width: h, class: 'icon bonuspic' });                 // (the curl: x 560..1070, y 30..520 of the 1644 x 552 picture)
  const k = 100 / 510, id = 'wv' + Math.random().toString(36).slice(2, 7);
  const cp = put(s, 'clipPath', { id }); put(cp, look === 'round' ? 'circle' : 'rect', look === 'round' ? { cx: 50, cy: 50, r: 50 } : { x: 0, y: 0, width: 100, height: 100, rx: 18 });
  const g = put(s, 'g', { 'clip-path': 'url(#' + id + ')' });
  put(g, 'image', { href: src, x: -560 * k, y: -30 * k, width: 1644 * k, height: 552 * k, preserveAspectRatio: 'none' });
  put(s, look === 'round' ? 'circle' : 'rect', look === 'round' ? { cx: 50, cy: 50, r: 48.5, fill: 'none', stroke: blue, 'stroke-width': 3 } : { x: 1.5, y: 1.5, width: 97, height: 97, rx: 17, fill: 'none', stroke: blue, 'stroke-width': 3 });
  return s;
}
// The effects that are a placement bonus of the zoo map or a bonus of the notepad / the association board / a map space (BGA's grey look for their buttons).
// Source rules: the Mark, Digging, Scavenging, Pouch of a map are its bonus, a card's are not (owner 2026-12-06).
const PB_SOURCES = { mark: ['map', 'map13'], digging: ['map', 'map10'], scavenge: ['map'], wave: ['map14'], shark: ['map14'], adapt: ['map12'], store: ['map11'], extra_shift: ['map11'], pouch: ['map'], assertion: ['BDW1'] };
// An ability of an animal card (its `source` is the card's key, A401 ...): the grey button too (owner 2026-12-10), like the placement bonuses.
const isAnimalEffect = (e) => !!e && /^A\d/.test(String(e.source || ''));
const plainName = (n) => (n ? String(n).replace(/^(Snapping|Sprint) 1$/, '$1') : n);          // (an animal's Snapping and Sprint of 1 are just "Snapping" / "Sprint"; Hunter, Perception, Scuba Dive and Scavenging keep their number: owner 2026-12-10)
const isSponsorEffect = (e) => !!e && /^S\d/.test(String(e.source || ''));          // (a sponsor's effect: grey like an animal's)
// The plain icon in front of an animal ability's name (owner 2026-12-10, the icons of the mock: Adapt, Clever, Constriction, Pilfering, Hypnosis, Venom, Determination, Cut Down, Extra Shift, Hunter, Perception, Scuba Dive,
// Sprint = the card draw (the Draw from deck icon, r6c13), Mark, Monkey Gang = the primate magnifier, Pouch, Shark Attack, Sunbathing, Scavenging). The Full-throated button and the gains (Inventive's X token) already show their icon; Multiplier,
// Peacocking and Posturing have no button (the token / the building is placed on the board).
const ANIMAL_ICON = { adapt: 'r10c15', slot1: 'r6c6', constrict: 'r2c9', pilfer: 'r2c11', hypnosis: 'r2c10', venom: 'r2c12', cut_down: 'r4c1', extra_shift: 'r4c6', mark: 'r3c3', pouch: 'r7c11', shark: 'r5c1', sell: 'r7c12', scavenge: 'r4c10', digging: 'r4c2', marketing: 'r7c6' };          // (digging: the Digging icon of the placement bonus, marketing: the one of the sponsors' Marketing button (SPONSOR_ICON); owner 2026-12-13)
const ANIMAL_ABILITY_ICON = [[/^Sprint/, 'r6c13'], [/^Monkey Gang/, 'r2c6'], [/^Determination/, 'r6c7'], [/^Scavenging/, 'r4c10']];
const scavName = (e) => e.name || ((e.x || 1) > 1 ? 'Scavenging ' + e.x : 'Scavenging');          // (an animal's Scavenging keeps its number: "Scavenging 3", effect_name of replay/options.py)
const ANIMAL_REVEAL_ICON = [[/^Hunter/, 'r7c7'], [/^Perception/, 'r7c10'], [/^Scuba Dive/, 'r4c3']];
function animalIcon(e) {
  if (!isAnimalEffect(e)) return null;
  const by = (list) => (list.find(([re]) => re.test(String(e.name || ''))) || [])[1];
  const id = e.kind === 'ability' ? by(ANIMAL_ABILITY_ICON) : e.kind === 'reveal' ? by(ANIMAL_REVEAL_ICON) : ANIMAL_ICON[e.kind];
  if (e.kind === 'glide') {          // Glide: our own icon (a manta ray on the frame of the other ability icons, icons_hd/glide.webp; owner 2026-12-12)
    const g = el('img', 'icon'); g.decoding = 'sync'; g.src = '/icons_256/glide.webp?v=' + HD_VERSION; g.alt = ''; g.height = 28;
    return g;
  }
  if (e.kind === 'jumping') {        // Jumping: our own icon (an ibex leaping, on the frame of the other ability icons, icons_hd/jumping.webp; owner 2026-12-12)
    const j = el('img', 'icon'); j.decoding = 'sync'; j.src = '/icons_256/jumping.webp?v=' + HD_VERSION; j.alt = ''; j.height = 28;
    return j;
  }
  if (!id) return null;
  const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28;
  return i;
}
// A sponsor's trigger shows the SPONSOR that causes it (owner 2026-12-10): the icon of the effect and the card's name, grey. Gains keep their amount icon (see the `gain` branch).
// Sunbathing, Pouch, Clever, Mark, Hunter, Perception, Scuba Dive, Marketing use the icons of the animal abilities; the Marine Research Expedition's "send a person away" uses the person sponsor card.
const SPONSOR_ICON = { sell: 'r7c12', pouch: 'r7c11', slot1: 'r6c6', mark: 'r3c3', marketing: 'r7c6', search_sponsor: 'r4c13' };          // (search_sponsor: Promotion Team's person search, the magnifier of map 14)
function sponsorIcon(e) {
  let id = SPONSOR_ICON[e.kind];
  if (e.kind === 'reveal') id = (ANIMAL_REVEAL_ICON.find(([re]) => re.test(String(e.name || ''))) || [])[1];
  if (e.kind === 'expedition') id = e.option === 'send' ? 'r4c14' : 'r4c3';
  if (e.kind === 'archaeologist') {          // the empty yellow pentagon, the generic placement bonus symbol (owner 2026-12-12; the border a little slimmer than icons_hd/pentagon.webp)
    const p = el('img', 'icon'); p.decoding = 'sync'; p.src = hdUrl('pentagon-slim.webp'); p.alt = ''; p.height = 28;
    return p;
  }
  if (!id) return null;
  const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28;
  return i;
}
export const isPlacementEffect = (e) => !!e && (e.kind === 'pbonus' || e.source === 'bonus' || ['multiplier', 'take_tile', 'upgrade', 'continent'].includes(e.kind) || (PB_SOURCES[e.kind] || []).includes(e.source));
// Placement bonuses with nothing to choose are resolved by themselves (owner 2026-12-06): money / X-tokens and a hired worker (`gain_worker` only right after such an
// automatic bonus, `S.autoChain`). No button; each one is a step of its own, played one after the other (order does not matter) and shown by the bar's line-by-line pass.
// The Wave keeps its button: it changes the display, so the player chooses when. A move that cannot be taken back (cards drawn: the worker of map 14's reputation 8 brings a person sponsor) asks
// as every move does; when the player says no, or takes a step back (`S.autoHold` = that step), the bonus gets its button again and nothing is played for the player.
// Reputation, appeal and conservation never resolve by themselves, from any source (a placement bonus, an animal, a sponsor, a project): they always have a button (owner 2026-12-06).
export function isAutoBonus(e, o) {
  if (!e || !o || o.in_break || S.autoHold === S.step) return false;
  const pl = (curState().players[e.player !== undefined ? e.player : o.seat] || {});
  const free = !FORK || forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index).length > 0;
  if (!free) return false;
  if (e.kind === 'pbonus' && e.bonus) return ['money', 'xtoken'].includes(e.bonus.type);          // (map A's Worker hex is a button: owner 2026-12-10)
  if (e.kind === 'gain' && e.source === 'bonus') return e.res === 'money' || e.res === 'xtoken';
  if (e.kind === 'gain_worker') return !!S.autoChain && !isAnimalEffect(e) && e.source !== 'map' && !e.label;          // (Full-throated's worker always waits for the click: it can pay a map reward)
  return false;
}
// An effect that can do nothing now (owner 2026-12-10, a general rule: Sunbathing / Pouch / Glide with an empty hand, a Trade with no trade possible, Cut Down with no empty
// enclosure, Okapi Stable with no sponsor to play, a building with no place ...): the engine offers only its skip. No button and no Pass while other effects wait (a snap or a draw may
// still make it possible); once only such effects are left they are passed by themselves (`deadSkip`, played by `tickAuto` like an automatic bonus).
const actsOn = (e) => (e.kind === 'bonus_animal' && bonusAnimalActs(e.index).length > 0) || forkActs((a) => (a.kind === 'choose_effect' && a.args.index === e.index)
  || (e.kind === 'build' && a.kind === 'place_building' && (e.types || [e.type]).includes(a.args.type))
  || (e.kind === 'take' && a.kind === 'take_cards')).length > 0;
// A sponsor's building with no legal place (Expert on the Americas' kiosk on a full map, owner 2026-12-11) is the exception: its grey button stays in the bar, greyed out and
// unclickable, so the player sees why nothing happens, and it can only be passed (the Pass of `optionalOnly`); it is never passed by itself.
export const blockedBuild = (e) => FORK && !!e && e.kind === 'build' && !e.reef && /^S\d{3}$/.test(String(e.source || '')) && !actsOn(e) && forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index).length > 0;
// The same for Conference on Australia's enlarge (owner 2026-12-11): with no standard enclosure to enlarge its card button stays in the bar, faded and unclickable (`.off`, the not-doable
// style of the action cards); Pass is the way on.
export const blockedEnlarge = (e) => FORK && !!e && e.kind === 'enlarge' && e.source === 'S269' && !actsOn(e) && forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index).length > 0;
export const deadEffect = (e) => FORK && !!e && !blockedBuild(e) && !blockedEnlarge(e) && !actsOn(e) && forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index).length > 0;
// The effects that wait for the player and can all be passed (owner 2026-12-10): when every effect left is optional, ONE Pass passes all of them (`passAllOptional`), one Undo
// takes them all back. While a mandatory effect waits there is no Pass. Effects that can do nothing are not counted (passed by themselves).
export function optionalOnly(o) {
  if (!FORK || !o || o.prompt !== 'effects' || o.in_break || incomeBarOn(o)) return false;
  if ((o.effects || []).some((e) => e.kind === 'rep_bonus')) return false;          // (16 reputation: the bonus or 1 appeal, one of them must be taken; the appeal is its own grey button, never a Pass; owner 2026-12-15)
  const live = (o.effects || []).filter((e) => !deadEffect(e));
  return live.length > 0 && live.every((e) => forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index).length > 0);
}
// "Draw all from deck" of a bonus of several cards: the engine has one take per card; they are drawn one after the other as one run (`allGroup`: one Undo takes them all back, as the
// Cards action's single "Draw all" move). Stops when the take is no longer that bonus's (owner 2026-12-16).
async function drawAllBonusCards() {
  if (S.incomeAllRun || S.forkBusy) return;
  S.incomeAllRun = true; holdAuto = true;
  const run = Math.random(), mark = (from) => { for (let i = from; i < S.replay.steps.length; i++) S.replay.steps[i].allGroup = run; };
  try {
    if (SANDBOX) {                                                                   // (the sandbox: the cards of all takes are chosen in one window)
      const t = (S.replay.steps[S.step].options || {}).take, n = t ? t.of - (t.nth || 1) + 1 : 0;
      S.drawPlan = n > 0 ? await (await import('./sandbox-pick.js')).pickDraw(Array(n).fill({ kind: 'draw' }), S.replay.steps[S.step].engine_state) : null;
      if (!S.drawPlan) return;
    }
    for (let guard = 0; guard < 10; guard++) {
      const o = S.replay.steps[S.step].options, t = o && o.take;
      if (S.step !== S.replay.steps.length - 1 || !t || !(t.of > 1) || t.is_snap) break;
      const a = forkActs((x) => x.kind === 'take_cards' && x.args.mode === 'deck')[0];
      if (!a) break;
      const n = S.replay.steps.length;
      await playFork(a);
      await moveCame(n);
      if (S.replay.steps.length <= n) break;
      mark(n);
      S.irrRun = true;                                                             // (the warning "Impossible to undo" is asked once, for the first card: fork.js / play.js)
      if ((t.nth || 1) >= t.of) break;
    }
  } finally { S.drawPlan = null; S.incomeAllRun = false; S.irrRun = false; holdAuto = false; autoplayOff(); saveFork(); render(); }
}
export async function passAllOptional() {
  if (S.incomeAllRun || S.forkBusy) return;
  S.incomeAllRun = true; holdAuto = true;
  const run = Math.random(), mark = (from) => { for (let i = from; i < S.replay.steps.length; i++) S.replay.steps[i].allGroup = run; };          // (Undo takes the whole run back, `allRunStart`)
  try {
    for (let guard = 0; guard < 20; guard++) {
      const o = S.replay.steps[S.step].options;
      if (S.step !== S.replay.steps.length - 1 || !optionalOnly(o)) break;
      const e = (o.effects || []).find((x) => !deadEffect(x));
      const a = e && forkActs((x) => x.kind === 'skip_effect' && x.args.index === e.index)[0];
      if (!a) break;
      const n = S.replay.steps.length;
      await playFork(a);
      await moveCame(n);
      if (S.replay.steps.length <= n) break;
      mark(n);
    }
  } finally { S.incomeAllRun = false; holdAuto = false; autoplayOff(); saveFork(); render(); }
}
const IDLE_KINDS = new Set(['confirm_turn', 'undo_last', 'restart_turn', 'use_token', 'harbor_sell', 'unstore', 't1_discard', 'pay_venom']);          // (the turn's own buttons and the free actions: no decision of the prompt)
// Undo / Restart back onto a step whose only moves pass effects that can do nothing (a reload in live play loses the runs): nothing is passed by itself there (the step is held), so
// its Pass is shown instead (fork.js), never an empty bar (owner 2026-12-17, F2)
export function heldDeadSkip(o) {
  if (!FORK || !o || o.prompt !== 'effects' || S.autoHold !== S.step) return null;
  const dead = new Set((o.effects || []).filter(deadEffect).map((e) => e.index));
  if (!dead.size) return null;
  const acts = forkActs((a) => !IDLE_KINDS.has(a.kind));
  return acts.length && acts.every((a) => a.kind === 'skip_effect' && dead.has(a.args.index)) ? acts[0] : null;
}
function deadSkip(o) {
  if (!FORK || !o || o.prompt !== 'effects' || S.autoOne === S.step || S.autoHold === S.step) return null;
  const dead = new Set((o.effects || []).filter(deadEffect).map((e) => e.index));
  if (!dead.size) return null;
  const acts = forkActs((a) => !IDLE_KINDS.has(a.kind));
  return acts.length && acts.every((a) => a.kind === 'skip_effect' && dead.has(a.args.index)) ? acts[0] : null;
}
// The Sponsors action with nothing left but to end it: it ends by itself (owner 2026-12-22), one Undo with the move before it. Any other move, also a token or a sale, keeps the Pass.
function loneFinish(o) {
  if (!FORK || !o || !o.sponsors || S.autoOne === S.step || S.autoHold === S.step) return null;
  const acts = forkActs((a) => !['undo_last', 'restart_turn'].includes(a.kind));
  return acts.length === 1 && acts[0].kind === 'finish_sponsors' ? acts[0] : null;
}
let autoTimer = 0;
function scheduleAuto() { queued = S.step; clearTimeout(autoTimer); autoTimer = setTimeout(tickAuto, 150); }          // (`queued`: `release` of the single-button rule must not show the bar meanwhile; owner 2026-12-11, the X tokens of Excavation Site flashed the bar between them)
async function tickAuto() {
  queued = -1;                                                                 // (set again by `scheduleAuto` while the move still waits)
  if (!FORK || rewinding || S.step !== S.replay.steps.length - 1) { release(); return; }
  const o = S.replay.steps[S.step].options;
  if (!o || (o.prompt !== 'effects' && !loneFinish(o))) { S.autoChain = false; release(); return; }
  const e = (o.effects || []).find((x) => isAutoBonus(x, o));
  const dead = e ? null : deadSkip(o) || loneFinish(o);
  if (!e && !dead) { S.autoChain = false; release(); return; }
  if (S.forkBusy || passBusy() || S.placement) { scheduleAuto(); return; }
  if (dead) {                                                                   // (an effect with nothing to choose is all that is left: passed, one Undo with the move before it, as `tickSole`)
    const step = S.step, len = S.replay.steps.length, group = S.replay.steps[step].allGroup || Math.random();
    S.autoOne = step; firing = step;
    const run = playFork(dead);
    if (step > floorStep()) S.soleRun = { len, group, from: step };
    await run;
    if (S.step === step && !S.forkBusy) refreshBar();
    return;
  }
  const act = forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index)[0];
  if (!act) { release(); return; }
  const before = S.step;
  if (e.kind !== 'gain_worker') S.autoChain = true;
  firing = before;
  { const len = S.replay.steps.length, group = S.replay.steps[before].allGroup || Math.random(); if (before > floorStep()) S.soleRun = { len, group, from: before }; }          // (a bonus taken by itself is no decision: with the step it follows (and the other automatic bonuses after it) it is ONE run, so Undo does not stop on the X token / money steps; owner 2026-12-12. Marked by markAutoRun once committed; a declined warning drops it, playFork)
  await playFork(act);
  if (S.step === before && !S.forkBusy) { S.autoHold = before; S.autoChain = false; refreshBar(); }          // (the player said no to the warning: the button comes back)
}
const AUTOMATIC_GAINS = new Set(['money', 'xtoken']);
export const autoEffectAct = (a, o) => !!o && (o.effects || []).some((e) => e.index === a.args.index && isAutoBonus(e, o));          // (the move of an effect that resolves by itself: fork.js claims it)
// the option of an effect with several buttons (Marine Research Expedition: "send" a person sponsor away, or "scuba" Scuba Dive 3)
const effectOption = (a, e) => (e.option === 'send' ? a.args.send !== undefined : e.option === 'scuba' ? !!a.args.scuba : true);
// the marketing placement bonus of the step (a Marketing token to take) and the Marketing effect that can be used now, when there is such a bonus; else null
function marketingPair() {
  const effs = ((S.replay.steps[S.step] || {}).options || {}).effects || [];
  const bonus = effs.find((x) => x.kind === 'pbonus' && x.bonus && /^bonus-sponsor/.test(String(x.bonus.type || '')));
  if (!bonus) return null;
  const market = effs.find((x) => x.kind === 'marketing' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === x.index && typeof a.args.card === 'string').length) || null;
  return { bonus, market };
}
// The break's income (owner 2026-12-05, BGA's look): one button per income in BGA's light grey with blue text (the Cancel / Pass look, `.incbtn`), "icon (source)": the
// amount icon of what it pays ("[22] (Appeal)", "[3] (Federal Grants)", "[3] (Map 13)"), the card takes with their icon (Science Lab's take-in-range-or-deck, the map's
// Snapping "(Bonus)", map T1's card "(T1)"), the free enclosure "(Bonus)", the maps' own incomes: Marketing "(Map 1)", Clever "(Map 6)", Pouch "(Map 7)", Map 13's areas.
// The maps' common income bonuses (Snapping, the enclosure, the money) are "(Bonus)". A card take opens its own choice (`S.takeOpen`): only its moves count then
// (`takeAllowed`); before that the display cannot be clicked for it.
export const incomeBarOn = (o) => FORK && !!o && !!o.in_break && o.prompt === 'effects' && !!(o.effects || []).length && !(o.effects || []).some((e) => /discard/.test(e.kind));
const openTake = (o) => (S.takeOpen === null || S.takeOpen === undefined ? null : (o.effects || []).find((e) => e.index === S.takeOpen && e.kind === 'take') || null);
// An animal's Snapping (or a sponsor's, Waza Small Animal Program) among the pending effects of a gameplay mode: a button of its own ("Snapping 1", the grey look of the animal abilities), as
// every other effect; clicking it opens BGA's "Snapping: X must snap one card" (`S.takeOpen` = its index), only then can a card of the display be snapped (owner 2026-12-10). The Cards action,
// the break's income takes and a bonus's own snap view (`snapViewActive`) have their own bars.
const cardSnaps = (o) => (FORK && o && o.prompt === 'effects' && !incomeBarOn(o) ? (o.effects || []).filter((e) => e.kind === 'take' && e.snap && /^[AS]\d/.test(String(e.source || ''))) : []);
export const cardSnapOpen = (o) => { const e = o ? openTake(o) : null; return !!e && cardSnaps(o).includes(e); };
// The Cards action (owner 2026-12-11, every mode): buttons Snap / Draw 1 / Draw all (from deck); a card of the display is snapped only after Snap opened the pick (`S.snapPick` = the step),
// until then a click on a card takes it from the display range.
export const cardsAction = (o) => !!(FORK && o && o.take && o.take.remaining !== undefined && !incomeBarOn(o));
export const snapPickOpen = () => !!S.replay && S.snapPick !== null && S.snapPick !== undefined && S.snapPick === S.step;
export function takeAllowed(a) {
  if (!a || a.kind !== 'take_cards') return true;
  const o = (S.replay && S.replay.steps[S.step] || {}).options;
  if (cardsAction(o)) return a.args.mode === 'deck' ? true : snapPickOpen() ? a.args.mode === 'snap' : a.args.mode !== 'snap';
  if (!incomeBarOn(o)) { if (a.args.mode !== 'snap' || !cardSnaps(o).length) return true; const e = openTake(o); return !!e && cardSnaps(o).includes(e); }          // (an animal's Snapping: only once its button was clicked)
  const e = openTake(o);
  return !!e && (e.snap ? a.args.mode === 'snap' : a.args.mode !== 'snap');
}
const mapLabel = (id) => 'Map ' + id;                           // (also 'Map T1')
const stepSource = (e, mapId) => { const s = incomeSource(e, mapId); return /^Map /.test(s) ? s + ' bonus' : s; };          // (the prompt text names the map's bonus: "(Map T1 bonus)"; the buttons keep the short "Map T1")
function incomeSource(e, mapId) {
  if (e.source && /^[ASPF]\d{3}$/.test(e.source)) return cardName(e.source);
  if (e.kind === 'income_appeal') return 'Appeal';
  if (e.kind === 'income_kiosk') return 'Kiosk';
  if (e.kind === 'income_sponsor' && e.income) return e.income.name;
  if (e.kind === 'income_map' || e.source === 'map' || /^map\d/.test(String(e.source || '')) || (e.kind === 'take' && !e.snap)
      || ['marketing', 'slot1', 'pouch', 'cut_down', 'reveal'].includes(e.kind)) return mapLabel(mapId);          // (the map's own income: its ability or its 4th income bonus; T1's card)
  return 'Bonus';                                                                                     // (the income bonuses every map has: Snapping, the size-2 enclosure, 5 money)
}
function incomeIcon(e) {
  const img = (id) => { if (!id) return null; const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; return i; };
  if (e.income) return amountIcon(e.income.res === 'xtoken' ? 'xtoken' : e.income.res, e.income.n);
  if (e.kind === 'gain') return amountIcon(e.res, e.n || 1);
  if (e.kind === 'take') return img(ICON_IDS[e.snap ? 'bonus:Snapping' : 'bonus:take-in-range-or-deck']);
  if (e.kind === 'build') return img(ICON_IDS['bonus:' + (e.type || '')]);
  if (e.kind === 'reveal' && S.iconNames && S.iconNames.hunter) { const w = el('span', 'incnum'); w.append(img(S.iconNames.hunter), el('i', '', String(e.x || ''))); return w; }          // (map 13: Hunter 4, the number on the icon)
  const id = { slot1: 'bonus:Clever', pouch: 'bonus:Pouch', marketing: 'bonus:bonus-sponsor', cut_down: 'bonus:cut-down' }[e.kind];
  return id ? img(ICON_IDS[id]) : null;
}
// Undo / Restart of a card take's menu in the fork (owner 2026-12-05). Undo: one step back (a take not done yet: back to the income list, the incomes already taken stay; a card
// taken from the display: the take is taken back and the menu is open again). Restart: back to the start of this player's break income, every income taken back, never over
// a draw from the deck (that cannot be taken back: the take ends at once). The fork steps back itself (`takeBack`); live play and the sandbox send the engine's undo_last /
// restart_turn (engine/turns.py: each player's break income has a checkpoint of its own). In the income list itself there is no Undo / Restart.
const floorStep = () => (FORK && !PLAY && !SANDBOX ? S.forkAt : 0) || 0;
const prevMain = (k) => { k--; while (k >= floorStep() && S.replay.steps[k].sub) k--; return k; };
// The steps one click on "All" made (takeAllMoney marks them `allGroup`) are ONE decision: Undo takes them all back. `allRunStart(k)`: the first step of the run that ends at step k
// (null: step k is not part of a run); `allRunSize(k)`: how many moves it is (the engine's undo_last takes back one move each).
function allRunStart(k) {
  const g = S.replay.steps[k] && S.replay.steps[k].allGroup;
  if (!g) return null;
  let j = k;
  while (j - 1 >= floorStep() && S.replay.steps[j - 1].allGroup === g) j--;
  return j;
}
export const allRunTarget = (k) => { const j = allRunStart(k); return j === null ? null : prevMain(j); };          // (fork.js `takeBack`: Undo of the end of a run goes to the step before it)
const allRunSize = (k) => { const j = allRunStart(k); return j === null ? 1 : S.replay.steps.slice(j, k + 1).filter((x) => !x.sub && !x.log_only).length; };          // (live play: the log's lines are steps too, not moves)
// Undo's target (owner 2026-12-17, "Automatic moves and Undo - verified findings.md" F2 / F3 / F6): the newest step before step `k` where the PLAYER decided: the move before, or
// the step before a run of moves the page played or opened by itself (`allRunTarget`). null when the way back would cross a move that cannot be taken back (`irreversible`: a draw,
// a reveal; live play marks it from the move's preview, play.js `playLive`) or the fork point: then there is nothing of the player's own to take back and Undo is off.
export function undoTarget(k) {
  if (k < 0 || k >= S.replay.steps.length) return null;
  const run = allRunTarget(k), p = prevMain(k), t = run !== null && run < p ? run : p;
  if (t < floorStep()) return null;
  for (let j = t + 1; j <= k; j++) if (S.replay.steps[j].irreversible) return null;
  return t;
}
// the engine moves an Undo of the newest step takes back (live play, sandbox: one `undo_last` each); 0 = no Undo
export const undoMoves = (k = S.replay.steps.length - 1) => { const t = undoTarget(k); return t === null ? 0 : S.replay.steps.slice(t + 1, k + 1).filter((x) => !x.sub && !x.log_only).length; };
// a step the page acted on by itself: inside a run of automatic moves, not its last step (there the player decides). A Restart never stops on one (fork.js `turnTargets` here).
const nextMain = (k) => { k++; while (k < S.replay.steps.length && S.replay.steps[k].sub) k++; return k; };
export const autoStep = (k) => { const g = S.replay.steps[k] && S.replay.steps[k].allGroup, n = nextMain(k); return !!g && n < S.replay.steps.length && S.replay.steps[n].allGroup === g; };
// Undo / Restart with the engine (live play, sandbox: `undo_last` / `restart_turn`). The position they lead back to is HELD (`S.autoHold`): nothing on it is played by itself,
// so an Undo of a move the page played for the player is not played again at once (owner 2026-12-17, "Automatic moves and Undo - verified findings.md" F1). The position
// arrives inside `playFork` (fork.js `commitSteps`, play.js `pushLive`), whose `markAutoRun` used to clear the hold before it was set: `rewinding` keeps it while the rewind runs,
// and the automatic ticks (`soleTarget`, `tickAuto`) wait. (The fork's own Undo / Restart, fork.js `takeBack`, sets the hold before it draws: not concerned.)
let rewinding = false;
async function heldRewind(a) {                                                // one undo_last / restart_turn; true when its position has arrived (live play: the view may come a moment later)
  const n = S.replay.steps.length;
  await playFork(a);
  if (S.replay.steps.length <= n) await moveCame(n, PLAY ? 8000 : 0);
  return S.replay.steps.length > n;
}
// Undo: one engine move each, so the moves of a run (a click on "All", a move played by itself with the move before it) are taken back one after the other; the bar stays busy meanwhile
export async function undoLast(a0) {
  if (S.incomeAllRun || rewinding) return;
  const count = undoMoves(S.replay.steps.length - 1);          // (back to the player's own decision, never past a move that cannot be taken back: 0 = nothing of the player's own, the button is off)
  if (!count) return;
  S.incomeAllRun = true; rewinding = true;
  try {
    for (let i = 0; i < count; i++) {
      const a = i ? engineRewind('undo_last') : a0;
      if (!a || !(await heldRewind(a))) break;
    }
  } finally { rewinding = false; S.incomeAllRun = false; S.autoHold = S.replay.steps.length - 1; render(); }          // (the newest step, not the one on show: a takeback with several lines could still be passing)
}
// Restart (live play, sandbox): the engine goes back to the start of the turn, or to just after the last move that cannot be taken back. While it arrives nothing is played by
// itself (`rewinding`); then the page acts on it as it did going forward (a lone button, an automatic bonus, an effect that can do nothing): the steps it played by itself were
// never the player's, and holding them showed buttons the player never saw (owner 2026-12-17). The fork's Restart (`turnTargets`) goes to a step where the player decided.
export async function restartHeld(a) {
  if (!a || S.incomeAllRun || rewinding || S.forkBusy) return;
  S.incomeAllRun = true; rewinding = true;
  try { await heldRewind(a); } finally { rewinding = false; S.incomeAllRun = false; S.autoHold = -1; S.autoOne = -1; render(); }
}
function incomeStart(seat, from) {
  let j = from;
  for (let k = prevMain(from); k >= S.forkAt; k = prevMain(k)) {
    if (S.replay.steps[j].irreversible) break;                                    // (the move into j cannot be taken back)
    const ok = S.replay.steps[k].options;
    if (!incomeBarOn(ok) || ok.seat !== seat) break;
    j = k;
  }
  return j;
}
const takeBackLocal = () => FORK && !PLAY && !SANDBOX;
const engineRewind = (kind) => forkActs((a) => a.kind === kind)[0] || null;              // (live play / sandbox: the engine's undo_last / restart_turn, when it offers them)
function incomeTurnButtons(bar, seat, undo, from) {
  const u = el('button', 'turnbtn undo', 'Undo'), r = el('button', 'turnbtn restart', 'Restart');
  u.type = r.type = 'button';
  u.onclick = undo;
  if (takeBackLocal()) {
    const target = incomeStart(seat, from);
    r.disabled = target >= S.step;
    r.onclick = () => { S.takeOpen = null; takeBack(target); };
  } else {
    const a = engineRewind('restart_turn');
    r.disabled = !a || S.forkBusy;
    r.onclick = () => { if (!a || S.forkBusy) return; restartHeld(a); };          // (the open take closes with the step that arrives, playback.js: closing it here showed the income list while the restart was pending)
  }
  bar.append(u, r);
  return u;
}

// The break's money incomes (owner 2026-12-05): appeal, kiosk, the map's money income, a sponsor that pays only money, the 5 money income bonus. They have no buttons of their
// own: "[money total] All" (the rightmost income button) takes them one after the other, each as its own step, at the animation speed (the bar shows each step's line,
// bar-pass.js); its arrow opens a list to take one of them. Undo takes back one income at a time.
const MONEY_INCOMES = new Set(['income_appeal', 'income_kiosk', 'income_map', 'income_sponsor']);
const incomeAct = (e) => { const acts = forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index); return acts.length === 1 ? acts[0] : null; };
function moneyIncomes(o) {
  return (o.effects || []).filter((e) => ((MONEY_INCOMES.has(e.kind) && e.income && e.income.res === 'money') || (e.kind === 'gain' && e.res === 'money')) && incomeAct(e));
}
const moneyOf = (e) => (e.income ? e.income.n : e.n || 0);
// After `playFork`: waits for the step it makes (live play: it can come with the push a moment later). A move that was not played (a warning answered with Cancel, an error:
// `S.notPlayed`, fork.js / play.js) makes none: no wait, and nothing plays by itself on this step, else the declined move would come back at once.
async function moveCame(n, ms = 20000) {
  await waitFor(() => S.notPlayed || (S.replay.steps.length > n && !S.forkBusy), ms);
  if (S.notPlayed && S.replay.steps.length <= n) S.autoHold = S.step;
}
const waitFor = (ok, ms) => new Promise((res) => { const t0 = performance.now(); const f = () => (ok() || performance.now() - t0 > ms ? res() : setTimeout(f, 60)); f(); });
async function takeAllMoney(seat) {
  if (S.incomeAllRun || S.forkBusy) return;
  S.incomeAllRun = true; S.incomeMenu = false; holdAuto = true;
  const run = Math.random(), mark = (from) => { for (let i = from; i < S.replay.steps.length; i++) S.replay.steps[i].allGroup = run; };          // (the steps of this run: Undo takes all of them back, `allRunStart`)
  try {
    for (let guard = 0; guard < 40; guard++) {
      const o = S.replay.steps[S.step].options;
      if (S.step !== S.replay.steps.length - 1 || !incomeBarOn(o) || o.seat !== seat) break;
      const e = moneyIncomes(o)[0];
      if (!e) break;
      const n = S.replay.steps.length;
      await playFork(incomeAct(e));
      await moveCame(n);          // (live play: the step arrives with the push)
      if (S.replay.steps.length <= n) break;
      mark(n);
      autoplayOn();          // (from the first income on only the lines of the incomes show, one after the other; the break's bar comes back when all are taken)
      await waitFor(() => !passBusy(), 20000);                                       // (the bar shows the step's line first: its time follows the animation speed)
    }
  } finally { S.incomeAllRun = false; holdAuto = false; autoplayOff(); render(); }
}
// The last income of the break is a money income (the others were taken by hand: "All" with one income left is no choice): it is taken by itself, once per step (`S.autoOne`; after Undo
// `S.autoHold` nothing fires and the button stays), as one run with the move before it (one Undo takes both back), owner 2026-12-12. Not for an income that asks something.
let lastIncTimer = 0;
function scheduleLastIncome(seat) { clearTimeout(lastIncTimer); lastIncTimer = setTimeout(() => tickLastIncome(seat), 60); }
function tickLastIncome(seat) {
  const step = S.step, o = (S.replay.steps[step] || {}).options;
  const e = o && incomeBarOn(o) && o.seat === seat ? moneyIncomes(o)[0] : null;
  const only = !!e && moneyIncomes(o).length === 1 && (o.effects || []).filter((x) => !/^income_/.test(x.kind) || x === e).length === 1;
  if (!FORK || step !== S.replay.steps.length - 1 || S.autoHold === step || S.autoOne === step || S.incomeAllRun || !only) { queued = -1; release(); return; }
  if (S.forkBusy || passBusy() || S.placement || (S.takeOpen !== null && S.takeOpen !== undefined)) { scheduleLastIncome(seat); return; }
  S.autoOne = step; firing = step; queued = -1;
  const len = S.replay.steps.length, group = S.replay.steps[step].allGroup || Math.random();
  playFork(incomeAct(e));
  if (!S.forkBusy) { autoplayOff(); return; }
  if (step > floorStep()) S.soleRun = { len, group, from: step };          // (the step it follows and the income form ONE run, markAutoRun joins them)
}
function allIncomeButton(moneys, seat, mapId) {
  const wrap = el('span', 'abtn incbtn incsplit');
  const main = el('button', 'incall');
  main.type = 'button';
  main.append(amountIcon('money', moneys.reduce((t, e) => t + moneyOf(e), 0)) || el('b', '', '$'), el('b', '', 'All'));
  main.setAttribute('aria-label', 'Take all money income');
  main.onclick = (ev) => { ev.stopPropagation(); takeAllMoney(seat); };
  wrap.append(main);
  if (moneys.length > 1) {
    const arrow = el('button', 'incarrow');
    arrow.type = 'button'; arrow.setAttribute('aria-label', 'Take one income');
    arrow.append(el('span', 'chev'));
    arrow.onclick = (ev) => { ev.stopPropagation(); S.incomeMenu = !S.incomeMenu; render(); };
    wrap.append(arrow);
    if (S.incomeMenu) {
      const menu = el('div', 'incmenu');
      for (const e of moneys) {
        const r = el('button', 'incrow');
        r.type = 'button';
        const ic = el('span', 'incrowicon'); ic.append(amountIcon('money', moneyOf(e)) || el('b', '', String(moneyOf(e))));
        r.append(ic, el('b', '', incomeSource(e, mapId)));
        r.onclick = (ev) => { ev.stopPropagation(); if (!S.forkBusy && !S.incomeAllRun) playFork(incomeAct(e)); };
        menu.append(r);
      }
      wrap.append(menu);
    }
  }
  return wrap;
}
if (typeof document !== 'undefined') document.addEventListener('click', (ev) => { if (S.incomeMenu && !(ev.target.closest && ev.target.closest('.incsplit'))) { S.incomeMenu = false; render(); } });
function incomeBar(bar, st, o, seat) {
  const who = el('span', 'who', seatName(seat));
  who.style.color = seatText(seat);
  const mapId = (st.players[seat] || {}).map_id;
  for (const a of forkActs((x) => x.kind === 'take_cards' || (x.kind === 'place_building' && !x.args.move) || x.kind === 'undo_last' || x.kind === 'restart_turn')) S.forkClaimed.add(a);          // (the takes and the enclosure have their income button, Undo / Restart are the take menu's: no generic buttons for them)
  const eff = openTake(o);
  if (eff) {                                                                      // a card take was opened (BGA's view): "must take 1 card from deck or display (Science Lab)", the deck button
    const src = stepSource(eff, mapId);                                         // in Confirm's dark blue ("[draw icon] from deck"), the display cards it may take (the others greyed out, shared.js); Cancel
    const deckActs = eff.snap ? [] : forkActs((a) => a.kind === 'take_cards' && a.args.mode === 'deck');
    const fromDisplay = forkActs((a) => a.kind === 'take_cards' && a.args.card && takeAllowed(a)).length > 0;
    const verb = skippable(eff) ? 'may' : 'must', where = [deckActs.length ? 'deck' : '', fromDisplay ? 'display' : ''].filter(Boolean).join(' or ');
    if (eff.snap) bar.append(...snapPrompt(seat, verb));          // (BGA's "Snapping: You must snap one card", the same line with a card selected; owner 2026-12-09)
    else bar.append(who, el('b', '', ' ' + verb + ' take 1 card from ' + (where || 'display') + ' (' + src + ')'));
    const selKey = [...cardMarks].map((m) => /^display#(\d+)$/.exec(m)).filter(Boolean).map((x) => (st.display || [])[+x[1]])[0];
    const selAct = selKey ? forkActs((a) => a.kind === 'take_cards' && a.args.card === selKey && takeAllowed(a))[0] : null;
    const unselect = () => { for (const m of [...cardMarks]) if (/^display#/.test(m)) cardMarks.delete(m); };
    if (selAct) {                                                                 // a display card is selected (BGA): Confirm takes it, Cancel only unselects it; the deck button and Pass wait until then
      const c = el('button', 'forkmove forkconfirm', 'Confirm');
      c.type = 'button'; c.disabled = S.forkBusy;
      c.onclick = () => { if (S.forkBusy) return; playFork(selAct); };          // (the selection stays until the step changes: clearing it here redrew the bar without the seal class while the card still showed its mark, a green check for a moment)
      const x = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      x.type = 'button';
      x.onclick = () => { unselect(); render(); };
      bar.append(c, x);
      incomeTurnButtons(bar, seat, () => { S.takeOpen = null; unselect(); render(); }, S.step);
      for (const a of forkActs((y) => y.kind === 'choose_effect' || y.kind === 'skip_effect')) S.forkClaimed.add(a);
      return;
    }
    if (deckActs.length) {
      const a = deckActs.find((x) => (x.args.count || 1) === 1) || deckActs[0];
      const d = el('button', 'turnbtn confirm incdeck');
      d.type = 'button'; d.disabled = S.forkBusy;
      const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:take-in-range-or-deck']); i.alt = '';
      d.append(i, el('span', '', 'Draw from deck'));
      d.setAttribute('aria-label', 'Draw 1 card from the deck');
      d.onclick = () => { if (!S.forkBusy) playFork(a); };
      bar.append(d);
    }
    const skip = forkActs((x) => x.kind === 'skip_effect' && x.args.index === eff.index)[0];
    if (skip) { const pb = el('button', 'forkmove passbtn', 'Pass'); pb.type = 'button'; pb.disabled = S.forkBusy; pb.onclick = () => { if (!S.forkBusy) playFork(skip); }; bar.append(pb); }
    const close = () => { S.takeOpen = null; for (const m of [...cardMarks]) if (/^display#/.test(m)) cardMarks.delete(m); render(); };
    incomeTurnButtons(bar, seat, close, S.step);
    for (const a of forkActs((x) => x.kind === 'choose_effect' || x.kind === 'skip_effect')) S.forkClaimed.add(a);          // (only this take: the other incomes wait, no buttons for them)
    return;
  }
  const placing = S.placement && !S.placement.move ? (o.effects || []).find((e) => e.kind === 'build' && e.type === S.placement.type) : null;
  if (placing) {                                                                  // the free enclosure is being placed: its own prompt (the placement controls and Skip follow, fork.js); Cancel
    const t = String(placing.type || ''), m = /^size-(\d)$/.exec(t);
    bar.append(who, el('b', '', ' ' + (skippable(placing) ? 'may' : 'must') + ' place ' + (m ? 'a size-' + m[1] + ' enclosure' : 'a ' + t.replace(/-/g, ' '))));          // (no source: owner 2026-12-05; the ✓ on the zoo map places it)
    const skip = forkActs((x) => x.kind === 'skip_effect' && x.args.index === placing.index)[0];          // the take menu's buttons: Pass, Undo (= back to the list), Restart
    if (skip) { const pb = el('button', 'forkmove passbtn', 'Pass'); pb.type = 'button'; pb.disabled = S.forkBusy; pb.onclick = () => { if (!S.forkBusy) playFork(skip); }; bar.append(pb); }          // (the placement stays until the step changes, playback.js: clearing it here brought the income list back, with the size-2 button, for as long as the move took)
    incomeTurnButtons(bar, seat, () => { S.placement = null; render(); }, S.step);
    for (const a of forkActs((x) => x.kind === 'choose_effect' || x.kind === 'skip_effect')) S.forkClaimed.add(a);          // (no generic Skip / effect buttons beside them)
    return;
  }
  bar.append(who);
  const buttoned = [];
  const moneys = moneyIncomes(o);                                                 // the money incomes: only in the All button's dropdown (owner 2026-12-05)
  for (const a of forkActs((x) => x.kind === 'choose_effect' && moneys.some((e) => e.index === x.args.index))) S.forkClaimed.add(a);
  const focusOn = (o.effects || []).some((x) => x.focus);                    // (an income led to a decision, e.g. a track bonus: only it is shown, the other incomes wait; engine/order.py)
  for (const e of o.effects || []) {
    if (moneys.includes(e) || (focusOn && !e.focus)) continue;
    let b = null;
    if (e.kind === 'take') {
      if (!forkActs((a) => a.kind === 'take_cards' && (e.snap ? a.args.mode === 'snap' : a.args.mode !== 'snap')).length) continue;
      b = el('span', 'abtn deckbtn choosable');
      b.onclick = () => { if (S.forkBusy) return; S.takeOpen = e.index; S.forkDockStep = -1; render(); };
    } else if (e.kind === 'build') {
      const pa = forkActs((a) => a.kind === 'place_building' && !a.args.move && a.args.type === e.type);
      if (!pa.length) continue;
      b = el('span', 'abtn deckbtn choosable');
      b.onclick = () => { if (S.forkBusy) return; S.placement = { seat: pa[0].player, type: e.type, extra: false, move: false, x: null, y: null, rot: 0 }; render(); };
    } else {
      b = effectButton(e);
      if (!b) continue;
      if (b.classList.contains('tilebtns')) { bar.append(b); buttoned.push(e); continue; }
    }
    const icon = incomeIcon(e);
    if (icon) { const src = incomeSource(e, mapId); b.replaceChildren(...(src === 'Bonus' ? [icon] : [icon, el('b', '', src)])); }          // (the common bonuses, Snapping and the size-2 enclosure, are icon only: owner 2026-12-05)
    b.classList.add('incbtn', 'incomebtn');          // (`incomebtn`: the break income buttons stay light grey, every other effect button is blue, owner 2026-12-12)
    bar.append(b); buttoned.push(e);
  }
  if (moneys.length) { bar.append(allIncomeButton(moneys, seat, mapId)); buttoned.push(...moneys); }          // (the rightmost income button, before Undo / Restart)
  if (FORK && moneys.length === 1 && buttoned.length === 1 && !S.incomeAllRun) { queued = S.step; autoplayOn(); scheduleLastIncome(seat); }          // (the last income left is a money income: nothing to choose, it is taken by itself; owner 2026-12-12)
  let undo, can;                                                                  // the income list's Undo: the last income taken in this player's break (none taken, or a deck draw since: greyed out); Restart as in a take's menu
  if (takeBackLocal()) { const run = allRunStart(S.step), prev = run === null ? prevMain(S.step) : prevMain(run); can = incomeStart(seat, S.step) < S.step; undo = () => { if (!can) return; S.takeOpen = null; takeBack(prev); }; }          // (a run of "All" is taken back as a whole)
  else {
    const a0 = engineRewind('undo_last');
    can = !!a0 && !S.forkBusy;
    undo = () => { if (!a0 || S.forkBusy) return; S.takeOpen = null; undoLast(a0); };
  }
  incomeTurnButtons(bar, seat, undo, S.step).disabled = !can || !!S.incomeAllRun;
  if (S.incomeAllRun) for (const n of bar.querySelectorAll('.turnbtn, .incbtn, .abtn')) { n.disabled = true; n.classList.add('busy'); }
  who.after(el('b', '', effectWords(buttoned)));
  if (deadSkip(o)) { autoplayOn(); scheduleAuto(); }          // (map 7's Pouch income with an empty hand, nothing else left: passed by itself)
}
// The words of the effects prompt (owner 2026-12-15): the 16 reputation bonus (bonus or 1 appeal) "must choose an effect", the Marine Research Expedition (Scuba Dive 3 or Expedition)
// "may choose an effect"; otherwise "may resolve an effect" when every effect with a button can be passed, else "must choose an effect".
function effectWords(buttoned) {
  if (buttoned.some((e) => e.kind === 'rep_bonus')) return ' must choose an effect';
  if (buttoned.some((e) => e.kind === 'expedition')) return ' may choose an effect';
  if (buttoned.length === 1 && buttoned[0].kind === 'take_tile') return (skippable(buttoned[0]) ? ' may' : ' must') + ' choose a ' + (buttoned[0].tile === 'partner' ? 'partner zoo' : 'university');
  return buttoned.length && buttoned.every(skippable) ? ' may resolve an effect' : ' must choose an effect';
}
// The bonus pentagon alone as a button picture (the worker / upgrade choice of 2 conservation and the Upgrade effect, BGA's look: no text; owner 2026-12-09, mock option A)
function effectButton(e) {
  if (blockedEnlarge(e)) { const ob = el('span', 'abtn deckbtn incbtn off'); ob.append(el('b', '', cardName(e.source))); return ob; }          // (Conference on Australia with nothing to enlarge: faded, unclickable)
  if (deadEffect(e)) return null;          // (Sunbathing / Pouch / Glide with an empty hand: nothing to choose, no button)
  if (isAutoBonus(e, (S.replay.steps[S.step] || {}).options)) return null;          // (resolved by itself: no button)
  if (e.kind === 'gain' && AUTOMATIC_GAINS.has(e.res) && !(FORK && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index).length)) return null;       // (a money / X token gain that happens by itself has no button; one the player has to collect does)
  if (e.kind === 'build' && FORK && /^Crane:/.test(e.name || '')) {                 // BDW2: the enclosure next to the crane may be repositioned, in any order with the animal's ability and gains
    const moves = forkActs((a) => a.kind === 'place_building' && a.args.move);
    if (!moves.length) return null;
    const cb = el('span', 'abtn deckbtn choosable');
    cb.append(el('b', '', 'Reposition (crane)'));
    cb.onclick = () => {
      S.placement = { seat: moves[0].player, type: moves[0].args.type, extra: false, move: true, x: null, y: null, rot: 0 };
      render();
    };
    return cb;
  }
  if (FORK && e.kind === 'take_tile') {                                           // a free university / partner zoo (conservation bonus, map 6 / 6a placement bonus...): one icon button per tile, like the association task
    const acts = forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && (a.args.university || a.args.partner));
    if (acts.length) {
      const wrap = el('span', 'tilebtns');
      const groups = new Map();
      for (const a of acts) {
        const key = a.args.university || a.args.partner;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(a);
      }
      for (const [key, list] of groups) {
        const b = el('span', 'abtn deckbtn tilebtn');
        const i = tilePic(key);
        b.append(i);
        bindActs(b, list);                                                        // (a university of any science: the menu of its categories)
        wrap.append(b);
      }
      return wrap;
    }
  }
  if (FORK && e.kind === 'rep_bonus') {                                         // Marine Worlds, at 15 reputation: the bonus on the 16 space, or 1 appeal and the bonus stays (asked every time; owner 2026-12-01: one "Rep Bonus" button took the bonus without asking)
    const takes = forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && 'rep_bonus' in a.args);
    const skip = forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index);
    if (takes.length) {
      const wrap = el('span', 'tilebtns');
      const opt = ((curState().conservation_options || {})['99'] || [])[takes[0].args.rep_bonus];          // the bonus on the 16 space: its yellow pentagon alone, as the track shows it (owner 2026-12-15)
      const [name] = opt ? Object.keys(opt) : [];
      const pent = name ? bonusTile(name, opt[name], { edge: 2.2, shadow: 2 }) : null;
      const t = el('span', 'abtn deckbtn rep16btn');
      if (pent) { pent.classList.add('rep16pent'); t.append(pent); }
      t.append(el('b', '', 'Reputation'));          // (the source, as on the grey button; owner 2026-12-15)
      wrap.append(bindActs(t, takes));
      if (skip.length) {                                                          // 1 appeal instead: grey, the appeal icon with 1 and "Reputation bonus"
        const s = el('span', 'abtn deckbtn incbtn incomebtn rep16skip');
        const a = amountIcon('APPEAL', 1);
        if (a) s.append(a);
        s.append(el('b', '', 'Reputation'));
        wrap.append(bindActs(s, skip));
      }
      return wrap;
    }
  }
  // Marketing (owner 2026-12-01): a marketing placement bonus and a Marketing waiting to be used were two "Marketing" buttons, and the first only turned the bonus into
  // another Marketing. Now the bonus's button is the only one: it opens the choice of the sponsor at once (the Marketing that waits, else the bonus is taken first and the
  // choice opens with the next step, `S.autoMarket`, fork.js).
  if (FORK && (e.kind === 'pbonus' || e.kind === 'marketing') && marketingPair()) {
    const { bonus, market } = marketingPair();
    if (e !== bonus) return null;
    const b = el('span', 'abtn deckbtn choosable');
    const id = ICON_IDS['bonus:bonus-sponsor'];
    if (id) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28; b.append(i); }
    b.append(el('b', '', 'Marketing'));
    const take = forkActs((a) => a.kind === 'choose_effect' && a.args.index === bonus.index);
    b.onclick = () => {
      if (S.forkBusy) return;
      if (market) { S.marketMode = market.index; S.forkDockStep = -1; refreshBar(); renderDock(curState()); }
      else if (take.length) { S.autoMarket = S.step + 1; playFork(take[0]); }
    };
    for (const a of take) S.forkClaimed.add(a);
    return b;
  }
  if (e.kind === 'bonus_animal') {                                               // map T2's placement bonus: its icon and "Play an animal"; the click opens the choice in the hand (fork.js)
    const ab = el('span', 'abtn deckbtn incbtn');
    const ai = el('img', 'icon'); ai.decoding = 'sync'; ai.src = iconUrl(e.type); ai.alt = ''; ai.height = 28;
    ab.append(ai, el('b', '', 'Play an animal'));
    if (FORK && bonusAnimalActs(e.index).length) { ab.classList.add('choosable'); ab.onclick = () => { if (S.forkBusy) return; S.pickOpen = e.index; S.forkDockStep = -1; render(); }; }
    return ab;
  }
  if (e.kind === 'take' || e.kind === 'build') return null;                      // shown as the deck button / the pieces
  const showAct = FORK && ['adapt', 'search_discard', 'scavenge', 'assertion'].includes(e.kind) ? forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && a.args.reveal)[0] : null;
  if (showAct) {                                                                 // (a game played in the page: the cards are shown by a move of their own, which cannot be taken back; the choice opens after it, reveal.js)
    const sb = el('span', 'abtn deckbtn choosable', '');
    if (e.kind === 'adapt' && e.source === 'map12') sb.append(bonusPic('adapt', e.n || 1));
    const aic = animalIcon(e);
    if (aic) { sb.classList.add('incbtn'); sb.append(aic); }          // (an animal's Adapt / Resistance / Scavenging: grey, with its icon)
    sb.append(el('b', '', e.kind === 'adapt' ? (e.keep_hand ? 'Resistance' : 'Adapt') : e.kind === 'scavenge' ? scavName(e) : e.kind === 'assertion' ? 'Assertion' : 'Horse Whisperer'));
    sb.onclick = () => { if (!S.forkBusy) playFork(showAct); };
    S.forkClaimed.add(showAct);
    return sb;
  }
  if (FORK && (e.kind === 'adapt' || e.kind === 'search_discard' || (e.kind === 'scavenge' && Array.isArray(e.cards) && e.cards.length)) && lbHeld(S.replay.steps[S.step].options || {}, e)
      && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && (Array.isArray(a.args.discard) || a.args.card || a.args.keep !== undefined)).length) {          // (another decision is waiting: the lightbox opens from this button, not by itself)
    const lb = el('span', 'abtn deckbtn choosable', '');
    const lic = animalIcon(e);
    if (lic) { lb.classList.add('incbtn'); lb.append(lic); }
    lb.append(el('b', '', e.kind === 'adapt' ? (e.keep_hand ? 'Resistance' : 'Adapt') : e.kind === 'scavenge' ? scavName(e) : 'Horse Whisperer'));
    lb.onclick = () => { if (!S.forkBusy) { S.assertOpen = e.index; refreshBar(); } };
    return lb;
  }
  if (FORK && e.kind === 'search_discard' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && a.args.card).length) return null;       // (Horse Whisperer: the animal is taken in the lightbox, reveal.js `horseFork`)
  if (FORK && e.kind === 'adapt' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && Array.isArray(a.args.discard)).length) return null;       // (Adapt: the cards are discarded in the lightbox, reveal.js `adaptFork`)
  if (/^income_/.test(e.kind) && FORK && e.income) {                              // the break income: the source and what it pays ("Appeal: 16 money")
    const b = el('span', 'abtn deckbtn');
    const icon = amountIcon(e.income.res === 'xtoken' ? 'xtoken' : e.income.res, e.income.n);
    b.append(el('b', '', e.income.name + ':'), icon || el('b', '', ' ' + e.income.n + ' ' + e.income.res));
    return bindActs(b, forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index));
  }
  if (/^income_/.test(e.kind)) return null;                                      // the incomes of a break are paid by themselves (BGA shows them as log lines, not as a choice)
  if (FORK && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e) && Array.isArray(a.args.cards)).length && !CARD_PICKS.has(e.kind)) return null;       // (the cards are chosen in the hand: see forkBar; Sunbathing / Glide / Shark Attack have a button that opens the choice)
  const noMoveIn = FORK && e.kind === 'move_in' && !forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index).length;       // (a special enclosure with no animal of the zoo that could move in)
  const b = el('span', 'abtn deckbtn' + (e.enabled === false || noMoveIn ? ' off' : ''));          // (enabled: false = a button the rules do not allow now, e.g. the expedition without a person sponsor)
  const src = e.source && /^[ASPF]\d{3}$/.test(e.source) ? cardName(e.source) : '';
  const pbName = e.kind === 'project_bonus' && e.bonus && e.bonus.type === 'size-2' ? 'Standard enclosure (size-2)'          // (a project's notepad bonus: its own words, the bar has room here; owner 2026-12-09)
    : (e.kind === 'pbonus' || e.kind === 'project_bonus') && e.bonus ? placementBonusName(e.bonus) : '';              // (one of several placement bonuses of the building just placed)
  const SEARCH_ICON = { bird: ['Bird', 'r2c3'], herbivore: ['Herbivore', 'r2c4'], predator: ['Predator', 'r2c5'], primate: ['Primate', 'r2c6'], reptile: ['Reptile', 'r2c7'], marine: ['Sea animal', 'r2c8'] };
  if (e.reef && ICON_IDS.reef) {                                             // a Reef Dweller effect: "coral icon: the bonus", without the animal it comes from
    b.classList.add('reefbtn');          // (its own turquoise, owner 2026-12-13)
    const ri = el('img', 'icon'); ri.decoding = 'sync'; ri.src = iconUrl(ICON_IDS.reef); ri.alt = 'Reef'; ri.height = 28;
    const bonus = e.kind === 'gain' ? amountIcon(e.res, e.n || 1) : null;
    b.append(ri, el('b', '', ':'), bonus || el('b', '', e.name || EFFECT_TEXT[e.kind] || e.kind.replace(/_/g, ' ')));
  } else if (e.kind === 'donation') {                                          // Publications' donation: the owner's donation icon and "Donation", as the Association's button (fork.js)
    const dn = el('img', 'icon donateicon'); dn.decoding = 'sync'; dn.src = '/icons/donation.webp'; dn.alt = ''; dn.height = 30;
    b.append(dn, el('b', '', 'Donation'));
  } else if (e.kind === 'gain') {                                              // a gain the player takes: the income buttons' look (owner 2026-12-09): the counter's icon with the amount, then the name of its source, no "Gain", no brackets
    const ai = amountIcon(e.res, e.n ?? 1);          // (0: Landscape Gardener without a pavilion)
    const second = e.also ? Object.entries(e.also).map(([r, n]) => amountIcon(r === 'x_tokens' ? 'xtoken' : r, n)).filter(Boolean) : [];
    b.classList.add('incbtn');
    if (['appeal', 'reputation', 'conservation', 'xtoken', 'x_tokens', 'x_token'].includes(e.res)) b.classList.add('incomebtn');          // (taking appeal / reputation / conservation / X tokens, the Explorer included: grey like the income buttons, owner 2026-12-13)
    b.append(ai || el('b', '', (e.n ?? 1) + ' ' + e.res));
    if (second.length) { b.classList.add('incpair'); b.append(el('b', '', '|'), ...second); }          // (the Explorer: appeal | money in one button, as on BGA)
    if (e.label || src) b.append(el('b', '', e.label || src));          // (an ability: its name, "3 appeal pack")
  } else if (e.kind === 'slot1') {                                             // Clever: the Cards action's (variant 4: side I pays 2 money, side II is free), an animal's, a bonus's or a map's: the Clever icon, with the price when there is one
    const ai = e.cost > 0 ? amountIcon('money', e.cost) : null;
    const ci = el('img', 'icon'); ci.decoding = 'sync'; ci.src = iconUrl(ICON_IDS['bonus:Clever']); ci.alt = 'Clever'; ci.height = 28;
    if (ai) b.append(el('b', '', 'Pay'), ai, el('b', '', ':'), ci);
    else if (e.cost > 0) b.append(el('b', '', 'Pay ' + e.cost + ' money:'), ci);
    else b.append(ci, ...(isAnimalEffect(e) ? [el('b', '', 'Clever')] : []));          // (an animal's Clever: the icon and its name)
  } else if (SEARCH_ICON[searchCategory(e)]) {        // a targeted search: "Find a {species}" with the species' search icon (a category university; a Management Plan project: its `tag`, owner 2026-12-13)
    const [label, id] = SEARCH_ICON[searchCategory(e)];
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28;
    b.append(el('b', '', 'Find a ' + label.toLowerCase()), i);
  } else if (pbName && e.bonus && amountIcon(e.bonus.type, e.bonus.value)) {            // money / X-token / reputation / appeal: "Gain" + the icon with the amount
    b.append(el('b', '', 'Gain'), amountIcon(e.bonus.type, e.bonus.value));
  } else if (pbName) {
    const id = e.bonus && ICON_IDS['bonus:' + e.bonus.type];
    if (e.bonus && BONUS_PIC.has(e.bonus.type)) b.append(bonusPic(e.bonus.type, e.bonus.value));
    else if (id) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28; b.append(i); }
    const upg = e.bonus && e.bonus.type === 'upgrade-card';
    if (upg) b.classList.add('incbtn');                                  // (the upgrade of a placement bonus, map 11: grey like the other effect buttons and just "Upgrade"; owner 2026-12-09)
    b.append(el('b', '', upg ? 'Upgrade' : e.bonus && e.bonus.type === 'take-in-range-or-deck' ? 'Draw from deck' : pbName));
  } else if ((e.kind === 'wave' || e.kind === 'shark') && e.source === 'map14') {          // the placement bonus of map 14 that is its own effect: the same button (icon + name) as when it is one of several bonuses
    const id = ICON_IDS['bonus:' + (e.kind === 'wave' ? 'wave' : 'shark-attack')];
    if (e.kind === 'wave') b.append(bonusPic('wave'));
    else if (id) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28; b.append(i); }
    b.append(el('b', '', e.kind === 'wave' ? 'Wave' : 'Shark Attack'));
  } else if (e.kind === 'adapt' && e.source === 'map12') {                      // map 12's placement bonus: the pentagon with the Adapt icon
    b.append(bonusPic('adapt', e.n || 1), el('b', '', 'Adapt'));
  } else if (e.kind === 'scavenge' && e.source === 'map') {                     // map T1's placement bonus: the pentagon with the card and the amount
    b.append(bonusPic('Scavenging', e.n || 1), el('b', '', (e.n || 1) > 1 ? 'Scavenging ' + e.n : 'Scavenging'));
  } else if (e.kind === 'gain_worker' && ICON_IDS['bonus:Worker']) {            // the worker of reputation 8, or of Full-throated (an animal: "Full-throated")
    const wi = el('img', 'icon'); wi.decoding = 'sync'; wi.src = iconUrl(ICON_IDS['bonus:Worker']); wi.alt = 'Worker'; wi.height = 28;
    b.classList.add('incbtn');                                           // (grey like the other effect buttons, the icon and the word "Worker"; owner 2026-12-09)
    b.append(wi, el('b', '', e.label || (isAnimalEffect(e) ? 'Full-throated' : 'Worker')));          // (a space of the association board: "3rd Partner zoo", owner 2026-12-10)
  } else if (e.kind === 'continent') {                                          // map 9: "Remove a cube from [continent badge]" (the badge is round)
    b.append(el('b', '', 'Remove a cube' + (e.continent ? ' from' : '')));
    if (e.continent) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = '/badges/' + e.continent + '.webp'; i.alt = e.continent; i.height = 30; i.style.borderRadius = '50%'; b.append(i); }
  } else if (e.kind === 'pay_appeal') {                                          // "[2 money] : [1 appeal]", the icons alone (owner 2026-12-10: no "Pay"; tight colon, `.payappeal` in parkposter.css)
    const pay = amountIcon('money', 2), gain = amountIcon('appeal', 1);
    b.classList.add('payappeal');
    b.append(pay || el('b', '', '2 money'), el('b', '', ':'), gain || el('b', '', '1 appeal'));
  } else if ((e.kind === 'pouch' || e.kind === 'store') && ICON_IDS[e.kind === 'pouch' ? 'bonus:Pouch' : 'bonus:store']) {          // the word and the icon of the ability
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS[e.kind === 'pouch' ? 'bonus:Pouch' : 'bonus:store']); i.alt = ''; i.height = 28;
    const pw = el('b', '', e.kind === 'pouch' ? 'Pouch' : 'Store');
    b.append(...(isAnimalEffect(e) ? [i, pw] : [pw, i]));          // (an animal's Pouch: the icon in front, like the other animal abilities)
  } else if (e.kind === 'threshold_bonus' && [5, 8].includes(Number(e.t)) && amountIcon('conservation', e.t)) {          // the bonus of the 5 / 8 conservation space: its CP icon and "Bonus", not "Conservation bonus" (owner 2026-12-08)
    b.append(amountIcon('conservation', e.t), el('b', '', 'Bonus'));
  } else if (e.kind === 'multiplier') {                                          // the Multiplier icon and its name (owner 2026-12-14, like the other effect buttons)
    const i = el('img', 'icon multicon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:Multiplier']); i.alt = ''; i.height = 28;
    b.append(i, el('b', '', 'Multiplier'));
  } else {
    b.append(el('b', '', plainName(e.name) || (e.kind === 'take_tile' && e.tile ? (e.tile === 'partner' ? 'Partner zoo' : 'University') : EFFECT_TEXT[e.kind]) || e.kind.replace(/_/g, ' ')));
  }
  const pilferStart = FORK && e.kind === 'pilfer' ? forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && a.args.start)[0] : null;
  if (pilferStart) {                                                   // live play: the player of the animal starts the Pilfering (the server warns that it cannot be taken back), then waits for the victim (owner 2026-12-21)
    b.classList.add('choosable');
    b.replaceChildren(...[...b.childNodes].filter((n) => n.tagName === 'IMG'), el('b', '', 'Start Pilfering'));
    b.onclick = () => { if (!S.forkBusy) playFork(pilferStart); };
  } else if (FORK && e.kind === 'multiplier' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && typeof a.args.multiplier === 'string').length) {
    b.classList.add('choosable');                                      // (click it: the action cards to put the token on, see forkBar)
    b.onclick = () => { S.multiplierMode = e.index; refreshBar(); };
  } else if (FORK && (MAP_PICKS.has(e.kind) || (e.kind === 'expedition' && e.option === 'send')) && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e)).length) {
    b.classList.add('choosable');                                      // (click it: the choice opens, see fork.js `bpickBar`)
    b.onclick = () => {
      S.bpick = { kind: e.kind, index: e.index, sel: [], opt: 0 }; S.forkDockStep = -1;
      if (e.kind === 'move_in' || e.kind === 'symbiosis' || e.kind === 'release') showPlayed(forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index)[0].player);          // (the animals are chosen among the played cards)
      render();
    };
  } else if (FORK && e.kind === 'assertion' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && a.args.card).length) {
    b.classList.add('choosable');                                      // (click it: the unused base projects open in the lightbox, reveal.js `forkReveal`)
    b.onclick = () => { S.assertOpen = e.index; refreshBar(); };
  } else if (FORK && e.kind === 'slot1' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && typeof a.args.type === 'string').length) {
    b.classList.add('choosable');                                      // (click it: the action cards to put on slot 1, see forkBar)
    b.onclick = () => { S.slot1Mode = e.index; refreshBar(); };
  } else if (FORK && e.kind === 'threshold2' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e) && (a.args.upgrade || a.args.hire)).length) {
    const mine = forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e) && (a.args.upgrade || a.args.hire));          // 2 conservation: both choices at once, the pentagons alone (worker, upgrade), as on BGA
    const hire = mine.filter((a) => a.args.hire), ups = mine.filter((a) => a.args.upgrade);
    const wrap = el('span', 'tilebtns');
    wrap.style.display = 'contents';
    const tile = (name, text, onclick) => { const t = el('span', 'abtn deckbtn incbtn choosable'), i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:' + name]); i.alt = ''; i.height = 28; t.append(i, el('b', '', text)); t.onclick = () => { if (!S.forkBusy) onclick(); }; wrap.append(t); };          // (the plain icon and its word, like every other effect button: owner 2026-12-10)
    if (hire.length) tile('Worker', 'Worker', () => playFork(hire[0]));
    if (ups.length) tile('upgrade-card', 'Upgrade', () => { if (ups.length === 1) playFork(ups[0]); else { S.thresholdMode = { index: e.index, stage: 'upgrade' }; refreshBar(); } });
    return wrap;
  } else if (FORK && e.kind === 'upgrade' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e) && a.args.upgrade).length) {
    b.classList.add('choosable', 'incbtn');                            // (click it: the action cards to upgrade, see forkBar; grey, the plain icon and "Upgrade" like the 2 conservation choice: owner 2026-12-10)
    const ui = el('img', 'icon'); ui.decoding = 'sync'; ui.src = iconUrl(ICON_IDS['bonus:upgrade-card']); ui.alt = ''; ui.height = 28;
    b.replaceChildren(ui, el('b', '', 'Upgrade'));
    b.onclick = () => { S.thresholdMode = { index: e.index, stage: 'upgrade' }; refreshBar(); };
  } else if (FORK && e.kind === 'marketing' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e) && typeof a.args.card === 'string').length) {
    b.classList.add('choosable');                                      // (click it, then choose the sponsor in the hand: see forkBar)
    b.onclick = () => { S.marketMode = e.index; S.forkDockStep = -1; refreshBar(); renderDock(curState()); };
  } else if (FORK && CARD_PICKS.has(e.kind) && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && Array.isArray(a.args.cards)).length) {
    b.classList.add('choosable');                                      // (click it: the cards to take, see fork.js: Confirm / Cancel)
    b.onclick = () => { S.pickOpen = e.index; S.forkDockStep = -1; render(); };
  } else if (FORK && GATED_PICKS.has(e.kind) && S.pickOpen !== e.index && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index).length) {
    b.classList.add('choosable');                                      // (Digging / rescue / Pouch / Store: click it, then choose the card of the hand or of the display)
    b.onclick = () => { S.pickOpen = e.index; render(); };
  } else if (FORK && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e)).length && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e)).every(cardPickAct)) {
    b.classList.add('choosable');                                      // (select the card in the hand / display, then confirm: see forkBar)
  } else bindActs(b, forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e)));
  if (FORK && e.kind === 'expedition' && e.option === 'scuba' && b.onclick) {      // Marine Research Expedition: choosing Scuba Dive 3 also reveals the 3 cards (owner 2026-12-01: it took a second click on a second "Scuba Dive 3"; fork.js `S.autoReveal`)
    const orig = b.onclick;
    b.onclick = (ev) => { if (S.forkBusy) return; S.autoReveal = { step: S.step + 1, index: e.index }; return orig.call(b, ev); };
  }
  if (FORK && (e.kind === 'pbonus' || e.kind === 'project_bonus') && e.bonus && /^size-\d/.test(String(e.bonus.type || '')) && b.onclick) {          // a bonus that is a building: its placement starts when the button is clicked
    const orig = b.onclick;
    b.onclick = (ev) => { S.autoPlace = String(e.bonus.type); return orig.call(b, ev); };
  }
  if (FORK && (e.kind === 'pbonus' || e.kind === 'project_bonus') && e.bonus && b.onclick && !/^(size-\d|bonus-sponsor)/.test(String(e.bonus.type || ''))) {          // one of several placement bonuses, or a project's bonus among other effects: its choice opens at once (owner 2026-12-06), see `autoOpenBonus`
    const orig = b.onclick, from = S.step;
    b.onclick = (ev) => { if (S.forkBusy) return; S.autoOpen = { from, type: String(e.bonus.type), map: (curState().players[e.player] || {}).map_id }; if (e.bonus.type === 'kiosk') S.autoPlace = 'kiosk'; return orig.call(b, ev); };
  }
  if (isSponsorEffect(e) && e.kind !== 'gain' && e.source && /^S\d{3}$/.test(e.source)) {          // (a sponsor's trigger: its icon and the sponsor's name, not the ability's name)
    const si = sponsorIcon(e);
    b.replaceChildren(...(si ? [si] : []), el('b', '', e.kind === 'expedition' && e.name ? e.name : cardName(e.source)));          // (Marine Research Expedition: its two buttons by what they do, "Scuba Dive 3" and "Expedition")
  }
  const aicon = animalIcon(e);
  if (aicon && !b.querySelector('img, svg')) b.prepend(aicon);          // (the buttons that already carry a picture of their own keep it)
  if (isPlacementEffect(e) || isAnimalEffect(e) || isSponsorEffect(e) || (e.kind === 'project_bonus' && e.bonus && ['size-2', 'Snapping'].includes(e.bonus.type))) b.classList.add('incbtn');          // (a project's size-2 / Snapping bonus too: owner 2026-12-09)
  if ((e.kind === 'pbonus' || e.kind === 'project_bonus') && e.bonus && e.bonus.type === 'take-in-range-or-deck') { b.classList.remove('incbtn'); b.classList.add('keepcase'); }          // (a card take among several bonuses: the button of the normal take prompt, "Draw from deck" as written; owner 2026-12-11)
  if (FORK && e.kind === 'marketing' && isPlacementEffect(e) && !isAnimalEffect(e) && !isSponsorEffect(e)) {          // the Marketing placement bonus: the icon in front and blue like the other placement bonuses' buttons (owner 2026-12-12); a Marketing of an animal / sponsor keeps its grey look
    b.classList.remove('incbtn'); b.classList.add('keepcase');
    if (ICON_IDS['bonus:bonus-sponsor'] && !b.querySelector('img.icon')) { const mi = el('img', 'icon'); mi.decoding = 'sync'; mi.src = iconUrl(ICON_IDS['bonus:bonus-sponsor']); mi.alt = ''; mi.height = 28; b.prepend(mi); }
  }
  if (e.kind === 'project_bonus' && e.bonus && e.bonus.type === 'size-2') b.classList.add('keepcase');          // ("Standard enclosure (size-2)" as written, not title-cased)          // (placement bonuses: BGA's light grey with blue text, the Cancel / Pass / income look; owner 2026-12-05 / 06)
  return b;
}

// One of several placement bonuses was clicked (`S.autoOpen`, set by its button in `effectButton`): the engine turned it into its own effect (Clever -> slot1, Store -> store ...), and
// that effect's view opens by itself, as if its button had been clicked: no second button for the same bonus (owner 2026-12-06). An effect with one move (Wave, Gain a worker) is played.
// `S.autoBack` remembers the step of the bonus list: Cancel in the opened view goes back there (`autoCancel`).
const BONUS_EFFECT = { Clever: 'slot1', store: 'store', Digging: 'digging', 'digging-plain': 'digging', 'take-in-range-or-deck': 'take', Mark: 'mark', Multiplier: 'multiplier', 'extra-shift': 'extra_shift',
  Fac: 'take_tile', 'Partner-Zoo': 'take_tile', adapt: 'adapt', Scavenging: 'scavenge', 'shark-attack': 'shark', wave: 'wave', reputation: 'gain', 'upgrade-card': 'upgrade', 'bonus-sponsor': 'marketing', Snapping: 'take',
  'play-animal-discount': 'bonus_animal', 'play-animal-appeal': 'bonus_animal', 'play-animal-ignore': 'bonus_animal' };          // (Snapping: a project's "1 snap" bonus)
function autoOpenBonus(o, btnOf) {
  const ao = S.autoOpen;
  if (!ao || S.forkBusy) return;
  if (S.step <= ao.from || S.step !== S.replay.steps.length - 1) { if (S.step < ao.from) S.autoOpen = null; return; }
  S.autoOpen = null;
  if (!S.replay.steps.slice(ao.from + 1, S.step).every((x) => x.sub || x.log_only)) return;          // (only the step the click made, after its lines: a later step never opens anything)
  const kind = ao.type === 'Worker' && ao.map === '11' ? 'extra_shift' : BONUS_EFFECT[ao.type];
  const e = kind && [...(o.effects || [])].reverse().find((x) => x.kind === kind && btnOf.has(x));          // (the newest effect of that kind: the one the bonus just made)
  if (!e) return;
  const b = btnOf.get(e);
  if (!b.onclick || b.classList.contains('off')) return;
  const prior = S.replay.steps[ao.from].allGroup, byPage = !!prior && S.replay.steps[ao.from + 1].allGroup === prior;          // (the bonus was the last one left and the page clicked it, `tickSole`: its run goes on, so Undo goes back to the player's own decision, not to the lone bonus; owner 2026-12-17)
  const group = byPage ? prior : Math.random();                               // (the click and the choice in the view are ONE decision for Undo: the `allGroup` run of the break's "All", `markAutoRun`)
  for (let k = ao.from + 1; k <= S.step; k++) S.replay.steps[k].allGroup = group;
  S.autoBack = { step: S.step, from: byPage ? (undoTarget(S.step) ?? ao.from) : ao.from, group };
  if (byPage) S.autoOpened = { step: S.step };                                // (the view is the page's: no Cancel, fork.js `dropAutoCancel`)
  saveFork();
  queueMicrotask(() => { if (S.step === S.autoBack.step && !S.forkBusy) b.onclick(new MouseEvent('click')); });          // (before the page is painted: the bar of this step, with the lone button, is never shown; owner 2026-12-12. Not hidden with `autoplay`: that shows the last log line in its place, which flashed the line of an earlier step)
}
// One decision left (owner 2026-12-06): when the effects bar of the player's newest step has exactly ONE button to click (Undo / Restart and the free actions beside the bar,
// the Harbor's sell and the Unstore button, do not count; a Pass or a second effect does), it is clicked by itself: a choice opens (Store, Digging, Clever, Upgrade ...) or its one move is played
// (a reputation / appeal / conservation gain, a Wave ...; a move that cannot be taken back still asks first). Placement bonuses that resolve by themselves go first. Not in a
// break (the income keeps its buttons). Once per step (`S.autoOne`): a choice closed again with Cancel / Back shows the button; after Undo / Take back (`S.autoHold`) nothing fires.
// The effects whose move draws or reveals cards, takes from the display or changes it: never clicked by themselves, even as the only decision (owner 2026-12-07)
const searchCategory = (e) => e.kind === 'search_category' ? e.category : e.kind === 'tutor' ? (e.tag === 'seaAnimal' ? 'marine' : e.tag) : '';          // (the species a targeted search looks for)
const DRAW_KINDS = new Set(['assertion', 'reveal', 'wave', 'shark', 'take', 'scavenge', 'adapt', 'search_discard', 'search_sponsor', 'search_category', 'tutor', 'ability_draw', 'ability', 'digging', 'magnet', 'expedition', 'waza', 'pilfer']);
const DRAW_BONUSES = new Set(['take-in-range-or-deck', 'wave', 'shark-attack', 'Scavenging', 'adapt', 'Digging', 'digging-plain', 'Snapping']);
const drawsOrShows = (e) => !!e && !opensOnly(e) && (DRAW_KINDS.has(e.kind) || ((e.kind === 'pbonus' || e.kind === 'project_bonus') && !!e.bonus && DRAW_BONUSES.has(String(e.bonus.type))));
// The buttons whose click only opens their own view (nothing is drawn or shown yet: the card is taken / snapped there by its own click): a card bonus's "Draw from deck", a Snapping
// bonus, an animal's Snapping. As the LAST button left they open by themselves like any lone button (owner 2026-12-12: "the last button should already be its own step", e.g.
// Excavation Site's second card bonus once the first card was taken); the take itself still waits for its click.
const opensOnly = (e) => ((e.kind === 'pbonus' || e.kind === 'project_bonus') && !!e.bonus && ['take-in-range-or-deck', 'Snapping'].includes(String(e.bonus.type))) || (e.kind === 'take' && !!e.snap);
let soleTimer = 0;
// A move that is played by itself (a lone forced effect, a placement bonus without a choice) is decided when the bar is drawn, before the page is painted: the bar is not
// shown for that step at all (body class `autoplay`: the bar's last pass line stays, the prompt and its buttons are hidden) until the next step's bar is drawn. Owner 2026-12-07.
let firing = -1;                                                             // the step whose automatic move is being played
export const autoplayOn = () => document.body.classList.add('autoplay');
export const autoplayOff = () => { firing = -1; document.body.classList.remove('autoplay'); };
let holdAuto = false;                                                        // the All income button is taking the incomes one after the other: the bar stays hidden between them (owner 2026-12-07)
let queued = -1;                                                             // the step whose automatic move is waiting (`scheduleAuto`: for the line-by-line pass, a move still in flight): the bar stays hidden for it too
const release = () => { if (!holdAuto && !(firing === S.step && S.forkBusy) && queued !== S.step) autoplayOff(); };          // (nothing is played by itself here: the bar is shown, except while the automatic move of this step is on its way)
function scheduleSole(btnOf) { clearTimeout(soleTimer); soleTimer = setTimeout(() => tickSole(btnOf), 60); }
// The single-button rule is decided at the moment the bar would be seen (owner 2026-12-12: "the lone button flashes, then is resolved"; one rule for every effect, no list of cases):
// when the effects bar is drawn (a microtask, before the paint) and when the move's lines have passed (bar-pass.js `onPassEnd`, the bar comes back in that same task). With a
// target, the bar is hidden (`autoplay`) and, unless something is still busy, the button is clicked at once: a choice opens (its view is drawn before the paint, `tickSole` shows
// the bar again) or its move is played with the bar still hidden. Only when busy (a move in flight, the lines still passing, a placement) the 60 ms tick waits for it.
let soleBtns = null;                                                         // (the buttons of the effects bar drawn last: for the end of the lines' pass)
function soleNow(btnOf) {
  soleBtns = btnOf;
  const t = soleTarget(btnOf);
  if (t) autoplayOn();
  if (t && !S.forkBusy && !passBusy() && !S.placement) { clearTimeout(soleTimer); tickSole(btnOf); return; }
  scheduleSole(btnOf);
}
onPassEnd(() => { if (FORK && soleBtns && [...soleBtns.values()].some((b) => b.isConnected)) soleNow(soleBtns); });
// the one button the rule clicks now, or null (busy states aside: the move of the step before, the bar's pass, a placement). Looked at with the bar shown: while the pass
// or an automatic move hides it (body classes `barpass` / `autoplay`) its buttons would count as hidden.
function soleTarget(btnOf) {
  const step = S.step, bar = $('actionbar');
  if (!FORK || rewinding || !bar || step !== S.replay.steps.length - 1 || S.autoOne === step) return null;
  const held = S.autoHold === step;                                            // (after Undo / a declined warning: nothing is PLAYED by itself, but a button that only opens its view still opens it, see below)
  const o = (S.replay.steps[step] || {}).options;
  if (!o || o.prompt !== 'effects' || o.in_break) return null;
  if ((o.effects || []).some((x) => isAutoBonus(x, o)) || S.autoOpen || (S.autoBack && S.autoBack.step === step)) return null;
  if ((o.effects || []).some((x) => ['adapt', 'search_discard', 'scavenge', 'assertion'].includes(x.kind) && (x.revealed || S.assertOpen === x.index))) return null;          // (a lightbox choice is open, Adapt / Horse Whisperer / Scavenging / Assertion: that is a decision)
  const pill = bar.parentElement || bar, cl = document.body.classList, hid = ['barpass', 'autoplay'].filter((c) => cl.contains(c));
  hid.forEach((c) => cl.remove(c));
  const live = (n) => n.offsetParent !== null && !n.disabled && !n.classList.contains('off') && typeof n.onclick === 'function';
  const decisions = [...pill.querySelectorAll('button, .abtn')].filter((n) => !n.classList.contains('turnbtn') && !n.classList.contains('sellbtn') && live(n));          // (the free actions beside the bar, the Harbor's sale and map 11's Unstore, are no decision: they stay open after the move, until the next player acts)
  hid.forEach((c) => cl.add(c));
  if (decisions.length !== 1 || ![...btnOf.values()].includes(decisions[0])) return null;
  const eff = [...btnOf.entries()].find(([, b]) => b === decisions[0])[0];
  if (held && !MAP_PICKS.has(eff.kind)) return null;          // (Undo back to this step: a lone button that plays a move waits for its click; one that only opens the choice on the map / among the bonuses (the conservation bonus at 5 / 8, Cut Down ...) opens it again, never a lone "5 Bonus" button; owner 2026-12-12)
  if (drawsOrShows(eff)) return null;          // (a safety net, owner 2026-12-07: a move that draws, reveals or takes cards, or changes the display, always waits for its own click)
  return decisions[0];
}
function tickSole(btnOf) {
  const step = S.step, d = soleTarget(btnOf);
  if (!d) { release(); return; }
  if (S.forkBusy || passBusy() || S.placement) { scheduleSole(btnOf); return; }
  S.autoOne = step; firing = step;
  const len = S.replay.steps.length, group = S.replay.steps[step].allGroup || Math.random();
  S.autoOpened = { step };                                                    // (set before the click, whose view is drawn at once: no Cancel back to the lone button nobody saw, fork.js `dropAutoCancel`, owner 2026-12-17 F4)
  d.onclick(new MouseEvent('click'));
  if (!S.forkBusy) { autoplayOff(); return; }                                 // (the click opened a choice: it is shown)
  S.autoOpened = null;                                                        // (the click played a move: no view of the page's)
  if (step > floorStep()) S.soleRun = { len, group, from: step };          // (a move played for the player is no decision of its own: the step it follows and the move form ONE run, so one Undo takes both back and does not stop on a lone button. Marked by markAutoRun once the move is committed; a move the player declined at the warning, or that failed, marks nothing: playFork / playLive drop `soleRun`)
}
// (every Cancel of the move bar, and the Cancel of the Multiplier / Clever views, `.autoback`: caught before their own handler while such a view is open)
document.addEventListener('click', (ev) => {
  const t = ev.target instanceof Element ? ev.target.closest('.movepill .skipcancel, .movepill .autoback') : null;
  if (!t || !S.autoBack || S.autoBack.step !== S.step || S.forkBusy) return;
  if ([...cardMarks].some((m) => /:hand#|^display#|:stored#/.test(m))) return;          // (a card is selected: this Cancel only unselects it, its own handler; owner 2026-12-06)
  ev.stopImmediatePropagation(); ev.preventDefault();
  cardMarks.clear();
  if (!autoCancel()) render();
}, true);
// the steps of the move played in such a view (fork.js `commitSteps`, play.js) join the run of the bonus click: one Undo takes back the choice and the click
export function markAutoRun(first) {
  S.autoOne = -1; S.autoHold = rewinding ? S.replay.steps.length - 1 : -1;          // (an Undo / Restart under way, `heldRewind`: the position it brings is held, and its steps join no run)
  S.autoOpened = null;                                                       // (a view the page opened belongs to the position it was opened on, `tickSole`)
  if (rewinding) { S.soleRun = null; return; }
  // (both are about ONE position, named by its step number: a move leaves it, and after an Undo the same number is another position, so a stale one blocked the lone Gain after a repeated Adapt)
  const sr = S.soleRun;
  if (sr) {                                                                  // (the move `tickSole` played: the step it was played on, with that step's own lines, and the new steps form one run)
    S.soleRun = null;
    if (first === sr.len) {
      for (let k = sr.from; k >= floorStep() && (k === sr.from || S.replay.steps[k].sub); k--) S.replay.steps[k].allGroup = sr.group;
      for (let k = first; k < S.replay.steps.length; k++) S.replay.steps[k].allGroup = sr.group;
    }
  }
  const ab = S.autoBack;
  if (!ab || !ab.group || first <= ab.step || !S.replay.steps.slice(ab.step + 1, first).every((x) => x.log_only)) return;
  for (let k = ab.step + 1; k < S.replay.steps.length; k++) S.replay.steps[k].allGroup = ab.group;
  S.autoBack = null;
}
// Cancel in the slot choice of a conservation project (fork.js): back to the choice of the project. The move that chose the project is taken back like Undo (the fork's
// step, or the engine's undo in live play / the sandbox) and the Association's list of projects is open again (Undo itself goes back to the tasks; owner 2026-12-09).
export async function projectCancel() {
  await stepCancel(() => { if (forkActs((a) => a.kind === 'association_task' && a.args.task === 'conservation').length) { S.assocMode = 'conservation'; refreshBar(); } });
}
// A university, a partner zoo or a conservation project taken from the Association's list (owner 2026-12-10): the step it made remembers the list it was taken from
// (`S.assocLast`, set when the move's step is pushed: fork.js `commitSteps`, play.js `pushLive`). While that step is open, Undo goes back to that list (the universities, the partner
// zoos, the projects), not to the tasks of the action, and Cancel in the effect of a species university goes back to its species choice (only that one has a choice before it).
const ASSOC_LISTS = ['university', 'partner', 'conservation'];
export const assocViewOf = (action) => (FORK && action.kind === 'association_task' && ASSOC_LISTS.includes(action.args.task) ? { mode: action.args.task, species: action.args.task === 'university' ? S.assocSpecies : null } : null);
export const assocBack = () => (FORK && S.assocLast && S.assocLast.at === S.step ? S.assocLast : null);
export function reopenAfterUndo() {                                              // call before the Undo; the returned function after it (null: nothing to reopen)
  const ab = assocBack();
  if (!ab) return null;
  const at = S.step;
  return () => { if (S.step === at) return; S.assocMode = ab.mode; S.assocSpecies = null; refreshBar(); };          // (the step did not change: the Undo did not happen)
}
const canStepBack = () => { if (!takeBackLocal()) return !!engineRewind('undo_last') && undoMoves() > 0; const st = curState(); return turnTargets(st.turn, st.active_player).undo !== null; };
// Cancel = the decision before this one: the last move is taken back like Undo, then `reopen` (if given) opens the view of that decision again (the choice of a supported project's
// bonus: back to "Which slot of ...?", the choice of its slot: back to the projects, `projectCancel`)
export async function stepCancel(reopen = () => {}) {
  if (S.forkBusy) return;
  if (takeBackLocal()) {
    const st = curState(), t = turnTargets(st.turn, st.active_player);
    if (t.undo === null) return;
    takeBack(t.undo, true);
    reopen();
    return;
  }
  const a0 = engineRewind('undo_last');
  if (!a0 || !undoMoves()) return;
  const n = S.replay.steps.length;
  await undoLast(a0);
  await moveCame(n);          // (live play: the step arrives with the push)
  reopen();
}
// Cancel in a view that a placement bonus opened by itself: back to the list of the bonuses (the bonus is taken back: the fork's step, or the engine's undo in live play / the sandbox)
export function autoCancel() {
  const ab = S.autoBack;
  if (!ab || ab.step !== S.step) return false;
  S.autoBack = null;
  if (takeBackLocal()) { takeBack(ab.from); return true; }
  const a0 = engineRewind('undo_last');
  if (a0 && undoMoves()) { undoLast(a0); return true; }
  return false;
}
// any other decision of the engine: who must do what, and the kinds of action it offers (with how many options each)
function genericBar(bar, st, o, seat) {
  const who = el('span', 'who', seatName(seat));
  who.style.color = seatText(seat);
  // The building pieces are not shown in the replay (they take a lot of space and say little): only the prompt, with the largest size that can be built, like BGA.
  if (!FORK && o.pieces && o.pieces.length) {
    const max = Math.max(0, ...o.pieces.map((p) => +((/^size-(\d)$/.exec(p.type) || [])[1] || 0)));
    bar.append(actionBadge(st), who, el('b', '', ' must build a building' + (max ? ' of size at most ' + max : '')));
    return;
  }
  if (o.discard) {                                            // no buttons: in the game the player clicks the cards of the hand, then a Confirm button appears
    let who2 = who, count = o.discard.count;
    if (o.prompt === 'effects' && o.discard.what === 'card') {
      // the hand limit at a break: the engine has the discard pending from the moment the break is triggered, the log only from "Starting a new break" on, and it
      // is the player over the limit (by the log's hand) who has to discard
      let inBreak = false;
      for (let j = S.step; j >= 0; j--) {
        const label = S.replay.steps[j].label || '';
        if (/^End of the break/m.test(label)) break;
        if (/^Starting a new break/m.test(label)) { inBreak = true; break; }
      }
      const over = st.players.map((q, i) => ({ i, n: q.hand.length - q.hand_limit })).filter((q) => q.n > 0);
      if (!inBreak || !over.length) { bar.hidden = true; return; }
      who2 = el('span', 'who', seatName(over[0].i));
      who2.style.color = seatText(over[0].i);
      count = over[0].n;
    }
    bar.append(who2, el('b', '', ' must discard ' + count + ' ' + o.discard.what + (count === 1 ? '' : 's')));          // ("1 card", "2 cards": owner 2026-12-10)
    return;
  }
  if (incomeBarOn(o)) { incomeBar(bar, st, o, seat); return; }                  // the break's income: one button per income, "icon (source)"
  if (o.association) {
    bar.append(actionBadge(st), who);
    associationBar(bar, o);
    return;
  }
  if (o.sponsors) {
    bar.append(actionBadge(st), who);
    sponsorsBar(bar, o);
    if (loneFinish(o)) { autoplayOn(); scheduleAuto(); }
    return;
  }
  if (o.take) {
    if (snapViewActive(o)) {                                                    // the project's Snapping bonus: its own view (owner 2026-12-09)
      bar.append(...snapPrompt(seat));
      if (FORK) for (const a of forkActs((x) => x.kind === 'choose_effect' || x.kind === 'skip_effect')) S.forkClaimed.add(a);          // (the other pending effects, e.g. the project's conservation gain, wait: no generic buttons for them)
      return;
    }
    const snaps = cardSnaps(o);
    if (snaps.length) {                                                         // an animal's Snapping: its button among the other effects, then its own view
      for (const a of forkActs((x) => x.kind === 'take_cards' && x.args.mode === 'snap')) S.forkClaimed.add(a);          // (the display cards are clicked for it)
      const open = openTake(o);
      if (open && snaps.includes(open)) {                                       // the button was clicked: "Snapping: X must snap one card" (a card selected: Confirm / Cancel, fork.js `snapBar`)
        bar.append(...snapPrompt(seat, skippable(open) ? 'may' : 'must', open.small ? open : null));
        for (const a of forkActs((x) => x.kind === 'choose_effect' || x.kind === 'skip_effect')) S.forkClaimed.add(a);          // (the other effects wait)
        const refill = forkActs((x) => x.kind === 'choose_effect' && x.args.index === open.index && x.args.refill)[0];          // (Snapping 2: the display may be replenished before the second snap)
        if (refill) { const rb = el('button', 'forkmove', 'Replenish the display'); rb.type = 'button'; rb.disabled = S.forkBusy; rb.onclick = () => { if (!S.forkBusy) playFork(refill); }; bar.append(rb); }
        const skip = forkActs((x) => x.kind === 'skip_effect' && x.args.index === open.index)[0];          // (only a snap that may be passed: Waza, or nothing left to snap)
        if (skip) { const pb = el('button', 'forkmove passbtn', 'Pass'); pb.type = 'button'; pb.disabled = S.forkBusy; pb.onclick = () => { if (!S.forkBusy) playFork(skip); }; bar.append(pb); }
        const x = el('button', 'forkmove passbtn skipcancel', 'Cancel');          // (back to the effects)
        x.type = 'button';
        x.onclick = () => { S.takeOpen = null; for (const m of [...cardMarks]) if (/^display#/.test(m)) cardMarks.delete(m); render(); };
        bar.append(x);
        return;
      }
      for (const a of forkActs((x) => x.kind === 'choose_effect' && x.args.refill)) S.forkClaimed.add(a);          // (Snapping 2 between its snaps: "Replenish the display" waits in the opened view, never a second "Snapping 2" button)
      bar.append(who);
      const buttoned = [];
      const seen = new Set();
      const btnOf = new Map();                                                  // (effect -> its button: the lone-button rule, `soleTarget`)
      for (const e of o.effects || []) {
        let b = null;
        if (snaps.includes(e)) {
          if (seen.has(e.source)) continue;                                     // (Snapping 2: two snaps, one button; the second follows the first)
          seen.add(e.source);
          b = el('span', 'abtn deckbtn choosable incbtn');
          const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:Snapping']); i.alt = ''; i.height = 28;
          b.append(i, el('b', '', e.small ? cardName(e.source) + ': take a small animal' : plainName(e.name) || 'Snapping'));
          b.onclick = () => { if (S.forkBusy) return; S.takeOpen = e.index; S.forkDockStep = -1; render(); };
        } else b = effectButton(e);
        if (b) { b.dataset.eff = String(e.index); bar.append(b); buttoned.push(e); btnOf.set(e, b); }          // (`dataset.eff`: fork.js counts the buttons of the other effects, the Multiplier view's Cancel)
      }
      who.after(el('b', '', effectWords(buttoned)));
      if (FORK && !o.in_break) queueMicrotask(() => soleNow(btnOf));          // (the Snapping button as the last one left opens by itself, owner 2026-12-12)
      return;
    }
    if (o.prompt === 'cards_take') bar.append(actionBadge(st));
    bar.append(who);
    takeBar(bar, o, seat);
    let others = 0;
    const focusOn = FORK && (o.effects || []).some((x) => x.focus);
    if (FORK && chosenTake(o)) { for (const a of forkActs((x) => x.kind === 'choose_effect' || x.kind === 'skip_effect')) S.forkClaimed.add(a); return; }          // (the take of a "Draw from deck" button just clicked: its own view, the other bonuses wait; owner 2026-12-12)
    const ofRun = o.take.of > 1 && !o.take.is_snap;          // (a bonus of several cards: its takes are the draw above, not \"Draw 1 Card from the Deck\" buttons each)
    if (FORK) for (const e of o.effects || []) { if (focusOn && !e.focus) continue; if (ofRun && e.kind === 'take' && !e.snap && (e.source || '') === (o.take.source || '')) continue; const b = effectButton(e); if (b) { bar.append(b); others++; } }          // (the other effects of the step are buttons too, not a list of sentences)
    if (others) { const t0 = who.nextElementSibling; if (t0 && t0.tagName === 'B') t0.textContent = ' must choose an effect'; }          // (other effects beside the take: the general prompt, so the bar keeps one line; the take's own sentence comes with its choice)
    return;
  }
  const effectsOnly = o.prompt === 'effects' && !o.take && (!(o.pieces && o.pieces.length) || (FORK && (o.effects || []).some((x) => x.kind !== 'build')));       // (the effect buttons say it all; a sponsor's building among other effects too: "must choose an effect", not "may place a building", owner 2026-12-10)
  if (effectsOnly) bar.append(who);
  else bar.append(...(o.prompt === 'build_place' || o.prompt === 'animals_play' ? [actionBadge(st)] : []), who, el('b', '', ' ' + promptSentence(o)));          // (the Build and Animals prompts start with the action card and its strength too, as Cards, Sponsors and Association do; owner 2026-12-07)
  let shown = 0;
  const btnOf = new Map();                                     // (effect -> its button: `autoOpenBonus`)
  const buttoned = [];                                         // (the effects with a button: whether all of them can be passed decides "must" / "may")
  const label = S.replay.steps[S.step].label || '';
  const drawn = /draws? .* for (perception|hunter|scuba dive) effect/i.test(label);          // the cards of a reveal-and-keep effect have been drawn: the player now chooses
  const keepNow = FORK ? (o.effects || []).find((e) => e.kind === 'reveal' && Array.isArray(e.cards) && e.cards.length) : null;          // (cards are revealed: the choice among them is all the bar shows, the other effects come back after it)
  const focusOn = FORK && (o.effects || []).some((x) => x.focus);         // (a building's placement bonuses are resolved with it: only theirs are shown meanwhile, engine/order.py)
  for (const e of o.effects || []) {                          // every effect the player can resolve has its own button (in any order); automatic gains have none
    if (focusOn && !e.focus) continue;
    if (keepNow && e !== keepNow) continue;
    if (!FORK && e.kind === 'take_tile') {                    // (the replay: the tile is taken in the log's next line, there is nothing to click)
      bar.append(el('b', '', ' must choose a ' + (e.tile === 'partner' ? 'partner zoo' : 'university') + ' to gain'));
      shown++;
      continue;
    }
    if (e.kind === 'reveal' && (drawn || (FORK && Array.isArray(e.cards) && e.cards.length))) {          // (a fork / live game: the cards are in the effect only once they were revealed, a move of its own)
      const n = e.n || 1;
      bar.append(el('b', '', ' must choose ' + n + ' card' + (n === 1 ? '' : 's') + ' to keep'));
      if (FORK) for (const a of forkActs((x) => (x.kind === 'choose_effect' || x.kind === 'skip_effect') && x.args.index === e.index)) S.forkClaimed.add(a);          // (the keep is chosen in the lightbox, reveal.js: no extra buttons for it in the bar)
      shown++;
      continue;
    }
    const b = effectButton(e);
    if (b) {
      b.dataset.eff = String(e.index); bar.append(b); shown++; buttoned.push(e); btnOf.set(e, b);
      const sk = FORK && e.kind === 'continent' && e.optional ? forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index)[0] : null;
      if (sk) {                                                                  // map 9: the removal can be passed, the marker stays and can be removed later
        const pb = el('button', 'forkmove passbtn', 'Pass');
        pb.type = 'button'; pb.disabled = S.forkBusy;
        pb.onclick = () => { if (!S.forkBusy) playFork(sk); };
        S.forkClaimed.add(sk); bar.append(pb);
      }
    }
  }
  for (const [kind, n] of Object.entries(o.kinds)) {
    if (kind === 'place_building' && o.pieces && o.pieces.length) continue;      // shown as the pieces themselves
    if (kind === 'skip_effect') continue;                                           // (passing an effect: the Pass of the effect's own controls, fork.js; the replay has no such button)
    if (kind === 'choose_effect' || kind === 'take_cards' || (o.prompt === 'effects' && kind === 'place_building')) continue;      // shown as the effect buttons / cards
    const b = el('span', 'abtn gen');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    if (n > 1) b.append(el('i', '', '×' + n));
    bar.append(b);
  }
  if (!o.venom_short && !forkActs((a) => a.blocked).length && !o.kinds.confirm_turn && !Object.keys(o.kinds).some((x) => !['undo_last', 'restart_turn'].includes(x))) bar.append(o.prompt === 'animals_play' ? el('span', 'abtn gen off keepcase', 'No playable animal') : el('span', 'abtn gen off', 'nothing to choose'));          /* (the Animals action with no animal to play: "No playable animal", written as is, `keepcase` keeps it from the title case; owner 2026-12-16) */          // (only Undo / Restart left, e.g. Animals at strength 5 with no animal to play: the greyed "Nothing to Choose"; since forks start with a checkpoint the engine lists its undo_last / restart_turn, which hid it, owner 2026-12-15)
  if (effectsOnly && bar.querySelector('.abtn') && buttoned.length === 1 && buttoned[0].kind === 'donation') who.after(donateWords(o));          // (Publications' donation alone: the price in the step text)
  else if (effectsOnly && bar.querySelector('.abtn')) who.after(el('b', '', (o.effects || []).length && (o.effects || []).every((x) => /^income_/.test(x.kind)) ? ' must select income bonus'
    : FORK && buttoned.length === 1 && buttoned[0].kind === 'threshold2' ? ' must choose to gain a worker or an upgrade (2 conservation bonus)'          // (owner 2026-12-12: names the source; 2 conservation: the worker and upgrade pentagons)
    : effectWords(buttoned)));       // (an effect without a prompt of its own, or several waiting)
  const back = effectsOnly ? assocBack() : null;                                   // (the effect of a species university: Cancel = back to the species choice)
  if (back && back.species !== null && back.species !== undefined && canStepBack() && bar.querySelector('.abtn')) {
    const cb = el('button', 'forkmove passbtn skipcancel stepback', 'Cancel');          // (`stepback`: back to a decision, kept in a view the page opened, fork.js `dropAutoCancel`)
    cb.type = 'button'; cb.disabled = S.forkBusy;
    cb.onclick = () => stepCancel(() => { S.assocMode = 'university'; S.assocSpecies = back.species; refreshBar(); });
    bar.append(cb);
  }
  if (FORK) autoOpenBonus(o, btnOf);
  if (FORK && ((o.effects || []).some((x) => isAutoBonus(x, o)) || deadSkip(o))) { autoplayOn(); scheduleAuto(); }
  if (FORK && effectsOnly && !o.in_break) queueMicrotask(() => soleNow(btnOf));          // (after forkBar has added its buttons, before the page is painted)
  if (effectsOnly && !bar.querySelector('.abtn') && !shown) bar.hidden = true;                // only automatic gains are pending: nothing for the player to do
}

// every button of the prompt bar is capitalised as a title ("Find a Sponsor", "Place a Kiosk"): the first letter of each word but the small ones; Undo / Restart keep their text
const SMALL_WORDS = new Set(['a', 'an', 'the', 'of', 'to', 'for', 'in', 'on', 'at', 'or', 'and', 'with', 'from', 'by', 'as']);
export const capTitle = (s, first = true) => s.replace(/(^|[\s(:])([a-z])([a-z']*)/g, (m, pre, c, rest, off) => ((!first || off > 0 || pre === '' && false) && SMALL_WORDS.has(c + rest) ? m : pre + c.toUpperCase() + rest));
function capitaliseButtons(bar) {
  for (const node of bar.querySelectorAll('button:not(.turnbtn, .slotbtn, .keepcase), .abtn:not(.keepcase)')) {
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let t = walker.nextNode(), first = true; t; t = walker.nextNode(), first = false) { const c = capTitle(t.data, first); if (c !== t.data) t.data = c; }
  }
}
// The break is announced (Fork UI audit: the bar went from the Confirm of the turn straight to the discards): the mug of the break counter in front of the name on every
// decision of the break (the hand-limit discard, the income), not in the Confirm gate of the turn that triggered it. Set after every redraw of the bar, whichever code drew it.
function breakMark(bar) {
  const cur = S.replay && S.replay.steps && S.replay.steps[S.step];
  const on = !!(cur && cur.options && cur.options.in_break) && !bar.hidden && !bar.classList.contains('historybar') && !(FORK && pastStep());
  const who = on ? bar.querySelector(':scope > .who') : null, old = bar.querySelector(':scope > .brkmug');
  if (old && (!who || old.nextElementSibling !== who)) old.remove();
  if (who && !(who.previousElementSibling && who.previousElementSibling.classList.contains('brkmug'))) {
    const m = el('img', 'brkmug'); m.src = '/icons/r3c14.webp'; m.alt = 'Break'; m.title = 'Break'; m.decoding = 'sync'; m.draggable = false;
    who.before(m);
  }
}
{
  const bar = $('actionbar');
  if (bar) new MutationObserver(() => { capitaliseButtons(bar); breakMark(bar); }).observe(bar, { childList: true, subtree: true });
}
