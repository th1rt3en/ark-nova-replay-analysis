// [module] The action bar at the top (replay: current action; fork / sandbox: the playable controls), prompts and draft marks.
import { $, el, seatColor, seatName, seatText } from './util.js';
import { FORK, PLAY, S, SANDBOX } from './state.js';
import { canChoosePov, curState, seatOrder } from './pov.js';
import { bindPreview, cardMarks, cardName, orderedKeys } from './cards.js';
import { ACTION_ICON, ICON_IDS, iconUrl, pic } from './icons.js';
import { placementBonusName } from './bonus-names.js';
import { amountIcon, labelNode } from './log-labels.js';
import { renderDock, syncMapFold } from './dock.js';
import { CARD_TOKEN_ICON, CARD_TOKEN_TEXT } from './side-panel.js';
import { forkBar, harborBar, keepSel, playFork, sellButton, takeBack } from './fork.js';
import { render } from './main.js';
import { atEnd, atStart, go, stepBy } from './playback.js';
import { frameKind } from './frames.js';
import { passBusy } from './bar-pass.js';
import { centerNav, clearReveal, forkReveal, noteLightbox, openFx, revealAt, showReveal } from './reveal.js';
import { showPlayed } from './zoo.js';


// the bar above the boards, like BGA's: what the active player can do now. Before an action card is chosen: the five action cards (the number is the
// strength of its space) and the X tokens that could raise it
// The decision comes from the rules engine (`step.options`: its prompt and a summary of legal_actions) on the steps the engine played; on the other
// steps the bar is guessed from the log-built state (only the choice of an action card).
export const PROMPT_TEXT = {
  build_place: 'must place a building', cards_take: 'must take cards', cards_discard: 'must discard cards', sponsors_play: 'may play a sponsor',
  animals_play: 'may play an animal', association_tasks: 'may perform an association task', effects: 'must resolve an effect', confirm_turn: 'must confirm the turn',
};
// The first sentence of a decision follows what the engine offers, not only the kind of decision (Fork UI audit: "must place a building" while ending the action was
// offered, "may play an animal" while it was not, "must play one sponsor card ... or break for money" after the break). `skippable`: the effect can be passed (the fork:
// a Skip / Pass is among the legal moves; the replay: the engine's `optional`).
export const skippable = (e) => !!e && (FORK ? forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index).length > 0 : !!e.optional);
const BUILD_EFFECTS = new Set(['build', 'pbonus', 'project_bonus']);
export function promptSentence(o) {
  const k = (o && o.kinds) || {};
  if (o.prompt === 'build_place') return k.finish_build ? 'may place a building' : 'must place a building';
  if (o.prompt === 'animals_play') return k.finish_animals ? 'may play an animal' : 'must play an animal';
  if (o.prompt === 'effects' && o.pieces && o.pieces.length) {                // (a building from an effect: a placement bonus, a project, Construction...)
    const builds = (o.effects || []).filter((e) => BUILD_EFFECTS.has(e.kind) && (e.kind === 'build' || /^size-\d|kiosk|pavilion/.test(String((e.bonus || {}).type || e.type || ''))));
    const may = builds.length ? builds.every(skippable) : !!k.skip_effect && !k.choose_effect;
    return may ? 'may place a building' : 'must place a building';
  }
  return PROMPT_TEXT[o.prompt] || 'must decide (' + o.prompt + ')';
}
const KIND_LABEL = {
  draft_pick: 'Pick an action card', draft_keep: 'Keep two action cards', initial_discard: 'Initial discard',
  place_building: 'Place a building', finish_build: 'Done building', take_cards: 'Take a card', play_animal: 'Play an animal', finish_animals: 'Done with animals',
  play_sponsor: 'Play a sponsor', sponsor_break: 'Advance the break', finish_sponsors: 'Done with sponsors', association_task: 'Association task', donate: 'Donate',
  finish_association: 'Done with association', discard_cards: 'Discard', choose_effect: 'Resolve an effect', skip_effect: 'Skip the effect', take_instead: 'Take a card instead',
  self_clever: 'Do nothing (Self-clever)', skip_extra: 'No second action', sponsor_side: 'Sponsors side action', animals_single: 'Play a single animal', choose_slot: 'Choose a slot',
  choose_bonus: 'Choose a bonus', upgrade_action_card: 'Upgrade an action card',
};
// The action card draft: each player is offered variants of the action cards (full card pictures) and selects the ones to keep; the replay shows what the
// players were offered and what they chose (a green frame with a check mark). Both players choose at the same time, so both groups are shown.
function draftCardUrl(v) { const m = /^([a-z]+)(\d)$/.exec(v); return m ? '/action_cards/' + m[1] + '_' + m[2] + '_1.webp' : ''; }
export const forkActs = (pred) => (FORK && !pastStep() && S.replay.steps[S.step].actions || []).filter(pred || (() => true));          // (a finished step of the fork / sandbox has none: `pastStep`)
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
export const GATED_PICKS = new Set(['digging', 'pouch', 'store', 'pilfer']);          // effects whose card is chosen once their button has been clicked (S.pickOpen), with the rest of the bar out of the way
export const pickCardOf = (a) => (typeof a.args.display === 'string' ? a.args.display : typeof a.args.hand === 'string' ? a.args.hand : a.kind === 'choose_effect' && typeof a.args.card === 'string' && ['mark', 'pouch'].includes(effectKindOf(a)) ? a.args.card : a.kind === 'choose_effect' && typeof a.args.store === 'string' ? a.args.store : a.kind === 'choose_effect' && typeof a.args.give === 'string' ? a.args.give : null);       // (Mark: the animal of the display to mark; Pouch / Store: the card of the hand; Pilfering: the card the victim gives)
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
  const acts = forkActs((a) => a.kind === 'choose_effect' && a.args.index === S.bpick.index);
  return acts.length ? { ...S.bpick, seat: acts[0].player, acts } : null;
}
export function animalSelection() {                                       // the animal selected in the hand / display with the enclosures it can go to
  if (!FORK) return null;
  const acts = forkActs((a) => a.kind === 'play_animal' && 'x' in a.args && !a.args.stored);
  if (!acts.length) return null;
  const st = curState(), seat = acts[0].player, picked = [];
  orderedKeys(seat + ':hand', st.players[seat].hand).forEach((k, i) => { if (cardMarks.has(seat + ':hand#' + i)) picked.push(k); });
  st.display.forEach((k, i) => { if (k && cardMarks.has('display#' + i)) picked.push(k); });
  const card = picked.find((k) => acts.some((a) => a.args.card === k));
  return card ? { seat, card, acts: acts.filter((a) => a.args.card === card) } : null;
}
export const forkSingleSelect = () => S.marketMode !== null || S.harborMode !== null || !!S.snapMode || forkActs((a) => a.kind === 'choose_effect' && typeof a.args.card === 'string' && effectKindOf(a) === 'endgame_discard').length > 0 || forkActs(cardPickAct).length > 0 || forkActs((a) => a.args && a.args.card && !a.args.from_display && ['play_animal', 'play_sponsor', 'sponsor_side'].includes(a.kind)).length > 0;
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
    if (!takeAllowed(a)) continue;                                              // (the break's income bar: a card take counts once its button opened it)
    if (a.kind === 'sponsor_side' && /^discard_/.test(g.op || '') && !S.snapMode) continue;
    if (a.kind === 'choose_effect' && (CARD_PICKS.has(effectKindOf(a)) || GATED_PICKS.has(effectKindOf(a))) && S.pickOpen !== g.index) continue;
    for (const f of ['card', 'cards', 'keep', 'take', 'play', 'display', 'hand', 'discard']) {
      const v = g[f];
      if (typeof v === 'string') keys.add(v); else if (Array.isArray(v)) for (const x of v) if (typeof x === 'string') keys.add(x);
    }
  }
  return keys.has(key);
}
// Sunbathing (Commercial Harbor's sale: 1 card; the Sponsors action card variant 3: 1 card; the Sunbathing ability of an animal / sponsor / project: up to its X, e.g. 2 for the Sea Turtle Tank):
// the most cards the open choice takes, or null. With that many selected, a click on another card deselects the earliest selection (cards.js).
export const markLimit = () => {
  if (S.harborMode !== null || S.snapMode === 'sun_money' || S.snapMode === 'sun_strength') return 1;
  const sell = forkActs((a) => a.kind === 'choose_effect' && Array.isArray(a.args.cards) && a.args.index === S.pickOpen && effectKindOf(a) === 'sell');
  return sell.length ? Math.max(...sell.map((a) => a.args.cards.length)) : null;
};
export function afterMark() {                                             // a card was (de)selected: an animal's selection also changes the enclosures of the zoo
  if (forkActs((a) => a.kind === 'play_animal' && 'x' in a.args).length) render(); else refreshBar();
}
export function refreshBar() { actionBar(curState()); if (FORK) { forkBar(); if (syncMapFold()) renderDock(curState()); } }          // (a move on the zoo map folds the hand away, dock.js)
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
// cannot be taken back (cards drawn, a search / pilfer choice: `irreversible` from the server)
function turnTargets(turn, active, at = S.step) {          // (`at`: the step the turn ended on, when Harbor sales followed it in the Confirm gate, `gateEnd`)
  const same = (k) => k >= S.forkAt && S.replay.steps[k].state.turn === turn && S.replay.steps[k].state.active_player === active && (k === at || gateEnd(k) < 0 || gateEnd(k) === k);          // (never back into the history of a fork: the game it was forked from; nor into the end of the turn before (the card back itself is this turn's start: a sale made right there can be taken back to it), the card back and its Harbor sales, `gateEnd`)
  const irrev = (k) => !!S.replay.steps[k].irreversible;
  const prev = (k) => { k--; while (k >= S.forkAt && S.replay.steps[k].sub) k--; return k; };          // (the step of the move before: the lines of a move, fork.js `expandSubSteps`, are not moves)
  const sold = at !== S.step;                                                   // (a Harbor sale after the turn's end: Undo takes the last sale back, Restart goes to the start of the turn)
  if (sold && irrev(S.step)) return { undo: null, restart: null };
  if (at <= S.forkAt || irrev(at) || !same(prev(at))) return { undo: sold ? prev(S.step) : null, restart: null };
  let j = prev(at);
  for (let k = prev(at); same(k); k = prev(k)) {
    const sk = S.replay.steps[k];
    if (sk.options && sk.options.prompt === 'choose_action_card' && !sk.options.only) j = k;
    if (irrev(k)) { j = k; break; }
  }
  return { undo: sold ? prev(S.step) : prev(at), restart: j };
}
// the first choice of an action card in a turn (not one of an extra action of the same turn, Determination...): nothing of the turn can be taken back yet
function turnStart(turn, active) {
  const steps = S.replay.steps, cur = steps[S.step];
  if (!cur || !cur.options || cur.options.prompt !== 'choose_action_card') return false;
  for (let k = S.step - 1; k >= 0 && steps[k].state.turn === turn && steps[k].state.active_player === active && !(FORK && gateEnd(k) >= 0); k--) {          // (the end of the turn before and its Harbor sales carry this turn's numbers: not part of it)
    if (steps[k].options && steps[k].options.prompt === 'choose_action_card') return false;          // (an action card was already chosen in this turn)
  }
  return true;
}
export function turnButtons(bar, turn, active, confirm, at = S.step) {
  if (!confirm && ((S.replay.steps[S.step] || {}).options || {}).in_break && !(gateEnd(S.step) >= 0 && !confirmedEnd(S.step))) return;          // (the break, once the turn is confirmed: nothing of it can be taken back, as on BGA and in live play; Fork UI audit)
  const t = turnTargets(turn, active, at);
  if (!confirm && t.undo === null && t.restart === null && turnStart(turn, active)) return;          // (the start of a turn: no Undo / Restart, there is nothing to take back)
  for (const [cls, label, target] of [...(confirm ? [['confirm', 'Confirm', 0]] : []), ['undo', 'Undo', t.undo], ['restart', 'Restart', t.restart]]) {
    const b = el('button', 'turnbtn ' + cls, label);
    b.type = 'button';
    b.disabled = cls !== 'confirm' && target === null;
    b.onclick = () => { if (cls === 'confirm') { S.forkConfirmed = S.step; refreshBar(); renderDock(curState()); } else takeBack(target, cls === 'undo'); };          // (Undo / Restart drop the steps after the target: fork.js `takeBack`)          // (the turn is passed on: the hand of the next seat opens, dock.js `autoSeat`)
    bar.append(b);
  }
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
      const refresh = () => { confirm.textContent = 'Confirm (' + sel.length + '/' + (keepRound ? 2 : 1) + ')'; confirm.disabled = S.forkBusy || !match(); };
      for (const [card, v] of choosers.splice(0)) {
        card.addEventListener('click', (ev) => {
          ev.stopImmediatePropagation();
          const i = sel.indexOf(v);
          if (i >= 0) sel.splice(i, 1); else { if (sel.length >= (keepRound ? 2 : 1)) sel.shift(); sel.push(v); }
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
// cannot be stepped into (playback.js `go`): stepping back lands on the last finished step, anything else (forward, the log, the timeline, the jump box, the address) on the newest step. Finished steps are shown like the replay, their text and no live buttons (`pastStep`, `forkActs`). The step that puts the action card back (`turnEnds`) belongs to
// the turn it ends; the fork confirms it in the page (`S.forkConfirmed`), the sandbox with a move of its own, so there it is always confirmed.
function blockKey(i, last) {
  const steps = S.replay.steps, st = steps[i].state;
  if (st.phase !== 'turn' && st.phase !== 'final_turns') return st.phase;
  if (turnEnds(i)) { const b = steps[i - 1].state; return 'T' + b.turn + ':' + b.active_player; }
  return 'T' + st.turn + ':' + st.active_player;
}
export function openTurnStart() {                                          // the first step of the open block (it ends on the newest step), -1 when nothing is open
  if (!FORK || PLAY || !S.replay) return -1;
  const steps = S.replay.steps, L = steps.length - 1, st = L >= 0 && steps[L].state;
  if (!st || !['turn', 'final_turns', 'break', 'setup'].includes(st.phase)) return -1;          // (the game is over: everything is finished)
  if (turnEnds(L) && (SANDBOX || confirmedEnd(L))) return -1;                              // (the turn was just confirmed: the next one has no step yet)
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
// the end of a turn that needs no Confirm in the fork: the one the player confirmed in the page, and the fork's first step (S.forkAt: when the fork point is the step
// that ended a turn, that turn was confirmed in the game it was forked from; without this every fork from such a step, and every reload of it, opened on its Confirm)
// the end of a turn whose Confirm is on show at step `i` in a fork: `i` itself, or a Harbor sale of that player right after it (a sale in the Confirm gate keeps the gate); -1 otherwise
function gateEnd(i) {
  const steps = S.replay.steps;
  let k = i;
  while (k > (S.forkAt || 0) && !turnEnds(k)) {
    const s = steps[k];
    if (!s.sub && !(s.action && s.action.kind === 'harbor_sell' && s.action.player !== s.state.active_player)) return -1;          // (the lines of the sale, fork.js `expandSubSteps`, come before it)
    k--;
  }
  return turnEnds(k) ? k : -1;
}
function confirmedEnd(i) { return S.forkConfirmed === i || (!SANDBOX && i === S.forkAt); }
// the step that puts the action card back on slot 1 ends the turn: the state already passes it on to the other player
export function turnEnds(i) {
  const steps = S.replay.steps, st = steps[i].state, before = i > 0 ? steps[i - 1].state : null;
  return !!before && st.turn > before.turn && st.active_player !== before.active_player && (before.phase === 'turn' || before.phase === 'final_turns');
}
// Draws the bar of the frame `kind` (frames.js) into `bar`: 'text' (replay: the step text is on show, no bar), 'draft' (the action card draft), 'gate' (the turn-end confirmation), 'decision' (what the
// engine says is pending after the step) or 'both' (fork / sandbox, and the action card draft: the bar is shown with the step text). Other bars than the #actionbar
// can be drawn into (frames.js asks whether a decision frame has anything to show).
export function actionBar(st, kind = frameKind(), bar = $('actionbar')) {
  S.forkClaimed = new Set();
  S.forkGate = false;
  delete bar.dataset.gate;
  bar.replaceChildren();
  if (bar === $('actionbar')) { for (const n of document.querySelectorAll('.movepill > .sellbtn')) n.remove(); bar.classList.remove('hassell'); }          // (the Harbor's "Sell 1 card for 3" sits beside the bar: fork.js `sellButton`)
  bar.classList.remove('draftbar', 'historybar');
  if (bar === $('actionbar')) { noteLightbox(); clearReveal(); }                                  // (the lightbox of a Perception / Scavenging / Hunter / Scuba Dive reveal, reveal.js: drawn again below when it is still on show)
  const popup = bar === $('actionbar') && !FORK ? draftPopup() : null;       // replay: the action card draft is not drawn into the move bar (the cards are far too high for it) but into a lightbox over the boards
  if (popup) { popup.hidden = true; popup.replaceChildren(); popup.classList.remove('lbhide'); }
  const cur = S.replay.steps[S.step], o = cur.options;
  if (kind === 'text') { bar.hidden = true; return; }
  if (FORK && !PLAY && !SANDBOX && S.step < S.forkAt && bar === $('actionbar')) { historyBar(bar); return; }
  if (bar === $('actionbar') && pastStep()) { doneBar(bar); return; }          // a finished step of the fork / sandbox: its text only          // a fork's history: the game it was forked from, to look at only
  if (popup && kind === 'reveal') {                                              // replay: the cards of a reveal-and-keep effect in a lightbox (like the action card draft), the step text stays in the bar above
    const r = revealAt(S.step);
    if (r) { showReveal(r, draftNav); bar.hidden = true; return; }
  }
  if (FORK && bar === $('actionbar') && o) forkReveal(o, cur.actions || [], (a) => { if (!S.forkBusy) playFork(a); }, () => { S.assertOpen = null; clearReveal(); refreshBar(); });       // fork / live game: choose the cards to keep in the lightbox
  // The action card draft (a Marine Worlds mechanism) has its own frame in the replay, 'draft': the bar alone, without step text, with the cards on offer and what each
  // player picked / kept so far (point of view: only the viewer's own offers). The fork shows it together with the step text, like every bar.
  if (popup && kind === 'draft' && draftOpen(st)) {
    const pop = el('div', 'draftpop');
    if (draftBar(pop, st.draft)) {
      pop.style.setProperty('--cn', String(Math.max(3, ...[0, 1].map((i) => (st.draft.offers[i] || []).length + (st.draft.stage === 'pick2' ? 1 : 0)))));
      const wrap = el('div', 'draftwrap');
      wrap.append(draftNav(-1), pop, draftNav(1));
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
  // the step that puts the action card back on slot 1 ends the turn (the state already passes it on): the player has to confirm it. In the replay the buttons
  // are only shown, greyed out; in the game Confirm passes the turn, Undo takes back the last effect that can be taken back, Restart all of them
  const ge = FORK && !PLAY && !SANDBOX ? gateEnd(S.step) : turnEnds(S.step) ? S.step : -1;          // (the step that ended the turn; in a fork the Harbor sales right after it belong to the same gate)
  const before = ge > 0 ? S.replay.steps[ge - 1].state : null;
  if (ge >= 0 && kind !== 'decision' && !(FORK && confirmedEnd(S.step)) && !PLAY && !SANDBOX) {
    bar.hidden = false;
    S.forkGate = FORK;
    bar.dataset.gate = '1';                                                          // (the Confirm gate is still the turn: no break mug, `breakMark`)
    const who = el('span', 'who', seatName(before.active_player));
    who.style.color = seatText(before.active_player);
    bar.append(who, el('b', '', ' must confirm or restart your turn'));
    const sells = FORK ? (S.replay.steps[S.step].actions || []).filter((x) => x.kind === 'harbor_sell' && x.player === before.active_player) : [];          // Commercial Harbor (maps 4 / 4a): the turn is not over until it is confirmed, so the card can still be sold (BGA too)
    if (sells.length && S.harborMode === before.active_player) { harborBar(bar, before.active_player, sells, () => turnButtons(bar, before.turn, before.active_player, false, ge)); return; }
    if (FORK) turnButtons(bar, before.turn, before.active_player, true, ge);
    else for (const [cls, label] of [['confirm', 'Confirm'], ['undo', 'Undo'], ['restart', 'Restart']]) {
      const b = el('button', 'turnbtn ' + cls, label);
      b.type = 'button'; b.disabled = true;
      bar.append(b);
    }
    if (sells.length) sellButton(bar, before.active_player);
    return;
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
    const m = /pays (\d+) xtoken for increasing card strength/.exec(S.replay.steps[j].label || '');
    if (!m) break;
    spent += +m[1];
  }
  const fa = FORK ? (cur.actions || []) : [];                           // the fork: the bar is the way to play (the engine's legal actions are compiled from the clicks)
  const hyp = !!(o && o.hypnosis);                                       // Hypnosis: the cards to choose from (or to put back for an X token) are the first 3 of the other player
  const cardsShown = hyp ? st.players[1 - seat].action_cards : p.action_cards;          // (Hypnosis: all five cards of the other player; only the first three, at strength 1-3, can be used, the other two are greyed out)
  const mayChoose = (type) => fa.some((x) => x.kind === 'choose_action_card' && x.args.spend === S.forkSpend && x.args.type === type && !!x.args.hypnosis === hyp);
  const maySkip = (type) => fa.some((x) => x.kind === 'skip_action' && x.args.type === type && !!x.args.hypnosis === hyp);
  if (FORK) spent += S.forkSpend;
  if (FORK && S.skipMode) { skipView(bar, cardsShown, fa, hyp); return; }          // the X-back's own view (BGA's): which card goes back to slot 1 for an X token, or Cancel
  const who = el('span', 'who', seatName(seat));
  who.style.color = seatText(seat);
  bar.append(who, el('b', '', o && o.xback ? ' may use the action card ' + o.only[0].charAt(0).toUpperCase() + o.only[0].slice(1)          // (a Multiplier after an X-back, BGA's words: only another X-back or Pass, the cards greyed out)
    : o && o.only ? ' must choose the second action' : hyp ? " may use one of the opponent's first three action cards" : ' must choose an action card'));
  cardsShown.forEach((a, i) => {
    const b = el('span', 'abtn acbtn' + (a.level === 2 ? ' lvl2' : '') + (o && (!o.cards[a.type] || (FORK && (o.unusable || []).includes(a.type))) ? ' off' : ''));       // (greyed out: the engine does not offer it)
    const cut = 2 * (a.tokens || []).filter((t) => t === 'Constriction').length;                     // (each Constriction token on the card takes 2 strength, never below 1: engine/venom.py)
    const str = Math.max(1, i + 1 + spent - cut);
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
                                                : x.kind === 'choose_action_card' && x.args.type === a.type && x.args.spend === S.forkSpend && !!x.args.hypnosis === hyp && !x.args.t1));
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
}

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
const SOURCE_TEXT = { bonus: 'placement bonus', 'reputation track': 'reputation track', association4: 'association', map13: 'map bonus' };
// the action card of the running action with its strength, as in front of BGA's prompt: the action icon, then the strength icon of the log (BGA's black tag with the serrated edge)
function actionBadge(st) {
  const ca = st.current_action || {};
  const holder = ca.owner != null ? ca.owner : ca.seat;                                          // (Hypnosis: the card is in the other player's row)
  const card = (st.players[holder] && st.players[holder].action_cards[ca.slot - 1]) || {};      // (the log-built state only knows the slot of the card)
  const type = ca.type || card.type, level = ca.level || card.level;
  const b = el('span', 'acbadge');                                 // (not a button: the action icon and the strength icon of the log, as on BGA)
  const o = (FORK && S.replay.steps[S.step].options) || {};          // (live / fork: what is left to spend in a Sponsors or Build action, in place of the card's strength)
  const left = o.sponsors && typeof o.sponsors.left === 'number' ? o.sponsors.left : o.build && typeof o.build.remaining === 'number' ? o.build.remaining : ca.strength;
  if (!type) return document.createTextNode('');                  // (a build from a bonus / effect has no action card: no empty chip)
  b.append(pic(ACTION_ICON[type], 36), amountIcon('STRENGTH', left) || el('b', '', left));
  return b;
}
// the Association action: one button per kind of task that can be done now (not one per partner zoo / university)
const TASK_TEXT = { partner: 'Take a partner zoo', university: 'Take a university', conservation: 'Support a conservation project', hire: 'Hire a worker' };
function associationBar(bar, o) {
  const chosen = FORK && S.assocMode && forkActs((a) => a.kind === 'association_task' && a.args.task === S.assocMode);
  const species = FORK && S.assocMode === 'university' && S.assocSpecies !== null && chosen && chosen.filter((a) => a.args.category && (a.args.kind + (a.args.supply ? ':supply' : '')) === S.assocSpecies);
  if (species && species.length) {                                // a blank university: the species that nobody has taken yet, and only those
    bar.append(el('b', '', ' must choose the species of the university'));
    for (const a of species) {
      const b = el('span', 'abtn deckbtn tilebtn');
      const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['fac-science-' + a.args.category] || ICON_IDS['bonus:Fac']); i.alt = a.args.category; i.height = 44;
      b.append(i);
      bindActs(b, [a]);
      bar.append(b);
    }
    const back = el('button', 'forkmove', 'Back');
    back.type = 'button';
    back.onclick = () => { S.assocSpecies = null; refreshBar(); };
    bar.append(back);
    return;
  }
  if (chosen && chosen.length && S.assocMode === 'conservation') {          // Support a conservation project, first step: the projects, a button each with the project's name (the slot is chosen next)
    bar.append(el('b', '', ' must choose a project to support'));
    const byProject = new Map();
    for (const a of chosen) { if (!byProject.has(a.args.project)) byProject.set(a.args.project, []); byProject.get(a.args.project).push(a); }
    for (const [project, list] of byProject) {
      const b = el('span', 'abtn deckbtn');
      b.append(el('b', '', cardName(project)));
      bindActs(b, list);
      bar.append(b);
    }
    const back = el('button', 'forkmove', 'Back');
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
    for (const [key, list] of groups) {
      const name = list[0].args.continent || list[0].args.kind;
      const b = el('span', 'abtn deckbtn tilebtn' + (list[0].args.supply ? ' supply' : ''));
      const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS[name] || ICON_IDS['bonus:Fac']); i.alt = name; i.height = 44;
      b.append(i);
      if (list.some((a) => a.args.category)) { b.classList.add('choosable'); b.onclick = () => { S.assocSpecies = key; refreshBar(); }; for (const a of list) S.forkClaimed.add(a); }
      else bindActs(b, list);
      bar.append(b);
    }
    const back = el('button', 'forkmove', 'Back');
    back.type = 'button';
    back.onclick = () => { S.assocMode = null; refreshBar(); };
    bar.append(back);
    return;
  }
  const ak = o.kinds || {}, tasks = Object.keys(o.association.tasks).length;          // (what is offered: a task, a donation, ending the action)
  bar.append(el('b', '', tasks ? (ak.finish_association ? ' may perform an association task' : ' must perform an association task')
    : ak.donate ? ' may donate' : ' must end the Association action'));
  for (const task of Object.keys(o.association.tasks)) {
    const b = el('span', 'abtn deckbtn');
    const tile = (id, tip) => { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = tip; i.height = 34; return i; };
    if (task === 'reputation') b.append(el('b', '', 'Take 2'), pic('reputation', 26));
    else if (FORK && task === 'partner') { b.append(tile(ICON_IDS['bonus:Partner-Zoo'], TASK_TEXT.partner)); }
    else if (FORK && task === 'university') { b.append(tile(ICON_IDS['bonus:Fac'], TASK_TEXT.university)); }
    else b.append(el('b', '', TASK_TEXT[task] || task));
    if (FORK && task === 'conservation') for (const a of forkActs((x) => x.kind === 'association_task' && x.args.task === task)) S.forkClaimed.add(a);          // (the projects are chosen after the button was clicked)
    if (FORK && (task === 'partner' || task === 'university' || task === 'conservation')) {
      b.classList.add('choosable');
      b.onclick = () => { S.assocMode = task; refreshBar(); };
    } else bindActs(b, forkActs((a) => a.kind === 'association_task' && a.args.task === task));
    bar.append(b);
  }
  for (const kind of Object.keys(o.kinds)) {
    if (kind === 'association_task') continue;
    const b = el('span', 'abtn gen');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    bar.append(b);
  }
}
// the Sponsors action: play a sponsor (click it in the hand; the cards that cannot be played are greyed out) or break for money
function sponsorsBar(bar, o) {
  const sp = o.sponsors;
  const k = o.kinds || {}, where = [(sp.hand || []).length ? 'hand' : '', (sp.display || []).length ? 'display' : ''].filter(Boolean).join(' or ');
  const side = { 1: 'Trade', 3: 'Sunbathing', 4: 'Marketing' }[sp.variant] || 'Sponsors';
  const play = sp.level >= 2 ? 'play sponsor cards from ' + where : 'play one sponsor card from ' + where;
  const text = where && sp.can_break ? ' must ' + play + ' or break for money'                           // (what is offered: a sponsor that can be played, the break, the side action, ending the action)
    : where ? (k.finish_sponsors ? ' may play another sponsor card' : ' must ' + play)
    : sp.can_break ? ' cannot play a sponsor card: must break for money'
    : k.sponsor_side ? ' may use the side action (' + side + ')'
    : ' must end the Sponsors action';
  bar.append(el('b', '', text));
  if (sp.can_break) {
    const b = el('span', 'abtn deckbtn');
    b.append(el('b', '', 'Break ' + sp.strength + ', Gain ' + sp.gain));
    bindActs(b, forkActs((a) => a.kind === 'sponsor_break'));
    bar.append(b);
  }
  for (const kind of Object.keys(o.kinds)) {
    if (kind === 'play_sponsor' || kind === 'sponsor_break') continue;
    const b = el('span', 'abtn gen');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    bar.append(b);
  }
}
function takeBar(bar, o, seat) {
  const t = o.take;
  let text;
  if (t.remaining !== undefined) {                      // the Cards action: draw (and discard) or snap
    const n = t.remaining, s = n === 1 ? ' card' : ' cards';
    const from = [t.deck ? 'deck' : '', t.range.length ? 'display in reputation range' : ''].filter(Boolean).join(' or ');          // (where a card can be taken now: the deck may be empty)
    text = ' must ' + (t.all_at_once && n > 1 && t.deck ? 'draw ' + n + (t.taken ? ' more' : '') + s + ' from the deck' : 'take ' + n + (t.taken ? ' more' : '') + s + (from ? ' from ' + from : '')) + (t.discard ? ' (and discard ' + t.discard + ')' : '')
      + ((t.snap || []).length && !t.taken ? ' or snap ' + t.snaps_left + ' card(s)' : '');
  }
  else {
    const src = t.srcLabel || (t.source ? (SOURCE_TEXT[t.source] || (/^[ASPF]\d{3}$/.test(t.source) ? cardName(t.source) : t.source)) : '');          // (`srcLabel`: the income bar's name of the source)
    const eff = t.index !== undefined ? (o.effects || []).find((e) => e.index === t.index) : (o.effects || []).find((e) => e.kind === 'take' && (e.source || '') === (t.source || '')), from = [t.deck && !t.range_only ? 'deck' : '', t.range.length ? 'display in reputation range' : ''].filter(Boolean).join(' or ');
    text = ' ' + (skippable(eff) ? 'may' : 'must') + ' ' + (t.is_snap ? 'snap 1 card from the display' + (t.small ? ' (a small animal)' : '') : 'take 1 card from ' + (from || 'display in reputation range')) + (src ? ' (' + src + ')' : '');
  }
  bar.append(el('b', '', text));
  if (t.deck && !t.range_only) {
    const b = el('span', 'abtn deckbtn');
    if (t.reef && ICON_IDS.reef) { const ri = el('img', 'icon'); ri.decoding = 'sync'; ri.src = iconUrl(ICON_IDS.reef); ri.alt = 'Reef'; ri.height = 28; b.append(ri, el('b', '', ':')); }          // (a Reef Dweller effect: the coral icon)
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
    b.append(el('b', '', t.all_at_once && t.deck > 1 ? 'Draw ' + t.deck + ' cards from deck' : t.deck > 1 ? 'Draw 1 to ' + t.deck + ' cards from deck' : 'Draw one card from deck'));
    bindActs(b, deckActs);
    bar.append(b);
  }
}

// the buttons of the pending effects. Reputation, appeal and conservation gains, project rewards, placement bonuses and animal abilities are choices of the
// player; money and X token gains happen by themselves (no button).
const EFFECT_TEXT = {
  build: 'Build', take: 'Take a card', reveal: 'Reveal cards', sell: 'Sell cards', mark: 'Mark', marketing: 'Marketing', donation: 'Donate', digging: 'Dig',
  scavenge: 'Scavenge', glide: 'Glide', glide_gain: 'Glide', shark: 'Shark Attack', symbiosis: 'Symbiosis', cut_down: 'Cut down', trade: 'Trade', extra_shift: 'Extra Shift',
  assertion: 'Assertion', dominance: 'Dominance', pilfer: 'Pilfer', venom: 'Venom', constrict: 'Constriction', hypnosis: 'Hypnosis', pay_appeal: 'Pay appeal', slot1: 'Card to slot 1', boost: 'Boost',
  waza: 'WAZA', reposition: 'Reposition', pouch: 'Pouch a card', search_discard: 'Search the discard pile', upgrade: 'Upgrade an action card', threshold2: 'Upgrade or worker',
  threshold_bonus: 'Conservation bonus', endgame_discard: 'Discard an endgame card', adapt: 'Adapt', break_discard: 'Discard to the hand limit', take_tile: 'Take a tile',
  move_in: 'Move in', archaeologist: 'Archaeologist', species_bonus: 'Species bonus', income_appeal: 'Income', project_bonus: 'Project bonus', tutor: 'Search for a card', search_sponsor: 'Find a Sponsor', reef: 'Reef', ability: 'Animal ability',
};
const AUTOMATIC_GAINS = new Set(['money', 'xtoken']);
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
export function takeAllowed(a) {
  if (!a || a.kind !== 'take_cards') return true;
  const o = (S.replay && S.replay.steps[S.step] || {}).options;
  if (!incomeBarOn(o)) return true;
  const e = openTake(o);
  return !!e && (e.snap ? a.args.mode === 'snap' : a.args.mode !== 'snap');
}
const mapLabel = (id) => (String(id) === 'T1' ? 'T1' : 'Map ' + id);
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
export const takeDoneNow = () => !!(S.takeDone && S.step === S.replay.steps.length - 1 && prevMain(S.step) === S.takeDone.from
  && (takeBackLocal() ? !S.replay.steps[S.step].irreversible : !!engineRewind('undo_last')));          // (the card was taken in the last move, and that move can still be taken back)
function incomeTurnButtons(bar, seat, undo, from) {
  const u = el('button', 'turnbtn undo', 'Undo'), r = el('button', 'turnbtn restart', 'Restart');
  u.type = r.type = 'button';
  u.onclick = undo;
  if (takeBackLocal()) {
    const target = incomeStart(seat, from);
    r.disabled = target >= S.step;
    r.onclick = () => { S.takeDone = null; S.takeOpen = null; takeBack(target); };
  } else {
    const a = engineRewind('restart_turn');
    r.disabled = !a || S.forkBusy;
    r.onclick = () => { if (!a || S.forkBusy) return; S.takeDone = null; S.takeOpen = null; playFork(a); };
  }
  bar.append(u, r);
  return u;
}
const takeKey = (e) => e.kind + ':' + (e.source || '') + ':' + (e.snap ? 1 : 0);          // (the same take after a step back: its index can change)

// The break's money incomes (owner 2026-12-05): appeal, kiosk, the map's money income, a sponsor that pays only money, the 5 money income bonus. They have no buttons of their
// own: "[money total] All" (the rightmost income button) takes them one after the other, each as its own step, at the animation speed (the bar shows each step's line,
// bar-pass.js); its arrow opens a list to take one of them. Undo takes back one income at a time.
const MONEY_INCOMES = new Set(['income_appeal', 'income_kiosk', 'income_map', 'income_sponsor']);
const incomeAct = (e) => { const acts = forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && a.args.apply !== 'income_all'); return acts.length === 1 ? acts[0] : null; };
function moneyIncomes(o) {
  return (o.effects || []).filter((e) => ((MONEY_INCOMES.has(e.kind) && e.income && e.income.res === 'money') || (e.kind === 'gain' && e.res === 'money')) && incomeAct(e));
}
const moneyOf = (e) => (e.income ? e.income.n : e.n || 0);
const waitFor = (ok, ms) => new Promise((res) => { const t0 = performance.now(); const f = () => (ok() || performance.now() - t0 > ms ? res() : setTimeout(f, 60)); f(); });
async function takeAllMoney(seat) {
  if (S.incomeAllRun || S.forkBusy) return;
  S.incomeAllRun = true; S.incomeMenu = false;
  try {
    for (let guard = 0; guard < 12; guard++) {
      const o = S.replay.steps[S.step].options;
      if (S.step !== S.replay.steps.length - 1 || !incomeBarOn(o) || o.seat !== seat) break;
      const e = moneyIncomes(o)[0];
      if (!e) break;
      const n = S.replay.steps.length;
      await playFork(incomeAct(e));
      await waitFor(() => S.replay.steps.length > n && !S.forkBusy, 20000);          // (live play: the step arrives with the push)
      if (S.replay.steps.length <= n) break;
      await waitFor(() => !passBusy(), 20000);                                       // (the bar shows the step's line first: its time follows the animation speed)
    }
  } finally { S.incomeAllRun = false; render(); }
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
  if (S.reopenTake) {                                                             // (Undo of a card taken in a take's menu: the menu opens again on the position before it)
    const again = (o.effects || []).find((e) => e.kind === 'take' && takeKey(e) === S.reopenTake);
    S.reopenTake = null;
    if (again) S.takeOpen = again.index;
  }
  if (takeDoneNow()) {                                                            // a card was just taken from the display in the menu: Confirm ends the menu, Undo takes the card back
    const d = S.takeDone;
    bar.append(who, el('b', '', d.eff.snap ? ' snaps ' + cardName(d.card) : ' takes ' + cardName(d.card) + ' (' + incomeSource(d.eff, mapId) + ')'));          // (a snap names no source: owner 2026-12-05)
    const c = el('button', 'turnbtn confirm', 'Confirm');
    c.type = 'button';
    c.onclick = () => { S.takeDone = null; render(); };
    bar.append(c);
    incomeTurnButtons(bar, seat, () => {
      S.takeDone = null; S.reopenTake = takeKey(d.eff); S.forkDockStep = -1;
      if (takeBackLocal()) { takeBack(d.from); render(); }
      else { const a = engineRewind('undo_last'); if (a && !S.forkBusy) playFork(a); }
    }, d.from);
    for (const a of forkActs()) S.forkClaimed.add(a);
    return;
  }
  const eff = openTake(o);
  if (eff) {                                                                      // a card take was opened (BGA's view): "must take 1 card from deck or display (Science Lab)", the deck button
    const src = incomeSource(eff, mapId);                                         // in Confirm's dark blue ("[draw icon] from deck"), the display cards it may take (the others greyed out, shared.js); Cancel
    const deckActs = eff.snap ? [] : forkActs((a) => a.kind === 'take_cards' && a.args.mode === 'deck');
    const fromDisplay = forkActs((a) => a.kind === 'take_cards' && a.args.card && takeAllowed(a)).length > 0;
    const verb = skippable(eff) ? 'may' : 'must', where = [deckActs.length ? 'deck' : '', fromDisplay ? 'display' : ''].filter(Boolean).join(' or ');
    bar.append(who, el('b', '', eff.snap ? ' ' + verb + ' snap 1 card from the display' : ' ' + verb + ' take 1 card from ' + (where || 'display') + ' (' + src + ')'));
    if (deckActs.length) {
      const a = deckActs.find((x) => (x.args.count || 1) === 1) || deckActs[0];
      const d = el('button', 'turnbtn confirm incdeck');
      d.type = 'button'; d.disabled = S.forkBusy;
      const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:take-in-range-or-deck']); i.alt = '';
      d.append(i, el('span', '', 'from deck'));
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
    if (skip) { const pb = el('button', 'forkmove passbtn', 'Pass'); pb.type = 'button'; pb.disabled = S.forkBusy; pb.onclick = () => { if (!S.forkBusy) { S.placement = null; playFork(skip); } }; bar.append(pb); }
    incomeTurnButtons(bar, seat, () => { S.placement = null; render(); }, S.step);
    for (const a of forkActs((x) => x.kind === 'choose_effect' || x.kind === 'skip_effect')) S.forkClaimed.add(a);          // (no generic Skip / effect buttons beside them)
    return;
  }
  bar.append(who);
  const buttoned = [];
  const moneys = moneyIncomes(o);                                                 // the money incomes: only in the All button's dropdown (owner 2026-12-05)
  for (const a of forkActs((x) => x.kind === 'choose_effect' && (x.args.apply === 'income_all' || moneys.some((e) => e.index === x.args.index)))) S.forkClaimed.add(a);
  for (const e of o.effects || []) {
    if (moneys.includes(e)) continue;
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
    b.classList.add('incbtn');
    bar.append(b); buttoned.push(e);
  }
  if (moneys.length) { bar.append(allIncomeButton(moneys, seat, mapId)); buttoned.push(...moneys); }          // (the rightmost income button, before Undo / Restart)
  let undo, can;                                                                  // the income list's Undo: the last income taken in this player's break (none taken, or a deck draw since: greyed out); Restart as in a take's menu
  if (takeBackLocal()) { const prev = prevMain(S.step); can = incomeStart(seat, S.step) < S.step; undo = () => { if (!can) return; S.takeDone = null; S.takeOpen = null; takeBack(prev); }; }
  else { const a = engineRewind('undo_last'); can = !!a && !S.forkBusy; undo = () => { if (!a || S.forkBusy) return; S.takeDone = null; S.takeOpen = null; playFork(a); }; }
  incomeTurnButtons(bar, seat, undo, S.step).disabled = !can || !!S.incomeAllRun;
  if (S.incomeAllRun) for (const n of bar.querySelectorAll('.turnbtn, .incbtn, .abtn')) { n.disabled = true; n.classList.add('busy'); }
  who.after(el('b', '', buttoned.length && buttoned.every(skippable) ? ' may resolve an effect' : ' must choose an effect'));
}
function effectButton(e) {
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
        const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS[key] || ICON_IDS['bonus:Fac']); i.alt = key; i.height = 44;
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
      const t = el('span', 'abtn deckbtn');
      t.append(el('b', '', 'Take the 16 reputation bonus'));
      wrap.append(bindActs(t, takes));
      if (skip.length) {
        const s = el('span', 'abtn deckbtn');
        s.append(el('b', '', 'Take 1 appeal instead'));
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
  if (e.kind === 'take' || e.kind === 'build') return null;                      // shown as the deck button / the pieces
  if (FORK && e.kind === 'search_discard' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && a.args.card).length) return null;       // (Horse Whisperer: the animal is taken in the lightbox, reveal.js `horseFork`)
  if (FORK && e.kind === 'adapt' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && Array.isArray(a.args.discard)).length) return null;       // (Adapt: the cards are discarded in the lightbox, reveal.js `adaptFork`)
  if (/^income_/.test(e.kind) && FORK && e.income) {                              // the break income: the source and what it pays ("Appeal: 16 money")
    const b = el('span', 'abtn deckbtn');
    const icon = amountIcon(e.income.res === 'xtoken' ? 'xtoken' : e.income.res, e.income.n);
    b.append(el('b', '', e.income.name + ':'), icon || el('b', '', ' ' + e.income.n + ' ' + e.income.res));
    return bindActs(b, forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && a.args.apply !== 'income_all'));
  }
  if (/^income_/.test(e.kind)) return null;                                      // the incomes of a break are paid by themselves (BGA shows them as log lines, not as a choice)
  if (FORK && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e) && Array.isArray(a.args.cards)).length && !CARD_PICKS.has(e.kind)) return null;       // (the cards are chosen in the hand: see forkBar; Sunbathing / Glide / Shark Attack have a button that opens the choice)
  const noMoveIn = FORK && e.kind === 'move_in' && !forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index).length;       // (a special enclosure with no animal of the zoo that could move in)
  const b = el('span', 'abtn deckbtn' + (e.enabled === false || noMoveIn ? ' off' : ''));          // (enabled: false = a button the rules do not allow now, e.g. the expedition without a person sponsor)
  const src = e.source && /^[ASPF]\d{3}$/.test(e.source) ? cardName(e.source) : '';
  const pbName = (e.kind === 'pbonus' || e.kind === 'project_bonus') && e.bonus ? placementBonusName(e.bonus) : '';              // (one of several placement bonuses of the building just placed)
  const SEARCH_ICON = { bird: ['Bird', 'r2c3'], herbivore: ['Herbivore', 'r2c4'], predator: ['Predator', 'r2c5'], primate: ['Primate', 'r2c6'], reptile: ['Reptile', 'r2c7'], marine: ['Sea animal', 'r2c8'] };
  if (e.reef && ICON_IDS.reef) {                                             // a Reef Dweller effect: "coral icon: the bonus", without the animal it comes from
    const ri = el('img', 'icon'); ri.decoding = 'sync'; ri.src = iconUrl(ICON_IDS.reef); ri.alt = 'Reef'; ri.height = 28;
    const bonus = e.kind === 'gain' ? amountIcon(e.res, e.n || 1) : null;
    b.append(ri, el('b', '', ':'), bonus || el('b', '', e.name || EFFECT_TEXT[e.kind] || e.kind.replace(/_/g, ' ')));
  } else if (e.kind === 'gain') {
    const ai = amountIcon(e.res, e.n || 1);                                  // ("Gain" + the counter's icon with the amount inside)
    if (ai) b.append(el('b', '', 'Gain'), ai); else b.append(el('b', '', 'Gain ' + (e.n || 1)), pic(e.res, 26));
    if (e.label || src) b.append(el('i', 'gainsrc', '(' + (e.label || src) + ')'));          // (an ability: its name, "Gain 3 appeal (pack)")
  } else if (e.kind === 'slot1') {                                             // Clever: the Cards action's (variant 4: side I pays 2 money, side II is free), an animal's, a bonus's or a map's: the Clever icon, with the price when there is one
    const ai = e.cost > 0 ? amountIcon('money', e.cost) : null;
    const ci = el('img', 'icon'); ci.decoding = 'sync'; ci.src = iconUrl(ICON_IDS['bonus:Clever']); ci.alt = 'Clever'; ci.height = 28;
    if (ai) b.append(el('b', '', 'Pay'), ai, el('b', '', ':'), ci);
    else if (e.cost > 0) b.append(el('b', '', 'Pay ' + e.cost + ' money:'), ci);
    else b.append(ci);
  } else if (e.kind === 'search_category' && SEARCH_ICON[e.category]) {        // a targeted search: "Find a {species}" with the species' search icon
    const [label, id] = SEARCH_ICON[e.category];
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28;
    b.append(el('b', '', 'Find a ' + label.toLowerCase()), i);
  } else if (pbName && e.bonus && amountIcon(e.bonus.type, e.bonus.value)) {            // money / X-token / reputation / appeal: "Gain" + the icon with the amount
    b.append(el('b', '', 'Gain'), amountIcon(e.bonus.type, e.bonus.value));
  } else if (pbName) {
    const id = e.bonus && ICON_IDS['bonus:' + e.bonus.type];
    if (id) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28; b.append(i); }
    b.append(el('b', '', pbName));
  } else if ((e.kind === 'wave' || e.kind === 'shark') && e.source === 'map14') {          // the placement bonus of map 14 that is its own effect: the same button (icon + name) as when it is one of several bonuses
    const id = ICON_IDS['bonus:' + (e.kind === 'wave' ? 'wave' : 'shark-attack')];
    if (id) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28; b.append(i); }
    b.append(el('b', '', e.kind === 'wave' ? 'Wave' : 'Shark Attack'));
  } else if (e.kind === 'gain_worker' && ICON_IDS['bonus:Worker']) {            // the worker of reputation 8
    const wi = el('img', 'icon'); wi.decoding = 'sync'; wi.src = iconUrl(ICON_IDS['bonus:Worker']); wi.alt = 'Worker'; wi.height = 28;
    b.append(el('b', '', 'Gain a worker'), wi);
  } else if (e.kind === 'continent') {                                          // map 9: "Remove a cube from [continent badge]" (the badge is round)
    b.append(el('b', '', 'Remove a cube' + (e.continent ? ' from' : '')));
    if (e.continent) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = '/badges/' + e.continent + '.webp'; i.alt = e.continent; i.height = 30; i.style.borderRadius = '50%'; b.append(i); }
  } else if (e.kind === 'pay_appeal') {                                          // "Pay 2 money: 1 appeal" with the icons
    const pay = amountIcon('money', 2), gain = amountIcon('appeal', 1);
    b.append(el('b', '', 'Pay'), pay || el('b', '', '2 money'), el('b', '', ':'), gain || el('b', '', '1 appeal'));
  } else if ((e.kind === 'pouch' || e.kind === 'store') && ICON_IDS[e.kind === 'pouch' ? 'bonus:Pouch' : 'bonus:store']) {          // the word and the icon of the ability
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS[e.kind === 'pouch' ? 'bonus:Pouch' : 'bonus:store']); i.alt = ''; i.height = 28;
    b.append(el('b', '', e.kind === 'pouch' ? 'Pouch' : 'Store'), i);
  } else if (e.kind === 'multiplier') {                                          // the Multiplier icon, not the word
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:Multiplier']); i.alt = 'Multiplier'; i.height = 28;
    b.append(i);
  } else {
    b.append(el('b', '', e.name || EFFECT_TEXT[e.kind] || e.kind.replace(/_/g, ' ')));
  }
  if (FORK && e.kind === 'multiplier' && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && typeof a.args.multiplier === 'string').length) {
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
  } else if (FORK && (e.kind === 'threshold2' || e.kind === 'upgrade') && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index && effectOption(a, e) && (a.args.upgrade || a.args.hire)).length) {
    b.classList.add('choosable');                                      // (click it: gain a worker or an upgrade, see forkBar)
    b.onclick = () => { S.thresholdMode = { index: e.index, stage: e.kind === 'upgrade' ? 'upgrade' : 'choose' }; refreshBar(); };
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
  return b;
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
    bar.append(who2, el('b', '', ' must discard ' + count + ' ' + o.discard.what + '(s)'));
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
    return;
  }
  if (o.take) {
    if (o.prompt === 'cards_take') bar.append(actionBadge(st));
    bar.append(who);
    takeBar(bar, o, seat);
    if (FORK) for (const e of o.effects || []) { const b = effectButton(e); if (b) bar.append(b); }          // (the other effects of the step are buttons too, not a list of sentences)
    return;
  }
  const effectsOnly = o.prompt === 'effects' && !o.take && !(o.pieces && o.pieces.length);       // (the effect buttons say it all)
  if (effectsOnly) bar.append(who);
  else bar.append(who, el('b', '', ' ' + promptSentence(o)));
  let shown = 0;
  const buttoned = [];                                         // (the effects with a button: whether all of them can be passed decides "must" / "may")
  const label = S.replay.steps[S.step].label || '';
  const drawn = /draw .* for (perception|hunter|scuba dive) effect/i.test(label);          // the cards of a reveal-and-keep effect have been drawn: the player now chooses
  for (const e of o.effects || []) {                          // every effect the player can resolve has its own button (in any order); automatic gains have none
    if (!FORK && e.kind === 'take_tile') {                    // (the replay: the tile is taken in the log's next line, there is nothing to click)
      bar.append(el('b', '', ' must choose a ' + (e.tile === 'partner' ? 'partner zoo' : 'university') + ' to gain'));
      shown++;
      continue;
    }
    if (e.kind === 'reveal' && drawn) {
      const n = e.n || 1;
      bar.append(el('b', '', ' must choose ' + n + ' card' + (n === 1 ? '' : 's') + ' to keep'));
      shown++;
      continue;
    }
    const b = effectButton(e);
    if (b) {
      bar.append(b); shown++; buttoned.push(e);
      const sk = FORK && e.kind === 'continent' && e.optional ? forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index)[0] : null;
      if (sk) {                                                                  // map 9: the removal can be passed, the marker stays and can be removed later
        const pb = el('button', 'forkmove passbtn', 'Pass');
        pb.type = 'button'; pb.disabled = S.forkBusy;
        pb.onclick = () => { if (!S.forkBusy) playFork(sk); };
        S.forkClaimed.add(sk); bar.append(pb);
      }
    }
  }
  const all = FORK ? (o.effects || []).find((x) => x.income_all) : null;               // the break: one button takes every money income at once
  if (all) {
    const ab = el('span', 'abtn deckbtn');
    ab.append(el('b', '', 'Take all money income:'), amountIcon('money', all.income_all) || el('b', '', ' ' + all.income_all + ' money'));
    bar.append(bindActs(ab, forkActs((a) => a.kind === 'choose_effect' && a.args.index === all.index && a.args.apply === 'income_all')));
    shown++;
  }
  for (const [kind, n] of Object.entries(o.kinds)) {
    if (kind === 'place_building' && o.pieces && o.pieces.length) continue;      // shown as the pieces themselves
    if (!FORK && kind === 'skip_effect') continue;                                  // (an option of the engine; BGA has no such button)
    if (kind === 'choose_effect' || kind === 'take_cards' || (o.prompt === 'effects' && kind === 'place_building')) continue;      // shown as the effect buttons / cards
    const b = el('span', 'abtn gen');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    if (n > 1) b.append(el('i', '', '×' + n));
    bar.append(b);
  }
  if (!Object.keys(o.kinds).length) bar.append(el('span', 'abtn gen off', 'nothing to choose'));
  if (effectsOnly && bar.querySelector('.abtn')) who.after(el('b', '', (o.effects || []).length && (o.effects || []).every((x) => /^income_/.test(x.kind)) ? ' must select income bonus'
    : buttoned.length && buttoned.every(skippable) ? ' may resolve an effect' : ' must choose an effect'));       // (an effect without a prompt of its own, or several waiting)
  if (effectsOnly && !bar.querySelector('.abtn') && !shown) bar.hidden = true;                // only automatic gains are pending: nothing for the player to do
}

// every button of the prompt bar is capitalised as a title ("Find a Sponsor", "Place a Kiosk"): the first letter of each word but the small ones; Undo / Restart keep their text
const SMALL_WORDS = new Set(['a', 'an', 'the', 'of', 'to', 'for', 'in', 'on', 'at', 'or', 'and', 'with', 'from', 'by', 'as']);
export const capTitle = (s, first = true) => s.replace(/(^|[\s(:])([a-z])([a-z']*)/g, (m, pre, c, rest, off) => ((!first || off > 0 || pre === '' && false) && SMALL_WORDS.has(c + rest) ? m : pre + c.toUpperCase() + rest));
function capitaliseButtons(bar) {
  for (const node of bar.querySelectorAll('button:not(.turnbtn), .abtn')) {
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let t = walker.nextNode(), first = true; t; t = walker.nextNode(), first = false) { const c = capTitle(t.data, first); if (c !== t.data) t.data = c; }
  }
}
// The break is announced (Fork UI audit: the bar went from the Confirm of the turn straight to the discards): the mug of the break counter in front of the name on every
// decision of the break (the hand-limit discard, the income), not in the Confirm gate of the turn that triggered it. Set after every redraw of the bar, whichever code drew it.
function breakMark(bar) {
  const cur = S.replay && S.replay.steps && S.replay.steps[S.step];
  const on = !!(cur && cur.options && cur.options.in_break) && !bar.dataset.gate && !bar.hidden && !bar.classList.contains('historybar') && !(FORK && pastStep());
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
