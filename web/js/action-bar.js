// [module] The action bar at the top (replay: current action; fork / sandbox: the playable controls), prompts and draft marks.
import { $, el, seatColor, seatName, seatText } from './util.js';
import { FORK, PLAY, S, SANDBOX } from './state.js';
import { canChoosePov, curState, seatOrder } from './pov.js';
import { bindPreview, cardMarks, cardName, orderedKeys } from './cards.js';
import { ACTION_ICON, ACTION_NAMES, ICON_IDS, iconUrl, pic } from './icons.js';
import { placementBonusName } from './bonus-names.js';
import { amountIcon } from './log-labels.js';
import { renderDock } from './dock.js';
import { CARD_TOKEN_ICON, CARD_TOKEN_TEXT } from './side-panel.js';
import { forkBar, keepSel, playFork } from './fork.js';
import { render } from './main.js';
import { atEnd, atStart, go, stepBy } from './playback.js';
import { frameKind } from './frames.js';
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
export const forkActs = (pred) => (FORK && S.replay.steps[S.step].actions || []).filter(pred || (() => true));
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
export const forkSingleSelect = () => S.marketMode !== null || !!S.snapMode || forkActs((a) => a.kind === 'choose_effect' && typeof a.args.card === 'string' && effectKindOf(a) === 'endgame_discard').length > 0 || forkActs(cardPickAct).length > 0 || forkActs((a) => a.args && a.args.card && !a.args.from_display && ['play_animal', 'play_sponsor', 'sponsor_side'].includes(a.kind)).length > 0;
export function afterMark() {                                             // a card was (de)selected: an animal's selection also changes the enclosures of the zoo
  if (forkActs((a) => a.kind === 'play_animal' && 'x' in a.args).length) render(); else refreshBar();
}
export function refreshBar() { actionBar(curState()); if (FORK) forkBar(); }
// Undo / Restart turn of the fork: undo goes back one step, restart to the choice of the action card at the start of the turn; neither goes back over a step that
// cannot be taken back (cards drawn, a search / pilfer choice: `irreversible` from the server)
function turnTargets(turn, active) {
  const same = (k) => k >= 0 && S.replay.steps[k].state.turn === turn && S.replay.steps[k].state.active_player === active;
  const irrev = (k) => !!S.replay.steps[k].irreversible;
  if (S.step <= 0 || irrev(S.step) || !same(S.step - 1)) return { undo: null, restart: null };
  let j = S.step - 1;
  for (let k = S.step - 1; same(k); k--) {
    const sk = S.replay.steps[k];
    if (sk.options && sk.options.prompt === 'choose_action_card' && !sk.options.only) j = k;
    if (irrev(k)) { j = k; break; }
  }
  return { undo: S.step - 1, restart: j };
}
export function turnButtons(bar, turn, active, confirm) {
  const t = turnTargets(turn, active);
  for (const [cls, label, tip, target] of [...(confirm ? [['confirm', 'Confirm', 'Confirm the turn and pass to the next player', 0]] : []),
                                           ['undo', 'Undo last step', 'Take back the last step (not possible after cards were drawn or a search / pilfer choice)', t.undo],
                                           ['restart', 'Restart turn', 'Take back the steps of the turn, to the choice of the action card (no further back than a step that cannot be taken back)', t.restart]]) {
    const b = el('button', 'turnbtn ' + cls, label);
    b.type = 'button'; b.title = tip;
    b.disabled = cls !== 'confirm' && target === null;
    b.onclick = () => { if (cls === 'confirm') { S.forkConfirmed = S.step; refreshBar(); renderDock(curState()); } else go(target); };          // (the turn is passed on: the hand of the next seat opens, dock.js `autoSeat`)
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
    const head = el('div', 'drafthead actionhead', 'Action card draft');       // (always this text, in the teal ribbon of parkposter.css; the player is only in the tooltip)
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
      card.addEventListener('click', () => { if (draftMarks.has(mark)) draftMarks.delete(mark); else draftMarks.add(mark); card.classList.toggle('marked'); });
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
  bar.replaceChildren();
  bar.classList.remove('draftbar');
  if (bar === $('actionbar')) { noteLightbox(); clearReveal(); }                                  // (the lightbox of a Perception / Scavenging / Hunter / Scuba Dive reveal, reveal.js: drawn again below when it is still on show)
  const popup = bar === $('actionbar') && !FORK ? draftPopup() : null;       // replay: the action card draft is not drawn into the move bar (the cards are far too high for it) but into a lightbox over the boards
  if (popup) { popup.hidden = true; popup.replaceChildren(); popup.classList.remove('lbhide'); }
  const cur = S.replay.steps[S.step], o = cur.options;
  if (kind === 'text') { bar.hidden = true; return; }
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
  // are only shown, greyed out; in the game Confirm passes the turn, Undo takes back the last effect that can be taken back, Restart turn all of them
  const before = S.step > 0 ? S.replay.steps[S.step - 1].state : null;
  if (turnEnds(S.step) && kind !== 'decision' && !(FORK && S.forkConfirmed === S.step) && !PLAY && !SANDBOX) {
    bar.hidden = false;
    S.forkGate = FORK;
    const who = el('span', 'who', seatName(before.active_player));
    who.style.color = seatText(before.active_player);
    bar.append(who, el('b', '', ' must confirm or restart your turn'));
    if (FORK) turnButtons(bar, before.turn, before.active_player, true);
    else for (const [cls, label, tip] of [['confirm', 'Confirm', 'Confirm the turn and pass to the next player'],
                                          ['undo', 'Undo last step', 'Take back the last effect (only if it can be taken back)'],
                                          ['restart', 'Restart turn', 'Take back all the steps of the turn (to its start or the last effect that cannot be taken back)']]) {
      const b = el('button', 'turnbtn ' + cls, label);
      b.type = 'button'; b.disabled = true; b.title = tip + ' - not available in the replay';
      bar.append(b);
    }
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
  const who = el('span', 'who', seatName(seat));
  who.style.color = seatText(seat);
  bar.append(who, el('b', '', o && o.only ? ' must choose the second action' : hyp ? " may use one of the opponent's first three action cards" : ' must choose an action card'));
  cardsShown.forEach((a, i) => {
    const b = el('span', 'abtn acbtn' + (a.level === 2 ? ' lvl2' : '') + (o && (!o.cards[a.type] || (FORK && (o.unusable || []).includes(a.type))) ? ' off' : ''));       // (greyed out: the engine does not offer it)
    const cut = 2 * (a.tokens || []).filter((t) => t === 'Constriction').length;                     // (each Constriction token on the card takes 2 strength, never below 1: engine/venom.py)
    const str = Math.max(1, i + 1 + spent - cut);
    b.title = ACTION_NAMES[a.type] + (a.level === 2 ? ' II' : '') + ', strength ' + str + ' (up to ' + (str + p.x_tokens) + ' with X tokens)' + (cut ? ', 2 less per Constriction token' : '');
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
      b.title = S.skipMode ? 'Put ' + ACTION_NAMES[a.type] + ' back to slot 1 and gain an X token' : 'Choose ' + ACTION_NAMES[a.type] + (S.forkSpend ? ', spending ' + S.forkSpend + ' X token' + (S.forkSpend === 1 ? '' : 's') : '');
      b.onclick = () => {
        const pool = fa.filter((x) => (S.skipMode ? x.kind === 'skip_action' && x.args.type === a.type && !x.args.repeat && !!x.args.hypnosis === hyp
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
    btn.type = 'button'; btn.title = label; btn.disabled = off; btn.setAttribute('aria-label', label);
    return btn;
  };
  const maxSpend = o ? Math.max(0, ...Object.values(o.cards).flat()) : p.x_tokens;       // the most X tokens the engine lets the player spend
  const x = el('span', 'abtn xbtn');
  x.title = 'X tokens that can raise the strength of the chosen card';
  x.append(el('b', '', FORK ? S.forkSpend : spent), pic('xtoken_ns', 26));          // (the X tokens that will be spent on this action, 0 to start with: not the ones the player has)
  const minus = xs('−', 'Spend one X token less', FORK ? S.forkSpend === 0 : spent === 0);
  const plus = xs('+', 'Spend one more X token to raise the strength', FORK ? !fa.some((x) => x.kind === 'choose_action_card' && x.args.spend > S.forkSpend) : o ? maxSpend - spent <= 0 : p.x_tokens === 0);
  if (FORK) {
    minus.onclick = () => { S.forkSpend--; refreshBar(); };
    plus.onclick = () => { S.forkSpend++; refreshBar(); };
  }
  bar.append(minus, x, plus);
  // or put one of the action cards back to slot 1 and gain an X token (not possible at the maximum of 5)
  const canGain = FORK ? fa.some((x) => x.kind === 'skip_action' && !!x.args.hypnosis === hyp) : o ? (hyp ? (o.skip_hypnosis || []).length > 0 : o.skip.length > 0) : p.x_tokens < 5;
  const gain = el('span', 'abtn gainx' + (canGain ? '' : ' off') + (FORK && S.skipMode ? ' on' : ''));
  if (FORK && canGain) {
    gain.classList.add('choosable');
    gain.onclick = () => { S.skipMode = !S.skipMode; refreshBar(); };
  }
  gain.title = !canGain ? 'Not possible now (the maximum is 5 X tokens)' : 'Instead of an action: put one action card back to slot 1 and gain an X token';
  const rawIcon = (id, h) => { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = h; return i; };
  gain.append(rawIcon('r6c6', 30), el('b', '', ':'), rawIcon('r5c6', 26));
  bar.append(gain);
}

// taking cards: what it is for, and the button to draw from the deck; the display cards that can be taken are the ones not greyed out
const SOURCE_TEXT = { bonus: 'placement bonus', 'reputation track': 'reputation track', association4: 'association', map13: 'map bonus' };
// the action card of the running action with its strength, as in front of BGA's prompt
function actionBadge(st) {
  const ca = st.current_action || {};
  const holder = ca.owner != null ? ca.owner : ca.seat;                                          // (Hypnosis: the card is in the other player's row)
  const card = (st.players[holder] && st.players[holder].action_cards[ca.slot - 1]) || {};      // (the log-built state only knows the slot of the card)
  const type = ca.type || card.type, level = ca.level || card.level;
  const b = el('span', 'abtn acbtn' + (level === 2 ? ' lvl2' : ''));
  const o = (FORK && S.replay.steps[S.step].options) || {};          // (live / fork: what is left to spend in a Sponsors or Build action, in place of the card's strength)
  const left = o.sponsors && typeof o.sponsors.left === 'number' ? o.sponsors.left : o.build && typeof o.build.remaining === 'number' ? o.build.remaining : ca.strength;
  b.title = (ACTION_NAMES[type] || '') + (level === 2 ? ' II' : '') + ', strength ' + ca.strength + (left !== ca.strength ? ' (' + left + ' left)' : '');
  if (!type) return document.createTextNode('');                  // (a build from a bonus / effect has no action card: no empty chip)
  b.append(pic(ACTION_ICON[type], 22), el('b', '', left));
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
      b.title = 'University: ' + a.args.category;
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
      b.title = 'Support ' + cardName(project);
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
      b.title = (S.assocMode === 'partner' ? 'Partner zoo: ' : 'University: ') + name.replace(/^fac-/, '').replace(/-/g, ' ') + (list[0].args.supply ? ' (from the supply)' : '');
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
  bar.append(el('b', '', ' must perform an association task'));
  for (const [task, n] of Object.entries(o.association.tasks)) {
    const b = el('span', 'abtn deckbtn');
    b.title = task + ': ' + n + (n === 1 ? ' possibility' : ' possibilities');
    const tile = (id, tip) => { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = tip; i.height = 34; return i; };
    if (task === 'reputation') b.append(el('b', '', 'Take 2'), pic('reputation', 26));
    else if (FORK && task === 'partner') { b.append(tile(ICON_IDS['bonus:Partner-Zoo'], TASK_TEXT.partner)); b.title = TASK_TEXT.partner + ': choose the partner zoo'; }
    else if (FORK && task === 'university') { b.append(tile(ICON_IDS['bonus:Fac'], TASK_TEXT.university)); b.title = TASK_TEXT.university + ': choose the university'; }
    else b.append(el('b', '', TASK_TEXT[task] || task));
    if (FORK && task === 'conservation') for (const a of forkActs((x) => x.kind === 'association_task' && x.args.task === task)) S.forkClaimed.add(a);          // (the projects are chosen after the button was clicked)
    if (FORK && (task === 'partner' || task === 'university' || task === 'conservation')) {
      b.classList.add('choosable');
      b.onclick = () => { S.assocMode = task; refreshBar(); };
    } else bindActs(b, forkActs((a) => a.kind === 'association_task' && a.args.task === task));
    bar.append(b);
  }
  for (const [kind, n] of Object.entries(o.kinds)) {
    if (kind === 'association_task') continue;
    const b = el('span', 'abtn gen');
    b.title = kind + ': ' + n + (n === 1 ? ' option' : ' options');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    bar.append(b);
  }
}
// the Sponsors action: play a sponsor (click it in the hand; the cards that cannot be played are greyed out) or break for money
function sponsorsBar(bar, o) {
  const sp = o.sponsors;
  const text = sp.played ? ' may play another sponsor card' : sp.level >= 2 ? ' must play sponsor cards from hand or display or break for money' : ' must play one sponsor card from hand or break for money';
  bar.append(el('b', '', text));
  if (sp.can_break) {
    const b = el('span', 'abtn deckbtn');
    b.title = 'Instead of playing a sponsor: advance the break token by the strength and gain money';
    b.append(el('b', '', 'Break ' + sp.strength + ', Gain ' + sp.gain));
    bindActs(b, forkActs((a) => a.kind === 'sponsor_break'));
    bar.append(b);
  }
  for (const [kind, n] of Object.entries(o.kinds)) {
    if (kind === 'play_sponsor' || kind === 'sponsor_break') continue;
    const b = el('span', 'abtn gen');
    b.title = kind + ': ' + n + (n === 1 ? ' option' : ' options');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    bar.append(b);
  }
}
function takeBar(bar, o, seat) {
  const t = o.take;
  let text;
  if (t.remaining !== undefined) {                      // the Cards action: draw (and discard) or snap
    const n = t.remaining, s = n === 1 ? ' card' : ' cards';
    text = ' must ' + (t.all_at_once && n > 1 ? 'draw ' + n + (t.taken ? ' more' : '') + s + ' from the deck' : 'take ' + n + (t.taken ? ' more' : '') + s + (t.range.length ? ' from deck or display in reputation range' : ' from deck')) + (t.discard ? ' (and discard ' + t.discard + ')' : '')
      + (t.snapping && !t.taken ? ' or snap ' + t.snaps_left + ' card(s)' : '');
  }
  else {
    const src = t.source ? (SOURCE_TEXT[t.source] || (/^[ASPF]\d{3}$/.test(t.source) ? cardName(t.source) : t.source)) : '';
    text = ' must ' + (t.is_snap ? 'snap 1 card from the display' + (t.small ? ' (a small animal)' : '') : 'take 1 card from display in reputation range') + (src ? ' (' + src + ')' : '');
  }
  bar.append(el('b', '', text));
  if (t.deck && !t.range_only) {
    const b = el('span', 'abtn deckbtn');
    b.title = 'Draw from the deck';
    if (t.reef && ICON_IDS.reef) { const ri = el('img', 'icon'); ri.decoding = 'sync'; ri.src = iconUrl(ICON_IDS.reef); ri.alt = 'Reef'; ri.height = 28; b.append(ri, el('b', '', ':')); b.title = 'Reef Dweller effect: draw from the deck'; }          // (a Reef Dweller effect: the coral icon)
    const deckActs = forkActs((a) => a.kind === 'take_cards' && a.args.mode === 'deck');
    const counts = deckActs.map((a) => a.args.count || 1);
    if (!t.all_at_once && t.deck > 1 && deckActs.length > 1) {       // (owner, 2026-11-25: two buttons, "draw 1" and "draw all", each does what it says; no menu of 1 / 2 / 3)
      const one = deckActs[counts.indexOf(Math.min(...counts))], all = deckActs[counts.indexOf(Math.max(...counts))];
      b.append(el('b', '', 'Draw 1 card from deck'));
      bindActs(b, [one]);
      bar.append(b);
      const b2 = el('span', 'abtn deckbtn');
      b2.title = 'Draw from the deck';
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
function effectButton(e) {
  if (e.kind === 'gain' && AUTOMATIC_GAINS.has(e.res) && !(FORK && forkActs((a) => a.kind === 'choose_effect' && a.args.index === e.index).length)) return null;       // (a money / X token gain that happens by itself has no button; one the player has to collect does)
  if (e.kind === 'build' && FORK && /^Crane:/.test(e.name || '')) {                 // BDW2: the enclosure next to the crane may be repositioned, in any order with the animal's ability and gains
    const moves = forkActs((a) => a.kind === 'place_building' && a.args.move);
    if (!moves.length) return null;
    const cb = el('span', 'abtn deckbtn choosable');
    cb.title = 'Crane: move the enclosure you just filled (optional): click it, then a hex of the zoo for its anchor';
    cb.append(el('b', '', 'Reposition (crane)'));
    cb.onclick = () => {
      S.placement = { seat: moves[0].player, type: moves[0].args.type, extra: false, move: true, x: null, y: null, rot: 0 };
      render();
      const board = document.querySelectorAll('.zoo')[moves[0].player];
      if (board) board.scrollIntoView({ block: 'center', behavior: 'smooth' });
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
        b.title = (list[0].args.partner ? 'Partner zoo: ' : 'University: ') + String(key).replace(/^fac-/, '').replace(/-/g, ' ') + (e.optional ? ' (optional)' : '');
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
      t.title = 'Take the bonus of the 16 reputation space (it leaves the board)';
      t.append(el('b', '', 'Take the 16 reputation bonus'));
      wrap.append(bindActs(t, takes));
      if (skip.length) {
        const s = el('span', 'abtn deckbtn');
        s.title = 'Gain 1 appeal now; the bonus stays on the 16 reputation space for later';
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
    b.title = 'Marketing: play a sponsor from your hand for its level in money';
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
    b.title = 'Income: ' + e.income.name;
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
  b.title = (pbName ? (e.kind === 'project_bonus' ? 'Project bonus: ' : 'Placement bonus: ') + pbName : e.name || EFFECT_TEXT[e.kind] || e.kind) + (src ? ' (' + src + ')' : '') + (e.optional ? ' - optional' : '');
  const SEARCH_ICON = { bird: ['Bird', 'r2c3'], herbivore: ['Herbivore', 'r2c4'], predator: ['Predator', 'r2c5'], primate: ['Primate', 'r2c6'], reptile: ['Reptile', 'r2c7'], marine: ['Sea animal', 'r2c8'] };
  if (e.reef && ICON_IDS.reef) {                                             // a Reef Dweller effect: "coral icon: the bonus", without the animal it comes from
    const ri = el('img', 'icon'); ri.decoding = 'sync'; ri.src = iconUrl(ICON_IDS.reef); ri.alt = 'Reef'; ri.height = 28;
    const bonus = e.kind === 'gain' ? amountIcon(e.res, e.n || 1) : null;
    b.append(ri, el('b', '', ':'), bonus || el('b', '', e.name || EFFECT_TEXT[e.kind] || e.kind.replace(/_/g, ' ')));
    b.title = 'Reef Dweller effect: ' + (e.name || EFFECT_TEXT[e.kind] || e.kind) + (src ? ' (' + src + ')' : '');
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
    b.title = 'Clever: put any action card on slot 1' + (e.cost > 0 ? ', for ' + e.cost + ' money' : ', free') + ' - optional';
  } else if (e.kind === 'search_category' && SEARCH_ICON[e.category]) {        // a targeted search: "Find a {species}" with the species' search icon
    const [label, id] = SEARCH_ICON[e.category];
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(id); i.alt = ''; i.height = 28;
    b.append(el('b', '', 'Find a ' + label.toLowerCase()), i);
    b.title = 'Search the deck for the first ' + label.toLowerCase() + ' card';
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
    b.title = 'Reputation track: gain a worker';
  } else if (e.kind === 'continent') {                                          // map 9: "Remove a cube from [continent badge]" (the badge is round)
    b.append(el('b', '', 'Remove a cube' + (e.continent ? ' from' : '')));
    if (e.continent) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = '/badges/' + e.continent + '.webp'; i.alt = e.continent; i.height = 30; i.style.borderRadius = '50%'; b.append(i); }
    b.title = 'Map 9: remove a continent marker' + (e.continent ? ' (' + e.continent + ')' : '') + ' for a bonus - optional';
  } else if (e.kind === 'pay_appeal') {                                          // "Pay 2 money: 1 appeal" with the icons
    const pay = amountIcon('money', 2), gain = amountIcon('appeal', 1);
    b.append(el('b', '', 'Pay'), pay || el('b', '', '2 money'), el('b', '', ':'), gain || el('b', '', '1 appeal'));
    b.title = 'Pay 2 money to gain 1 appeal - optional';
  } else if ((e.kind === 'pouch' || e.kind === 'store') && ICON_IDS[e.kind === 'pouch' ? 'bonus:Pouch' : 'bonus:store']) {          // the word and the icon of the ability
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS[e.kind === 'pouch' ? 'bonus:Pouch' : 'bonus:store']); i.alt = ''; i.height = 28;
    b.append(el('b', '', e.kind === 'pouch' ? 'Pouch' : 'Store'), i);
  } else if (e.kind === 'multiplier') {                                          // the Multiplier icon, not the word
    const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['bonus:Multiplier']); i.alt = 'Multiplier'; i.height = 28;
    b.append(i);
    b.title = 'Multiplier: put a Multiplier token on one of the action cards' + (src ? ' (' + src + ')' : '');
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
  else bar.append(who, el('b', '', ' ' + (PROMPT_TEXT[o.prompt] || 'must decide (' + o.prompt + ')')));
  let shown = 0;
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
      bar.append(b); shown++;
      const sk = FORK && e.kind === 'continent' && e.optional ? forkActs((a) => a.kind === 'skip_effect' && a.args.index === e.index)[0] : null;
      if (sk) {                                                                  // map 9: the removal can be passed, the marker stays and can be removed later
        const pb = el('button', 'forkmove', 'Pass');
        pb.type = 'button'; pb.title = 'Keep the marker: it can be removed later'; pb.disabled = S.forkBusy;
        pb.onclick = () => { if (!S.forkBusy) playFork(sk); };
        S.forkClaimed.add(sk); bar.append(pb);
      }
    }
  }
  const all = FORK ? (o.effects || []).find((x) => x.income_all) : null;               // the break: one button takes every money income at once
  if (all) {
    const ab = el('span', 'abtn deckbtn');
    ab.title = 'Take all the money incomes of the break at once';
    ab.append(el('b', '', 'Take all money income:'), amountIcon('money', all.income_all) || el('b', '', ' ' + all.income_all + ' money'));
    bar.append(bindActs(ab, forkActs((a) => a.kind === 'choose_effect' && a.args.index === all.index && a.args.apply === 'income_all')));
    shown++;
  }
  for (const [kind, n] of Object.entries(o.kinds)) {
    if (kind === 'place_building' && o.pieces && o.pieces.length) continue;      // shown as the pieces themselves
    if (!FORK && kind === 'skip_effect') continue;                                  // (an option of the engine; BGA has no such button)
    if (kind === 'choose_effect' || kind === 'take_cards' || (o.prompt === 'effects' && kind === 'place_building')) continue;      // shown as the effect buttons / cards
    const b = el('span', 'abtn gen');
    b.title = kind + ': ' + n + (n === 1 ? ' option' : ' options');
    b.append(el('b', '', KIND_LABEL[kind] || kind.replace(/_/g, ' ')));
    if (n > 1) b.append(el('i', '', '×' + n));
    bar.append(b);
  }
  if (!Object.keys(o.kinds).length) bar.append(el('span', 'abtn gen off', 'nothing to choose'));
  if (effectsOnly && bar.querySelector('.abtn')) who.after(el('b', '', (o.effects || []).length && (o.effects || []).every((x) => /^income_/.test(x.kind)) ? ' must select income bonus' : ' must choose an effect to resolve'));       // (an effect without a prompt of its own, or several waiting)
  if (effectsOnly && !bar.querySelector('.abtn') && !shown) bar.hidden = true;                // only automatic gains are pending: nothing for the player to do
}

// every button of the prompt bar is capitalised as a title ("Find a Sponsor", "Place a Kiosk"): the first letter of each word but the small ones; Undo / Restart turn keep their text
const SMALL_WORDS = new Set(['a', 'an', 'the', 'of', 'to', 'for', 'in', 'on', 'at', 'or', 'and', 'with', 'from', 'by', 'as']);
export const capTitle = (s, first = true) => s.replace(/(^|[\s(:])([a-z])([a-z']*)/g, (m, pre, c, rest, off) => ((!first || off > 0 || pre === '' && false) && SMALL_WORDS.has(c + rest) ? m : pre + c.toUpperCase() + rest));
function capitaliseButtons(bar) {
  for (const node of bar.querySelectorAll('button:not(.turnbtn), .abtn')) {
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let t = walker.nextNode(), first = true; t; t = walker.nextNode(), first = false) { const c = capTitle(t.data, first); if (c !== t.data) t.data = c; }
  }
}
{
  const bar = $('actionbar');
  if (bar) new MutationObserver(() => capitaliseButtons(bar)).observe(bar, { childList: true, subtree: true });
}
