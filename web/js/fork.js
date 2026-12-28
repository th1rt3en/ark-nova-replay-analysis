// [module] Fork mode: starts from a replay step, posts moves with their state to the server, placement controls, move flow.
import { cardAnimationsBusy } from './card-motion.js';
import { stageBreaks } from './break-stages.js';
import { $, el, seatColor, seatName, seatText, svg } from './util.js';
import { FORK, PLAY, S, SANDBOX, params } from './state.js';
import { placementCells, spriteOf, zooBoard } from './board.js';
import { encUrl } from './winter.js';
import { showForkBeta } from './forkbeta.js';
import { associationStrip, bonusPanel, slotGlyph } from './association.js';
import { curState, orientParam, povParam } from './pov.js';
import { cardMarks, cardName, orderedKeys } from './cards.js';
import { ACTION_ICON, ICON_IDS, iconUrl, pic } from './icons.js';
import { closedAnimal, openAnimal, autoEffectAct, sharkActs, snapPickOpen, sponsorChoice, sponsorGated } from './action-bar.js';
import { revealBar } from './reveal.js';
import { heldDeadSkip, secondSnap, undoTarget, markAutoRun, snapPrompt, snapWho, snapViewActive, cardSnapOpen, deadEffect, blockedBuild, optionalOnly, passAllOptional, forkActs, projectCancel, stepCancel, CARD_PICKS, GATED_PICKS, MAP_PICKS, promptSentence, incomeBarOn, takeAllowed, animalsChoicePending, bpickInfo, cardPickAct, pastStep, pickCardOf, refreshBar, turnButtons, speciesChoiceOpen, assocViewOf } from './action-bar.js';
const FINISH_KINDS = new Set(['finish_animals', 'finish_build', 'finish_sponsors', 'finish_association']);          // (the end of a level II action: a Pass)
import { parkChoice } from './park.js';
import { placementBonusName } from './bonus-names.js';
import { playLive, playTurnButtons, playWaitingBar, studyBar } from './play.js';
import { renderDock } from './dock.js';
import { CARD_TOKEN_ICON } from './side-panel.js';
import { render, renderZoos } from './main.js';
import { bonusTile } from './shared.js';
import { SLOT_NAMES, slotTargets } from './projects.js';
import { amountIcon, labelNode } from './log-labels.js';
import { closeMapLightbox, mapLightbox, mapMust } from './maplightbox.js';
import { sbChanging, sbMeta, sbPlaceBar, sbReplenishBar, sbSave, sbSetupBar } from './sandbox.js';
import { buildMoveList, go, goFree } from './playback.js';
import { clearFork, forkLink, saveFork, seedText } from './forksave.js';
import { expandLagoonDeal, lagoonDealBoards } from './lagoon-deal.js';
import { showEngineEnd } from './endshow.js';
import { nextForkSeed, packed } from './load.js';
import { passSteps } from './bar-pass.js';
import { BONUS_TOKEN_TYPES } from './assoc-motion-plan.js';


// The pop-up of a fork (the Fork button of the control panel): where the fork comes from, the seed, restart, link and export. Styled like the Settings pop-up (parkposter.css `#forkModal`).
// the pop-up's buttons: an icon and a label (`setLabel` changes the label only, the icon stays)
const FORK_ICONS = {
  same: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>',
  dice: '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><circle cx="8.5" cy="8.5" r="1.4" fill="currentColor"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/><circle cx="15.5" cy="15.5" r="1.4" fill="currentColor"/>',
  link: '<path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
  exp: '<path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M4 20h16"/>',
};
function iconButton(icon, label, title) {
  const b = el('button'); b.type = 'button'; b.title = title;
  const i = el('span', 'fbi'); i.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">' + FORK_ICONS[icon] + '</svg>';
  b.append(i, el('span', 'fbl', label));
  return b;
}
const setLabel = (b, text) => { const l = b.querySelector('.fbl'); if (l) l.textContent = text; else b.textContent = text; };
// a group of the pop-up: a small label above its buttons ("Fork again": a two-part switch; "Share": two smaller buttons)
function forkGroup(label, kind, ...buttons) {
  const g = el('div', 'forkgroup ' + kind);
  const row = el('div', kind === 'forkseg' ? 'forksegbtns' : 'forkminorbtns');
  row.append(...buttons);
  g.append(el('span', 'forkglabel', label), row);
  return g;
}

function forkDialog(rows, note, sub) {
  const modal = el('div', 'modal'); modal.id = 'forkModal'; modal.hidden = true;
  const box = el('div', 'modalbox'); box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', 'Fork');
  const head = el('div', 'modalhead');
  const x = el('button', 'modalx'); x.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4L20 20M20 4L4 20" stroke="currentColor" stroke-width="4.2" stroke-linecap="round" fill="none"/></svg>'; x.type = 'button'; x.setAttribute('aria-label', 'Close'); x.onclick = closeForkDialog;
  head.append(el('b', '', 'Fork'), ...(sub ? [sub] : []), x);                 // (sub: the table and the seed under the title)
  const panel = el('div', 'forkdlgbody');
  panel.append(...rows);
  const foot = el('div', 'forkfoot');
  foot.append(note);
  const help = el('div', 'forkhelp');                                       // (the strip under the note: where to report issues, owner 2026-12-11)
  const dc = el('a', '', 'Discord server'); dc.href = 'https://discord.gg/uUSQE2BEte'; dc.target = '_blank'; dc.rel = 'noopener noreferrer';
  const line = el('span'); line.append('Found a bug? Please report it on our ', dc, '.'); help.append(line);       // (one span: in the flex strip a loose text node loses its trailing space)
  box.append(head, panel, foot, help);
  modal.append(box);
  modal.addEventListener('mousedown', (e) => { if (e.target === modal) closeForkDialog(); });          // (a click beside the window closes it)
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !modal.hidden) { e.preventDefault(); e.stopImmediatePropagation(); closeForkDialog(); } }, true);
  document.body.append(modal);
}
export function openForkDialog() { const m = $('forkModal'); if (m) { m.hidden = false; m.querySelector('.modalx')?.focus(); } }
export function closeForkDialog() { const m = $('forkModal'); if (m) m.hidden = true; }

export function initFork() {
  document.title = 'Fork - Park Nova';
  if (params.get('new') === '1') showForkBeta();                             // (the Beta notice: only a fork just opened from the replay's Fork button, `new=1`; the short address below drops it, so F5 and Fork again do not show it; a copied Fork URL carries it too)
  const box = $('forkinfo');
  box.hidden = false;
  const back = el('a', '', '#' + S.replay.table_id);
  back.target = '_blank'; back.rel = 'noopener';                            // (the replay opens in a new tab: the fork stays as it is)
  const parent = S.forkInfo.parent_fork;                                     // (a fork of an exported fork: the way back is that fork's replay)
  back.href = '/observation-tower?table=' + encodeURIComponent(S.replay.table_id) + (parent ? '&fork=' + encodeURIComponent(parent) : '') + '#' + S.forkInfo.move;       // (the replay's address of the fork point, as the server found it: replay/fork.py `move_addresses`)
  const link = (n) => forkLink({ move: S.forkInfo.move, seed: n, pov: S.pov, orient: S.orient, fork: parent, source: params.get('source') });       // (forksave.js: the short address)
  const again = (v) => {
    if (S.replay.steps.length > S.forkAt + 1 && !confirm('Start the fork again? The moves you made are lost.')) return;
    clearFork();                                                            // (the moves kept in the tab go too: the fork starts from its first step)
    location.assign(link(v));
  };
  const use = iconButton('same', 'Same seed', 'Reload the fork from the same position with the same seed');
  use.onclick = () => again(String(S.forkInfo.seed - 1));
  const shuffle = iconButton('dice', 'New seed', 'Reload the fork from the same position with a new seed');
  shuffle.onclick = () => again(String(nextForkSeed()));                   // (the next seed number of the table, load.js `nextForkSeed`)
  const copy = iconButton('link', 'Copy Fork URL', 'Share a link to this fork (same position and seed, but without your moves)');
  copy.onclick = async () => {
    const url = location.origin + link(S.forkInfo.seed - 1) + '&new=1';          // (`new=1`: whoever opens the link sees the Beta notice once, forkbeta.js)                 // (a log kept in this browser, source=upload: the link opens here only)
    try { await navigator.clipboard.writeText(url); setLabel(copy, 'Copied'); } catch (e) { window.prompt('Link of this fork', url); }
    setTimeout(() => { setLabel(copy, 'Copy Fork URL'); }, 1500);
  };
  const notes = el('div', 'forknote', 'In a fork state, the order of the entire deck is completely predetermined: Cards that were drawn in the actual game stay in the order they came, the order of the remaining unseen cards is randomized.');
  notes.append(document.createElement('br'), 'The same seed always gives the same deck order, whereas a new seed gives a new one.');      // (the last sentence on a line of its own, owner 2026-12-01)
  const out = el('div', 'forkexport');                                      // stop anywhere and keep the fork as a replay that can be shared: the answer (the replay's link) shows in a line below the Share buttons
  out.hidden = true;
  const exp = iconButton('exp', 'Export as replay', 'Export this fork (including all your moves) as a replay');
  exp.onclick = () => exportFork(exp, out);
  box.hidden = true;                                                        // (the fork's box lives in a pop-up now, opened by the Fork button of the control panel: the sidebar keeps its room for the boxes of both players)
  const sub = el('div', 'forksub');                                         // (the table and the seed in the title bar, under "Fork")
  const part = (label, ...value) => { const s = el('span', 'forkpart'); s.append(label + ' ', ...value); return s; };
  sub.append(part('Table', back), el('i', 'forkdot'), part('Seed', '#' + seedText(S.forkInfo.move, S.forkInfo.seed - 1)));
  forkDialog([forkGroup('Fork again', 'forkseg', use, shuffle), forkGroup('Share', 'forkminor', copy, exp), out], notes, sub);
  const fb = $('fork');
  if (fb) {
    fb.disabled = false; fb.removeAttribute('title'); fb.setAttribute('aria-label', 'Fork menu'); fb.onclick = openForkDialog;          // (no tooltip, owner rule)
    const ic = fb.querySelector('svg.forkicon');                            // the fork page: three dots, the menu of the fork (Fork again, Share), not the replay's fork sign (owner 2026-12-11, option C of the mock)
    if (ic) ic.innerHTML = '<g fill="currentColor"><circle cx="5" cy="12" r="2.1"/><circle cx="12" cy="12" r="2.1"/><circle cx="19" cy="12" r="2.1"/></g>';
  }
  try { history.replaceState(null, '', link(S.forkInfo.seed - 1) + location.hash); } catch (e) { /* the address stays as it is */ }          // (the short address with the seed: a reload of the page is the same fork, with its moves: forksave.js)
  document.body.classList.add('forkpage');
}

// The fork up to the step on show goes to the server, which plays its moves again with the engine and keeps them as a replay (the engine's format). The answer is the link.
async function exportFork(button, out) {
  const seen = new Set();                                                   // (a deal that is shown as several steps shares one move: it counts once)
  const upTo = S.replay.steps.slice(S.forkAt + 1, S.step + 1).filter((st) => st.action && !seen.has(st.action) && seen.add(st.action));          // (the fork's own moves: the history before its first step is the game itself)
  const say = (...nodes) => { out.replaceChildren(...nodes); out.hidden = !nodes.length; };
  if (!upTo.length) { say(el('span', 'forkerr', 'Make at least one move first.')); return; }
  button.disabled = true; setLabel(button, 'Exporting…'); say();
  try {
    const res = await fetch('/api/tables/' + encodeURIComponent(S.replay.table_id) + '/forks', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: await packed(JSON.stringify({ ...(S.forkSource || {}), start_state: S.replay.steps[S.forkAt].engine_state, actions: upTo.map((st) => st.action), origin: { step: S.forkInfo.step, seed: S.forkInfo.seed, label: S.forkInfo.label, parent_fork: S.forkInfo.parent_fork },
                                         players: S.replay.players.map((p) => ({ id: p.id, name: p.name, color: p.color })) })),
    });
    const body = await res.json().catch(() => ({}));
    if (res.status === 404 && body.status === 'coming_soon') throw new Error('Exporting a fork is not open on this site yet.');
    if (!res.ok) throw new Error(body.message || 'The fork could not be exported.');
    const link = location.origin + body.url;
    const a = el('a', '', link);
    a.href = body.url; a.target = '_blank'; a.rel = 'noopener';
    const copy = el('button', '', 'Copy link');
    copy.type = 'button';
    copy.onclick = async () => { try { await navigator.clipboard.writeText(link); copy.textContent = 'Copied'; } catch (e) { window.prompt('Link of this replay', link); } setTimeout(() => { copy.textContent = 'Copy link'; }, 1500); };
    button.disabled = false; setLabel(button, 'Export again');
    say(el('span', 'forkdone', 'Replay #' + body.id + ' of table #' + S.replay.table_id + ' (' + body.n_actions + ' moves): '), a, copy);
  } catch (err) {
    button.disabled = false; setLabel(button, 'Export as replay');
    say(el('span', 'forkerr', err.message));
  }
}

// The replay of an exported fork (observation-tower.html?table=<table>&fork=<number>): only the tab's title says it is a fork (the box that said where it began is gone, owner 2026-12-01)
export function initForkReplay() {
  const fr = S.replay.fork_replay;
  if (!fr) return;
  document.title = 'Fork #' + fr.id + ' of table #' + S.replay.table_id + ' - Park Nova';
}

// A building bonus that was just clicked (`S.autoPlace`, set by its button in action-bar.js): its placement starts as soon as the step with its `place_building` moves is shown,
// before anything of that step is drawn (main.js `renderBoards` calls this first), so the zoo map and the bar show the free building's view in the very first frame (owner
// 2026-12-09: the general prompt "may place a building", the project chip and "Skip: Build" flashed before it). The piece: the one of the bonus's type, or the only one offered.
export function startAutoPlace() {
  if (!S.autoPlace || S.placement || S.forkBusy) return;
  const cur = S.replay && S.replay.steps[S.step];
  const acts = ((cur && cur.actions) || []).filter((a) => a.kind === 'place_building' && !a.args.move);
  if (!acts.length) return;                                                       // (not the step of the bonus yet: the move is still on its way)
  const keys = (list) => [...new Map(list.map((a) => [a.args.type + (a.args.extra ? '*' : ''), a])).values()];
  const same = keys(acts.filter((a) => a.args.type === S.autoPlace)), all = keys(acts);
  const pick = same.length === 1 ? same[0] : all.length === 1 ? all[0] : null;
  S.autoPlace = false;
  if (pick) S.placement = { seat: pick.player, type: pick.args.type, extra: !!pick.args.extra, move: false, x: null, y: null, rot: 0, locked: true };
}
// The arrow of a trade button, "[5 money] -> [1 X token]" (owner 2026-12-11, was "Trade A for B"): a line with a solid head in the button's text colour, its middle on the
// middle of the icons and the same space on both sides (parkposter.css `.tradearrow`)
const TRADE_ARROW = '<svg viewBox="0 0 24 16" class="tradearrow" aria-hidden="true"><path d="M2 8h12" stroke="currentColor" stroke-width="3.6" stroke-linecap="round"/><path d="M12.5 1.8 22 8l-9.5 6.2z" fill="currentColor" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/></svg>';
function tradeArrow() { const t = document.createElement('template'); t.innerHTML = TRADE_ARROW; return t.content.firstChild; }
// the buildings that can be placed: a button per piece; once one is chosen the zoo map takes the clicks (see zooBoard)
const BUILD_ROW = ['size-1', 'size-2', 'size-3', 'size-4', 'size-5', 'kiosk', 'pavilion', 'small-aquarium', 'large-aquarium', 'petting-zoo', 'large-bird-aviary', 'reptile-house'];          // (the order of the Build buttons, owner 2026-12-11)
function renderPlacementControls(box, placeActs) {
  const wrap = el('div', 'placectl');
  const seat = placeActs[0].player;
  const pieces = [];
  for (const a of placeActs) {
    const key = a.args.type + (a.args.extra ? '*' : '') + (a.args.move ? '^' : '');
    let p = pieces.find((q) => q.key === key);
    if (!p) { p = { key, type: a.args.type, extra: !!a.args.extra, move: !!a.args.move }; pieces.push(p); }
  }
  const reefBuild = ((((S.replay.steps[S.step].options || {}).effects) || [])).some((e) => e.kind === 'build' && e.reef);          // (the building comes from a Reef Dweller effect)
  const coralIcon = () => { const i = el('img', 'icon'); i.src = iconUrl(ICON_IDS.reef); i.alt = 'Reef'; i.height = 26; return i; };
  const pieceName = (t) => (/^size-\d+$/.test(t) ? t + ' enclosure' : t.replace(/-/g, ' '));          // ("size-2 enclosure", "kiosk", "petting zoo")
  const prompt = ((S.replay.steps[S.step].options || {}).prompt);
  const rowMode = !pieces.some((p) => p.move) && (prompt === 'build_place' || pieces.length > 1);
  if (!rowMode && !S.placement && pieces.length === 1) {                                      // a single piece (a sponsor's building: Expert Americas' kiosk...): its own button, no menu
    const p = pieces[0];
    const name = pieceName(p.type);
    const spBuild = !reefBuild && !p.move ? (((S.replay.steps[S.step].options || {}).effects) || []).find((e) => e.kind === 'build' && e.type === p.type && /^S\d{3}$/.test(String(e.source || ''))) : null;          // (a sponsor's building: its name on a grey button, like the other triggers; owner 2026-12-10)
    const b = el('button', 'forkmove placeone' + (spBuild ? ' abtn incbtn' : ''));
    b.type = 'button'; b.disabled = S.forkBusy;
    b.style.setProperty('--pc', seatColor(seat));
    const sp = spriteOf({ type: p.type });
    if (sp) { const img = el('img'); img.src = encUrl(sp); img.alt = ''; const k = Math.min(0.12, 28 / sp.size[1]); img.style.width = (sp.size[0] * k) + 'px'; img.style.height = (sp.size[1] * k) + 'px'; b.append(img); }
    if (reefBuild && ICON_IDS.reef) b.append(coralIcon(), el('b', '', ':'));
    if (spBuild) b.append(el('b', '', cardName(spBuild.source)));
    else b.append(el('span', '', (p.move ? 'Reposition the ' : 'Place ' + (/^[aeiou]/.test(name) ? 'an ' : 'a ')) + name + (p.extra ? ' (additional)' : '') + (p.move ? ' (crane)' : '')));
    b.onclick = () => {
      S.placement = { seat, type: p.type, extra: p.extra, move: p.move, x: null, y: null, rot: 0 };
      render();
    };
    wrap.append(b);
  } else if (rowMode) {
    // the Build action (and any choice of several pieces): one blue button per piece that can be built, in a fixed order;
    // a chosen piece adds Cancel (drops the piece; the ✓ on the map places it) (owner 2026-12-11, no prompt text: the bar has no room for it)
    const row = el('div', 'buildrow');
    if (reefBuild && ICON_IDS.reef) row.append(coralIcon(), el('b', '', ':'));
    const bd = ((S.replay.steps[S.step].options || {}).build) || {};
    const slots = BUILD_ROW.flatMap((t) => [{ t, extra: false }, { t, extra: true }]);          // (Pavilion / Kiosk Build: its additional pavilion / kiosk is a button of its own, right after the normal one, with the card's variant badge, BGA)
    for (const p of pieces) if (!slots.some((q) => q.t === p.type && q.extra === p.extra)) slots.push({ t: p.type, extra: p.extra });          // (a piece outside the usual set: at the end)
    for (const { t, extra } of slots) {
      const p = pieces.find((q) => q.type === t && q.extra === extra);
      if (!p) continue;                                                             // (a piece that cannot be built is not shown, owner 2026-12-11)
      const b = el('button', 'forkmove buildpc' + (/aquarium/.test(t) ? ' aqua' : '') + (extra ? ' bonuspc' : '') + (S.placement && S.placement.type === t && !!S.placement.extra === extra ? ' sel' : ''));
      b.type = 'button'; b.disabled = S.forkBusy;
      b.setAttribute('aria-label', (extra ? 'additional ' : '') + pieceName(t));
      const sp = spriteOf({ type: t });
      if (sp) { const img = el('img'); img.src = encUrl(sp); img.alt = ''; b.append(img); }
      if (extra) { const v = el('img', 'variant'); v.src = '/action_icons/build_' + bd.variant + '_' + (bd.level === 2 ? 2 : 1) + '.webp'; v.alt = ''; b.append(v); }
      b.onclick = () => { S.placement = { seat, type: p.type, extra: p.extra, move: false, x: null, y: null, rot: 0 }; render(); };
      row.append(b);
    }
    if (S.placement) {                                                              // (no Confirm here: the ✓ on the zoo map places the building, owner 2026-12-11)
      const cancel = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      cancel.type = 'button'; cancel.disabled = S.forkBusy;
      cancel.onclick = () => { S.placement = null; render(); };
      row.append(cancel);
    }
    wrap.append(row);
  }                                                                                 // (a single piece being placed: nothing in the bar, the ✓ on the map places it)
  box.append(wrap);
}

// the warning before a move that spends a notepad token (owner 2026-12-08): the token is used up by itself, so the player may not want it. Same frame as `warnIrreversible`;
// the title is "Spend [token picture] on <name>?" on one line, the box is 520 px and wider for a longer title (title + 24 px padding on each side + the 5 px frame, the padding is never reduced);
// `maxGrow` (Ignore 3: 1.3 = up to 30% wider) and `fallback`: when it is still too long the name becomes the fallback word ("this animal"); without them the box just grows
function confirmTokenSpend({ token, alt, name, text, fallback = null, maxGrow = 0 }) {
  return new Promise((resolve) => {
    const back = el('div', 'modalback irrback ' + (PLAY ? 'irr-live' : SANDBOX ? 'irr-sandbox' : 'irr-fork'));
    const box = el('div', 'modalbox');
    box.setAttribute('role', 'alertdialog');
    const done = (v) => { back.remove(); document.removeEventListener('keydown', onKey); resolve(v); };
    const onKey = (e) => { if (e.key === 'Escape') done(false); };
    const cancel = el('button', 'irrbtn no', 'Cancel'), go = el('button', 'irrbtn go', 'Spend');
    cancel.type = go.type = 'button';
    cancel.onclick = () => done(false);
    go.onclick = () => done(true);
    const row = el('div', 'modalrow');
    row.append(go, cancel);
    const body = el('div', 'irrbody');
    body.append(el('p', '', text), row);
    const head = el('div', 'irrhead');
    const title = (nm) => {
      head.textContent = '';
      const tok = el('img', 'irrtoken');
      tok.src = '/icons_256/' + token; tok.alt = alt;
      const line = el('span', 'irrtitle'); line.append('Spend ', tok, ` on ${nm}?`);
      head.append(line);
      return line;
    };
    box.append(head, body);
    back.append(box);
    back.addEventListener('click', (e) => { if (e.target === back) done(false); });
    document.addEventListener('keydown', onKey);
    document.body.append(back);
    const need = (line) => line.getBoundingClientRect().width + 48 + 10;          // (what the box needs: the title, 24 px padding on both sides, the frame)
    let line = title(name);
    const fit = () => {
      let w = need(line);
      if (fallback && w > 520 * maxGrow) { line = title(fallback); w = need(line); }
      box.style.width = Math.min(Math.max(520, Math.ceil(w)), window.innerWidth * 0.94) + 'px';
    };
    const tok = line.querySelector('img');
    if (tok.complete) fit(); else tok.addEventListener('load', fit, { once: true });
    go.focus();
  });
}
// an animal that spends the Ignore 3 token: "Spend [token] on <animal>?" (long names: up to 30% wider, then "this animal")
export function confirmIgnoreToken(info) {
  const n = info.ignored;
  return confirmTokenSpend({ token: 'tile-bonus-ignore-conditions.webp', alt: 'Ignore 3', name: cardName(info.card), text: `It ignores ${n} unmet condition${n === 1 ? '' : 's'}.`, fallback: 'this animal', maxGrow: 1.3 });
}
// a project supported with the bonus icon token: "Spend [token] on Birds 4?" (the level it is supported at; the box just grows)
export function confirmIconToken(info) {
  return confirmTokenSpend({ token: 'tile-bonus-icon.webp', alt: 'Bonus icon', name: info.name, text: `It counts as 1 ${info.icon ? info.icon + ' ' : ''}icon.` });
}
// both warnings in one: the page's moves ask here before the irreversible warning
export async function confirmTokens(res) {
  if (res.ignore_token && !(await confirmIgnoreToken(res.ignore_token))) return false;
  if (res.icon_token && !(await confirmIconToken(res.icon_token))) return false;
  return true;
}

// the warning before a move that cannot be taken back: Undo and Restart stop at it
export function warnIrreversible() {
  return new Promise((resolve) => {
    const back = el('div', 'modalback irrback ' + (PLAY ? 'irr-live' : SANDBOX ? 'irr-sandbox' : 'irr-fork'));          // (the header takes the colour of the mode: fork indigo, live play orange, sandbox yellow, as on the start page)
    const box = el('div', 'modalbox');
    box.setAttribute('role', 'alertdialog');
    const done = (v) => { back.remove(); document.removeEventListener('keydown', onKey); resolve(v); };
    const onKey = (e) => { if (e.key === 'Escape') done(false); };
    const cancel = el('button', 'irrbtn no', 'Cancel'), go = el('button', 'irrbtn go', 'Confirm');
    cancel.type = go.type = 'button';
    cancel.onclick = () => done(false);
    go.onclick = () => done(true);
    const row = el('div', 'modalrow');
    row.append(go, cancel);
    const body = el('div', 'irrbody');
    body.append(el('p', '', "This move can't be taken back. Are you sure?"), row);
    box.append(el('div', 'irrhead', 'Impossible to undo'), body);
    back.append(box);
    back.addEventListener('click', (e) => { if (e.target === back) done(false); });
    document.addEventListener('keydown', onKey);
    document.body.append(back);
    go.focus();
  });
}

// the steps a move made after going back replaces the old future with
// Undo / Restart of the fork: the steps after `target` are dropped (they were the open turn: nothing can step into them again, owner 2026-12-02), the page shows `target`
export function takeBack(target, undo = false) {                          // (`undo`: the Undo button, which reopens a Commercial Harbor sale it takes back; Restart never does)
  if (target === null || target < S.forkAt) return;
  if (undo) { const u = undoTarget(S.step); if (u !== null && u >= S.forkAt && u < target) target = u; }          // (back to the player's own decision past a run of automatic moves, never past a move that cannot be taken back, action-bar.js `undoTarget`)          // (the end of a run of the break's "All" money income: Undo takes the whole run back, action-bar.js `allRunStart`)
  const next = S.replay.steps.slice(target + 1).find((x) => !x.sub), sold = undo && next && next.action && next.action.kind === 'harbor_sell' ? next.action : null;          // (the move taken back first, if it was a Commercial Harbor sale)
  S.replay.steps.length = target + 1;
  S.autoOpened = null;                                                     // (no view the page opened is open on the step taken back to, action-bar.js `tickSole`)
  S.autoHold = target;                                                     // (taken back: placement bonuses that resolve by themselves wait, their buttons are shown, action-bar.js `isAutoBonus`)
  stageBreaks(S.replay);
  buildMoveList();
  saveFork(); if (SANDBOX) sbSave();
  go(target);
  if (sold) {                                                              // Undo of a Commercial Harbor sale: back in the sale with the sold card selected (not before the sale)
    const seat = sold.player, i = orderedKeys(seat + ':hand', curState().players[seat].hand).indexOf(sold.args.card);
    S.harborMode = seat; cardMarks.clear();
    if (i >= 0) cardMarks.add(seat + ':hand#' + i);
    S.forkDockStep = -1; refreshBar(); renderDock(curState());
  }
}
// A move with several log lines comes with a board per line (server: replay/fork.py `add_sub_steps`): each line becomes a step of its own, like the replay's steps
// (owner, 2026-12-02). The lines before the last are `sub` steps (no moves, no engine state: looked at only); every step of the move after its first has `subNext`,
// so they share its number (playback.js `computeMoveNumbers`: 140, 140.1, 140.2). The move's own step comes last with the last line as its text.
export function expandSubSteps(steps) {
  const out = [];
  for (const st of steps) {
    const subs = Array.isArray(st.sub_steps) ? st.sub_steps : [];
    if (!subs.length) { out.push(st); continue; }
    subs.forEach((x, k) => out.push({ move_id: null, label: x.label, state: x.state, engine: st.engine, options: null, actor: null, label_pov: null, fork: false, actions: [], sub: true, subNext: k > 0 }));
    const { sub_steps, sub_label, ...main } = st;
    out.push({ ...main, label: sub_label || st.label, subNext: true });
  }
  return out;
}
export function commitSteps(steps) {
  if (S.step < S.forkAt) { S.forkBusy = false; S.assocPending = null; return; }                     // (a step of the history is never played on: the fork starts at S.forkAt)
  S.placement = null;
  const subbed = expandSubSteps(steps);                                    // (a board per log line)
  const all = subbed.some((x) => x.sub) ? lagoonDealBoards(S.replay.steps[S.step].state, subbed) : expandLagoonDeal(S.replay.steps[S.step].state, subbed);          // (Map 14: the person sponsors are lines of the move's own, each with its board; a move without lines is split into steps as in the replay)
  S.replay.steps.length = S.step + 1;
  const first = S.replay.steps.length;
  for (const st of all) { st.index = S.replay.steps.length; S.replay.steps.push(st); }
  S.assocLast = S.assocPending ? { ...S.assocPending, at: S.replay.steps.length - 1 } : null; S.assocPending = null;          // (a university: the choice it was taken from, action-bar.js `assocBack`)
  markAutoRun(first);                                                      // (a choice in a view a placement bonus opened: one Undo with the click, action-bar.js)
  stageBreaks(S.replay);
  buildMoveList();
  saveFork(); if (SANDBOX) sbSave();                                                               // (a fork: its steps in the tab's storage, so F5 keeps them; forksave.js)
  S.forkBusy = false;
  if (all.length === subbed.length && showEngineEnd(S.replay.steps.length - 1, (i) => go(i, 99))) return;          // (a move that ends the game: the final scoring show, endshow.js; the sandbox too since 2026-11-25, owner: a game against the bot ends with it)
  const split = all.length > subbed.length, last = S.replay.steps.length - 1;
  if (S.sbQuiet) { goFree(last); return; }          // (an edit of the sandbox: nothing to walk through)
  if (!split && all[0] && all[0].sub && S.animations !== 'none') { goFree(first, 0, true); passSteps(first, last); return; }          // (the board walks through the move's lines with the bar: bar-pass.js)
  (split ? goFree : go)(split ? first : last, 0, true);          // (a split deal is entered at its first step: playback.js `personChain` plays the sponsors on)
  if (!split) passSteps(first, last);          // (the bar shows what the move did, line by line, before the next prompt: bar-pass.js)
}

// "Action stopped" (owner 2026-12-10, BGA's rule): before the first animal of an Animals action that cannot play one, a move that cannot be taken back is refused by the engine
// (`blocked` in the step's actions, replay/fork.py `encode_actions`); its button stays and shows this pop-up instead: the frame of the "Impossible to undo" warning, one Confirm.
// The same for Venom (`blocked: 'venom'`, engine/venom.py `stopped`): the 2 money could not be paid after the move (owner 2026-12-22).
function actionStopped(why) {
  return new Promise((resolve) => {
    const back = el('div', 'modalback irrback ' + (PLAY ? 'irr-live' : SANDBOX ? 'irr-sandbox' : 'irr-fork'));
    const box = el('div', 'modalbox');
    box.setAttribute('role', 'alertdialog');
    const done = () => { back.remove(); document.removeEventListener('keydown', onKey); resolve(); };
    const onKey = (e) => { if (e.key === 'Escape' || e.key === 'Enter') done(); };
    const go = el('button', 'irrbtn go', 'Confirm');
    go.type = 'button';
    go.onclick = done;
    const row = el('div', 'modalrow');
    row.append(go);
    const body = el('div', 'irrbody');
    body.append(el('p', '', why === 'venom' ? 'You cannot take this irreversible action because you could not pay 2 money for Venom after it.' : 'You cannot take this irreversible action because you cannot play any animal.'), row);
    box.append(el('div', 'irrhead', 'Action stopped'), body);
    back.append(box);
    back.addEventListener('click', (e) => { if (e.target === back) done(); });
    document.addEventListener('keydown', onKey);
    document.body.append(back);
    go.focus();
  });
}
export async function playFork(action) {
  S.notPlayed = false;
  if (action && action.blocked) { S.notPlayed = true; await actionStopped(action.blocked); return; }
  if (PLAY) { const r = await playLive(action); S.sponsorPick = null; S.snapPick = null; return r; }          // (the Sponsors pick stays open while the move is made, and closes once it is: Undo back to the step shows the choice again, and the choice does not flash in between; owner 2026-12-11)
  if (S.forkBusy || S.step < S.forkAt) return;
  let draw = SANDBOX && S.drawPlan && S.drawPlan.length && action.kind === 'take_cards' && action.args.mode === 'deck' ? [S.drawPlan.shift()] : null;          // (the sandbox: the cards a move draws, chosen by the player, sandbox-pick.js `pickDraw`; `S.drawPlan`: chosen for several takes at once)
  parkChoice(action);                                                       // (a free action: the open decision comes back after it, park.js)
  const assocView = assocViewOf(action);                                    // (a university: its Cancel / Undo reopen the choice it came from)
  S.forkBusy = true;
  renderForkMoves();
  try {
    const move = { player: action.player, kind: action.kind, args: action.args };
    const board = S.replay.steps[S.step].engine_state;
    const sand = (extra) => fetch('/api/sandbox/apply', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ state: board, meta: sbMeta(), action: { ...move, ...extra } }) });
    let res = SANDBOX
      ? await sand(!draw ? { ask: true } : draw.some(Boolean) ? { draw } : {})
      : await fetch('/api/fork/apply', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ state: S.replay.steps[S.step].engine_state, action: move, names: S.replay.players.map((p) => p.name) }) });
    let body = await res.json().catch(() => ({}));
    if (SANDBOX && res.ok && body.draw) {                                   // (the move draws cards: a silhouette for each, then the move is played)
      draw = await (await import('./sandbox-pick.js')).pickDraw(body.draw, board);
      if (!draw) { S.forkBusy = false; S.soleRun = null; S.keepSpend = 0; S.notPlayed = true; refreshBar(); return; }          // (closed: nothing was played)
      res = await sand(draw.some(Boolean) ? { draw } : {});
      body = await res.json().catch(() => ({}));
    }
    if (!res.ok) throw new Error(body.message || 'the move could not be played');
    const steps = SANDBOX ? body.steps : [body];
    if (!SANDBOX) body.action = move;                                      // (the move that made the step: what an export plays again)
    const first = steps[0];
    if (!(await confirmTokens(first))) { S.forkBusy = false; S.soleRun = null; S.keepSpend = 0; S.notPlayed = true; refreshBar(); return; }          // (declined: nothing was played)
    if (first.irreversible && !draw && !S.irrRun && action.kind !== 'confirm_turn' && ['turn', 'final_turns'].includes(S.replay.steps[S.step].state.phase)) {          // (a fork changes nothing until the step is added: the move was only computed; the Confirm of a turn is the commitment itself, it warns nothing: live play too)
      S.forkBusy = false;
      const ok = await warnIrreversible(first.irreversible_reason);
      if (!ok) { S.soleRun = null; S.keepSpend = 0; S.notPlayed = true; refreshBar(); return; }          // (declined: nothing was played, so no run of a move played by itself (action-bar.js `tickSole`) and no X tokens to carry over (`t1Bar`))
      S.forkBusy = true;
    }
    S.assocPending = assocView;
    commitSteps(steps);
    S.sponsorPick = null; S.snapPick = null;
  } catch (err) {
    S.forkBusy = false; S.soleRun = null; S.keepSpend = 0; S.notPlayed = true;                 // (the move failed: see the declined warning above)
    renderForkMoves(err.message);
  }
}

// Every Cancel of the move bar after a card is selected only unselects the card(s): the choice it belongs to stays open (owner 2026-12-06); with nothing selected, Cancel does what it did
export const cardPicked = () => [...cardMarks].some((m) => /:hand#|^display#|:stored#/.test(m));
export const keepSel = new Map();                                              // seat -> the cards the viewer keeps at the initial discard: cleared at every step
// The fork is played from the bar at the top: the controls the bar already has (action cards, break, tasks, effects, deck) play their legal action, the pieces
// of a Build are placed with the controls that follow them, a card clicked in the hand / display shows the moves of that card (a confirm button when there is
// one), and the legal moves that no control stands for are listed at the end of the bar.
// The icons of a slot button of "Which slot of <project>?" (owner 2026-12-17): the conservation shield with its number, then what else the slot gives: reputation (a breeding program, a management plan: 1
// per 2 research icons, what the zoo has now), Hunter with its X, Posturing, Sunbathing, Digging, Clever, the Reef, a search of the plan's species. `g` = the server's `options.association.slots[slot]`.
const SLOT_ABILITY_ICON = { hunter: 'r7c7', sunbathing: 'r7c12', digging: 'r4c2', clever: 'r6c6' };
const SLOT_SEARCH_ICON = { bird: 'r2c3', herbivore: 'r2c4', predator: 'r2c5', primate: 'r2c6', reptile: 'r2c7', seaanimal: 'r2c8', marine: 'r2c8' };
function slotGainNodes(g) {
  if (!g) return [];
  const out = [];
  const cons = amountIcon('conservation', g.cons);
  if (cons) out.push(cons);
  for (const x of g.also || []) {
    if (x.k === 'rep') { const r = amountIcon('reputation', x.n); if (r) out.push(r); continue; }
    const img = document.createElement('img');
    img.alt = '';
    img.decoding = 'sync';
    let num = null;
    if (SLOT_ABILITY_ICON[x.k]) { img.src = iconUrl(SLOT_ABILITY_ICON[x.k]); if (x.k !== 'clever') num = x.n; }
    else if (x.k === 'posturing') img.src = '/icons_256/kiosk-pavilion-pair.webp';          // (no number: the Posturing 1 of the plan is just "a kiosk or pavilion")
    else if (x.k === 'reef') img.src = '/icons/reef-square.webp';          // (the coral of the Reef Dweller icon, square: the sheet's own picture is a wide banner)
    else if (x.k === 'search') img.src = iconUrl(SLOT_SEARCH_ICON[String(x.tag).toLowerCase()] || 'r2c3');
    else continue;
    const box = el('span', 'slotabil');
    box.append(img);
    if (num !== null) box.append(el('b', '', String(num)));
    out.push(box);
  }
  return out;
}

export function forkBar() { forkBarDraw(); dropAutoCancel(); }
// A view the page opened by itself (the lone-button rule, `tickSole`, or a bonus the page clicked, `autoOpenBonus`) has no Cancel back to the effects: the button behind it was never
// shown (owner 2026-12-17, F4; as the Multiplier and the notepad token views). With a card or enclosure selected its Cancel only unselects. Cancels that go back to a real decision
// (`stepback`: the decision before, taken back like Undo) stay.
function dropAutoCancel() {
  const ao = S.autoOpened, pill = ($('actionbar') || {}).parentElement;
  if (!ao || ao.step !== S.step || !pill || cardPicked()) return;
  for (const c of pill.querySelectorAll('.skipcancel:not(.stepback)')) {
    if (S.bpick && (S.bpick.sel || []).length) { c.onclick = () => { S.bpick.sel = []; render(); }; continue; }          // (an enclosure is selected: Cancel takes the selection back)
    c.remove();
  }
}
function forkBarDraw() {
  if (pastStep()) return;
  startAutoPlace();                                                          // (a bar redrawn without the boards: the bonus's placement starts here too)                                                  // (a finished step: action-bar.js `doneBar` has drawn its text)
  const bar = $('actionbar'), cur = S.replay.steps[S.step], acts = cur.actions || [];
  if (!(SANDBOX && (S.replay.setup || sbChanging())) && !(PLAY && acts.some((a) => a.kind === 'choose_map'))) closeMapLightbox();          // (the maps are chosen)
  const DISCARDING = new Set(['endgame_discard', 'adapt', 'break_discard']);          // effects that send the selected cards away: the selection is drawn as a trash mask, not as a check mark
  const effKinds = new Map((((cur.options && cur.options.effects) || [])).map((e) => [e.index, e.kind]));
  for (const a of acts) if (a.kind === 'choose_effect' && typeof a.args.card === 'string' && /^F\d{3}/.test(a.args.card) && !effKinds.has(a.args.index)) effKinds.set(a.args.index, 'endgame_discard');          // (the other seat's endgame discard beside this seat's take: only its moves say what it is)
  for (const a of acts) if (a.kind === 'choose_effect' && !effKinds.has(a.args.index)) {          // (an effect of the other seat, e.g. the hand limit at a break: not among the options of the seat the step is shown for, its kind is in the engine's pending list; the selection is a trash mask, not a check mark; owner 2026-12-11)
    const pe = (((((cur.engine_state || {}).prompt || {}).args || {}).pending) || [])[a.args.index];
    if (pe && pe.kind) effKinds.set(a.args.index, pe.kind);
  }
  const sunpick = S.snapMode === 'sun_money' || S.snapMode === 'sun_strength' || acts.some((a) => a.kind === 'choose_effect' && effKinds.get(a.args.index) === 'sell');          // Sunbathing (animal, sponsor, project ability: the effect `sell`; the Sponsors action card variant 3): the sun seal (parkposter.css), like Commercial Harbor
  document.body.classList.toggle('sunpick', sunpick);
  document.body.classList.toggle('storepick', S.pickOpen !== null && S.pickOpen !== undefined && effKinds.get(S.pickOpen) === 'store');          // Store (map 11): the card picked to be stored gets Sunbathing's seal with the store icon
  const dispSel = [...cardMarks].map((m) => /^display#(\d+)$/.exec(m)).filter(Boolean).map((x) => (curState().display || [])[+x[1]]);
  document.body.classList.toggle('takepick', dispSel.some((k) => k && acts.some((a) => a.kind === 'take_cards' && a.args.card === k)));
  document.body.classList.toggle('snappick', dispSel.some((k) => k && acts.some((a) => a.kind === 'take_cards' && a.args.card === k) && (!acts.some((a) => a.kind === 'take_cards' && a.args.card === k && a.args.mode !== 'snap') || (snapPickOpen() && cur.options && cur.options.take && cur.options.take.remaining !== undefined))));          // (the card is only snappable: the seal shows Snapping's icon, not the draw icon; owner 2026-12-09)          // a display card selected to be taken (Cards action, placement / reputation bonus, the break's takes): the orange seal with the draw icon (parkposter.css), not the green check
  const playing = acts.some((a) => (a.kind === 'play_animal' && !closedAnimal(a)) || a.kind === 'play_sponsor' || (a.kind === 'association_task' && a.args.task === 'conservation' && a.args.project));
  document.body.classList.toggle('playpick', playing && !sunpick && !document.body.classList.contains('takepick'));          // a card picked to be played (an animal, a sponsor, a conservation project; hand or display): the draft's orange frame and star seal, not the green check (owner 2026-12-10)
  const effPick = (kind) => acts.some((a) => a.kind === 'choose_effect' && (typeof a.args.card === 'string' || typeof a.args.hand === 'string' || typeof a.args.display === 'string') && effKinds.get(a.args.index) === kind);
  document.body.classList.toggle('pouchpick', effPick('pouch'));          // (Pouch and Digging: the cards go away, but like Sunbathing they get the orange seal with the ability's icon, not the trash mask; owner 2026-12-12)
  document.body.classList.toggle('diggingpick', effPick('digging'));
  document.body.classList.toggle('glidepick', acts.some((a) => a.kind === 'choose_effect' && Array.isArray(a.args.cards) && effKinds.get(a.args.index) === 'glide'));          // (Glide: the cards picked get the seal with the Glide icon, parkposter.css; owner 2026-12-12)
  document.body.classList.toggle('markpick', acts.some((a) => a.kind === 'choose_effect' && typeof a.args.card === 'string' && effKinds.get(a.args.index) === 'mark'));          // (Mark: the animal of the display picked to get the mark: the seal with the Mark icon, parkposter.css; owner 2026-12-12)
  document.body.classList.toggle('sharkpick', sharkActs().length > 0);          // (Shark Attack: the animal picked to be eaten gets the seal with the Shark Attack icon, parkposter.css; owner 2026-12-12)
  document.body.classList.toggle('marketpick', S.marketMode !== null && acts.some((a) => a.kind === 'choose_effect' && a.args.index === S.marketMode && typeof a.args.card === 'string'));          // (a sponsor of the hand picked for Marketing: the orange seal with the Marketing icon, parkposter.css; owner 2026-12-12)
  document.body.classList.toggle('discarding', !sunpick && acts.some((a) => a.kind === 'discard_cards' || (a.kind === 'choose_effect' && DISCARDING.has(effKinds.get(a.args.index)))));
  if (SANDBOX && S.replay.setup) { if (bar) sbSetupBar(bar); return; }          // the map first
  if (SANDBOX && S.placement && S.placement.sb) { if (bar) sbPlaceBar(bar); return; }          // a building of the "+" is being placed
  if (SANDBOX && cur.replenish) { if (bar) sbReplenishBar(bar); return; }          // the display first
  if (FORK && bar) for (const a of acts) if (['confirm_turn', 'undo_last', 'restart_turn'].includes(a.kind)) S.forkClaimed.add(a);          // (a fork and the sandbox play turns like a live game: the engine waits at `confirm_turn`; the fork's Undo / Restart step back in the page, `turnButtons`, so the engine's own are never listed)
  if (PLAY && bar) {                                                       // a live game: the confirm / undo / restart are legal actions of their own
    for (const a of acts) if (['confirm_turn', 'undo_last', 'restart_turn'].includes(a.kind)) S.forkClaimed.add(a);
    if (acts.length && acts.every((a) => a.kind === 'undo_initial')) { for (const a of acts) S.forkClaimed.add(a); playWaitingBar(bar); return; }          // (the starting hand is chosen: Undo beside "waiting for ...")
    if (!acts.length || S.play.status === 'waiting') { playWaitingBar(bar); return; }                 // (nothing is offered until both players have joined)
    const study = acts.find((a) => a.kind === 'study_ready' || a.kind === 'study_unready');
    if (study) { S.forkClaimed.add(study); studyBar(bar, study); return; }                  // (Ark960: the viewer studies the map before the draft)
    const picks = acts.filter((a) => a.kind === 'choose_map');
    if (picks.length) {                                                    // the maps are chosen in a lightbox (maplightbox.js); the bar only says who must choose
      for (const a of picks) S.forkClaimed.add(a);
      bar.hidden = false;
      if (!picks.some((a) => a.args.map === S.play.mapPick)) S.play.mapPick = picks.length === 1 ? picks[0].args.map : null;
      bar.replaceChildren(...mapMust(S.play.seat));
      const names = S.replay.map_names || {}, images = S.replay.map_images || {};
      mapLightbox({
        seat: S.play.seat, chosen: S.play.mapPick, busy: S.forkBusy, error: S.forkError,
        maps: picks.map((a) => ({ id: a.args.map, name: names[a.args.map] || '', image: images[a.args.map] })),
        view: (id) => (S.replay.map_views || {})[id],
        onPick: (id) => { S.play.mapPick = id; render(); },                 // (the board below shows the map too)
        onConfirm: () => { const a = picks.find((x) => x.args.map === S.play.mapPick); if (a && !S.forkBusy) playFork(a); },
      });
      return;
    }
  }
  if (!bar) return;
  if (SANDBOX && !acts.length && !S.forkError && cur.state && cur.state.phase === 'over') { bar.hidden = false; bar.replaceChildren(el('b', '', 'Game over · ' + (cur.state.result && cur.state.result.scores ? cur.state.result.scores[S.pov] : cur.state.players[S.pov].score) + ' points')); return; }          // (the sandbox has no results page: the points stand in the bar)
  if (!acts.length && !S.forkError) {                                              // (the engine offers nothing: a fork still steps back in the page, so its Undo / Restart are drawn and the game cannot get stuck; 963140897 #402.2, owner 2026-12-15)
    if (FORK && !(PLAY || SANDBOX) && cur.state && !bar.querySelector('.turnbtn')) forkTurnButtons(bar, cur.state, acts);
    return;
  }
  if (acts.some((a) => a.kind === 'draft_pick' || a.kind === 'draft_keep')) return;      // (the draft is played in the bar itself)
  for (const a of acts) {                                                          // the action cards of the bar
    if (a.kind === 'choose_action_card' || a.kind === 't1_discard') S.forkClaimed.add(a);                   // (Hypnosis too: the other player's cards are the same row of buttons, with its X token controls)
    if (a.kind === 'skip_action') S.forkClaimed.add(a);
    if (a.kind === 'unstore') S.forkClaimed.add(a);          // (map 11: one icon button opens the unstore view, `unstoreButton` / `unstoreBar`)
    if (a.kind === 'use_token') S.forkClaimed.add(a);          // (a notepad token: its own button for the player whose decision it is, `tokenButtons`; never the other player's, see there)
    if (a.kind === 'harbor_sell') S.forkClaimed.add(a);          // (the Commercial Harbor: one "Sell 1 card for 3" button, then a card of the hand and Confirm Sell, `sellButton` / `harborBar`; the player whose turn just ended sells only in the Confirm gate, action-bar.js)
  }
  for (const a of acts) {                                                          // the tiles of the association board that are clicked there
    if (a.kind === 'association_task' && ((a.args.task === 'partner' && a.args.continent) || (a.args.task === 'university' && a.args.kind))) S.forkClaimed.add(a);
  }
  if (S.assocMode) for (const a of acts) if (['association_task', 'self_clever', 'take_instead'].includes(a.kind)) S.forkClaimed.add(a);      // (while a partner zoo / university is chosen, the other tasks are not offered, nor "Take Another Action" / the card instead of a donation)
  bar.querySelectorAll('.abtn.gen:not(.off)').forEach((n) => n.remove());          // (the greyed "No playable animal" / "Nothing to Choose" stays: Animals at strength 5 with no animal to play, only Undo / Restart left; owner 2026-12-15)                    // (the kinds of action are listed as buttons of their own below)
  bar.hidden = false;
  const st = cur.state, seat = cur.options ? cur.options.seat : acts.length ? acts[0].player : 0;
  const releaseActs = acts.filter((a) => a.kind === 'choose_release');
  if (releaseActs.length) {                                                          // a Release project: the animal to release, then the enclosure that is emptied when there are several
    for (const a of releaseActs) S.forkClaimed.add(a);
    bar.replaceChildren();
    const whoR = el('span', 'who', seatName(releaseActs[0].player));
    whoR.style.color = seatText(releaseActs[0].player);
    bar.append(whoR, el('b', '', ' must choose an animal to release'));
    const byAnimal = new Map();
    for (const a of releaseActs) { if (!byAnimal.has(a.args.release)) byAnimal.set(a.args.release, []); byAnimal.get(a.args.release).push(a); }
    const rp = S.releasePick && S.releasePick.step === S.step && byAnimal.has(S.releasePick.key) ? S.releasePick : null;
    if (!rp) S.releasePick = null;
    if (rp) {                                                                        // the animal leaves one of several enclosures: chosen on the map like an animal's enclosure (black border, the clicked one blue, board.js), then Confirm (owner 2026-12-17; were "Release X (Empty the Enclosure at x, y)" buttons)
      const list = byAnimal.get(rp.key);
      bar.replaceChildren(whoR, el('b', '', ' must choose the enclosure to empty for ' + cardName(rp.key)));
      const hit = rp.enc ? list.find((a) => Array.isArray(a.args.building) && a.args.building.join(',') === rp.enc) : null;
      const ok = el('button', 'forkmove forkconfirm', 'Confirm');
      ok.type = 'button'; ok.disabled = S.forkBusy || !hit;
      ok.onclick = () => { if (hit && !S.forkBusy) playFork(hit); };          // (the view stays while the move is sent: it belongs to this step, the next step drops it; clearing it here flashed the animal choice)
      const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      back.type = 'button'; back.disabled = S.forkBusy;
      back.onclick = () => { S.releasePick = null; render(); };
      bar.append(ok, back);
      S.forkSolo = true;
      if (PLAY || SANDBOX) playTurnButtons(bar, acts);
      else forkTurnButtons(bar, st, acts);
      return;
    }
    for (const [key, list] of byAnimal) {
      const b = el('button', 'forkmove', cardName(key));
      b.type = 'button'; b.disabled = S.forkBusy;
      b.onclick = () => { if (S.forkBusy) return; if (list.length === 1) playFork(list[0]); else { S.releasePick = { step: S.step, key, enc: null }; render(); } };
      bar.append(b);
    }
  }
  const bonusActs = acts.filter((a) => a.kind === 'choose_bonus');
  if (bonusActs.length) {                                                          // the bonus of a supported project (BGA's words): "Which token do you want to free from your board?", a white button with the picture of each bonus space
    for (const a of bonusActs) S.forkClaimed.add(a);                                // that can be freed (in the order of the board), or a click on the space in the bonus panel / the drawer's bar (no mark there); a click frees it
    bar.replaceChildren();                                                          // at once, no Confirm (its effects follow); Cancel goes back to the slot (owner 2026-12-09)
    const seatB = bonusActs[0].player, slots = (S.replay.maps[seatB] || {}).bonus_slots || [];
    bar.append(el('b', '', 'Which token do you want to free from your board?'));
    for (const a of [...bonusActs].sort((x, y) => x.args.bonus - y.args.bonus)) {
      const sl = slots.find((x) => x.index === a.args.bonus);
      const b = el('span', 'abtn deckbtn choosable incbtn bonusbtn');
      if (sl) { const g = svg('svg', { viewBox: '72 62 76 76', width: 34, height: 34 }); slotGlyph(g, sl, 100); b.append(g); }          // (the pentagon / purple square without the margin of the panel's row)
      else b.append(el('b', '', String(a.args.bonus + 1)));
      b.onclick = () => { if (!S.forkBusy) playFork(a); };
      bar.append(b);
    }
    const cancel = el('button', 'forkmove passbtn skipcancel stepback', 'Cancel');
    cancel.type = 'button'; cancel.disabled = S.forkBusy;
    cancel.onclick = () => stepCancel();
    bar.append(cancel);
  }
  if (!bar.children.length && !acts.some((x) => x.kind === 'initial_discard')) {
    const who = el('span', 'who', seatName(seat));
    who.style.color = seatText(seat);
    bar.append(who, el('b', '', ' ' + (cur.options ? promptSentence(cur.options) : 'must decide')));
  }
  const marked = (zone, keys) => orderedKeys(zone, keys).filter((k, i) => cardMarks.has(zone + '#' + i));        // (the marks count in the order shown, which the viewer may have changed)
  const btn = (a, text, confirm) => {
    const b = el('button', 'forkmove' + (confirm ? ' forkconfirm' : ''));
    b.type = 'button'; b.disabled = S.forkBusy;
    b.style.setProperty('--pc', seatColor(a.player));
    b.textContent = text;
    if (/(^|: )Pass\b/.test(text)) b.classList.add('passbtn');                              // (every Pass of the bar is drawn like BGA's: light grey, blue text)
    b.onclick = () => playFork(a);
    return b;
  };
  const TRADES = [['trade_money', ['xtoken', 1], ['money', 5]], ['trade_x', ['money', 5], ['xtoken', 1]], ['rep_x', ['xtoken', 1], ['reputation', 1]], ['rep_money', ['money', 5], ['reputation', 1]]];       // (Sponsors variant 1: what is paid, what is gained)
  const tradeActs = acts.filter((a) => a.kind === 'sponsor_side' && TRADES.some((t) => t[0] === a.args.op));
  const sideOpen = (cur.options && cur.options.sponsors) || {};
  if (sideOpen.variant === 1 && !sideOpen.side_used) {                                  // one button "Trade"; its click shows the trades, the ones the player cannot afford greyed out
    for (const a of tradeActs) S.forkClaimed.add(a);
    const icon = ([k, n]) => amountIcon(k, n) || document.createTextNode(n + ' ' + k);
    if (S.tradeMode) {
      bar.replaceChildren();
      const who4 = el('span', 'who', seatName(seat));
      who4.style.color = seatText(seat);
      bar.append(who4, el('b', '', ' must choose a trade'));
      for (const [op, give, get] of TRADES.slice(0, sideOpen.level >= 2 ? 4 : 2)) {
        const a = tradeActs.find((x) => x.args.op === op);
        const b = el('button', 'forkmove');
        b.type = 'button'; b.disabled = !a || S.forkBusy;
        b.style.setProperty('--pc', seatColor(seat));
        b.append(icon(give), tradeArrow(), icon(get));
        b.setAttribute('aria-label', 'Trade ' + give[1] + ' ' + give[0] + ' for ' + get[1] + ' ' + get[0]);
        if (a) b.onclick = () => playFork(a);
        bar.append(b);
      }
      const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      back.type = 'button';
      back.onclick = () => { S.tradeMode = false; refreshBar(); };
      bar.append(back);
    } else {
      const tb = el('button', 'forkmove', 'Trade');
      tb.type = 'button'; tb.disabled = !tradeActs.length || S.forkBusy;
      tb.style.setProperty('--pc', seatColor(seat));
      tb.onclick = () => { S.tradeMode = true; refreshBar(); };
      bar.append(tb);
    }
  }
  const snapActs = acts.filter((a) => a.kind === 'sponsor_side' && a.args.op === 'discard_snap');
  if (sideOpen.variant === 4 && sideOpen.level < 2 && !sideOpen.side_used) {              // Sponsors variant 4 (level I): discard a sponsor of the hand to snap one of the display; before or after the sponsors are played
    for (const a of snapActs) S.forkClaimed.add(a);
    const who5 = el('span', 'who', seatName(seat));
    who5.style.color = seatText(seat);
    const back = (label) => { const b = el('button', 'forkmove passbtn skipcancel', label); b.type = 'button'; b.onclick = () => { S.snapMode = null; S.snapCard = null; for (const m of [...cardMarks]) if (/:hand#|^display#/.test(m)) cardMarks.delete(m); render(); }; return b; };
    if (S.snapMode === 'discard') {
      bar.replaceChildren();
      const picked = marked(seat + ':hand', st.players[seat].hand).filter((k) => snapActs.some((a) => a.args.card === k));
      const ok = el('button', 'forkmove forkconfirm', 'Confirm');
      ok.type = 'button'; ok.disabled = !picked.length || S.forkBusy;
      ok.onclick = () => { S.snapCard = picked[0]; S.snapMode = 'snap'; for (const m of [...cardMarks]) if (/:hand#|^display#/.test(m)) cardMarks.delete(m); render(); };
      bar.append(who5, el('b', '', ' must choose a sponsor to discard' + (picked.length ? ': ' + cardName(picked[0]) : '')), ok, back('Cancel'));
    } else if (S.snapMode === 'snap') {
      bar.replaceChildren();
      const picked = marked('display', st.display).filter(Boolean).filter((k) => snapActs.some((a) => a.args.card === S.snapCard && a.args.take === k));
      const match = picked.length ? snapActs.find((a) => a.args.card === S.snapCard && a.args.take === picked[0]) : null;
      const ok = el('button', 'forkmove forkconfirm', 'Confirm');
      ok.type = 'button'; ok.disabled = !match || S.forkBusy;
      ok.onclick = () => { if (match) playFork(match); };
      bar.append(who5, el('b', '', ' must choose a sponsor to snap' + (picked.length ? ': ' + cardName(picked[0]) : '')), ok, back('Cancel'));
    } else {
      const sb = el('button', 'forkmove', 'Discard a sponsor to snap a sponsor');
      sb.type = 'button'; sb.disabled = !snapActs.length || S.forkBusy;
      sb.onclick = () => { S.snapMode = 'discard'; for (const m of [...cardMarks]) if (/:hand#|^display#/.test(m)) cardMarks.delete(m); render(); };
      bar.append(sb);
    }
  }
  const mkActs = acts.filter((a) => a.kind === 'sponsor_side' && a.args.op === 'discard_play');
  if (sideOpen.variant === 4 && sideOpen.level >= 2 && mkActs.length) {                  // Sponsors variant 4 (level II, Marketing Sponsors): after the break option, discard any card of the hand to play a sponsor of the hand for money equal to its level
    for (const a of mkActs) S.forkClaimed.add(a);
    const withPlay = mkActs.filter((a) => a.args.play);                                  // (the discard without a sponsor played is legal on BGA but pointless: no button)
    const who7 = el('span', 'who', seatName(seat));
    who7.style.color = seatText(seat);
    const clear = () => { for (const m of [...cardMarks]) if (/:hand#|^display#/.test(m)) cardMarks.delete(m); };
    const back = () => { const b = el('button', 'forkmove passbtn skipcancel', 'Cancel'); b.type = 'button'; b.onclick = () => { S.snapMode = null; S.snapCard = null; clear(); render(); }; return b; };
    if (S.snapMode === 'mk_discard') {
      bar.replaceChildren();
      const picked = marked(seat + ':hand', st.players[seat].hand).filter((k) => withPlay.some((a) => a.args.card === k));
      const ok = el('button', 'forkmove forkconfirm', 'Confirm');
      ok.type = 'button'; ok.disabled = !picked.length || S.forkBusy;
      ok.onclick = () => { S.snapCard = picked[0]; S.snapMode = 'mk_play'; clear(); render(); };
      bar.append(who7, el('b', '', ' must choose a card to discard' + (picked.length ? ': ' + cardName(picked[0]) : '')), ok, back());
    } else if (S.snapMode === 'mk_play') {
      bar.replaceChildren();
      const mine = withPlay.filter((a) => a.args.card === S.snapCard);
      const picked = marked(seat + ':hand', st.players[seat].hand).filter((k) => mine.some((a) => a.args.play === k));
      const match = picked.length ? mine.find((a) => a.args.play === picked[0]) : null;
      const ok = el('button', 'forkmove forkconfirm', 'Confirm');
      ok.type = 'button'; ok.disabled = !match || S.forkBusy;
      ok.onclick = () => { if (match) playFork(match); };
      bar.append(who7, el('b', '', ' must choose a sponsor to play (discarding ' + cardName(S.snapCard) + ')' + (picked.length ? ': ' + cardName(picked[0]) : '')), ok, back());
    } else {
      const mb = el('button', 'forkmove', 'Discard a card to play a sponsor');
      mb.type = 'button'; mb.disabled = !withPlay.length || S.forkBusy;
      mb.style.setProperty('--pc', seatColor(seat));
      mb.onclick = () => { S.snapMode = 'mk_discard'; S.snapCard = null; clear(); render(); };
      bar.append(mb);
    }
  }
  const sunActs = acts.filter((a) => a.kind === 'sponsor_side' && (a.args.op === 'discard_money' || a.args.op === 'discard_strength'));
  if (sideOpen.variant === 3 && !sideOpen.side_used) {                                    // Sponsors variant 3 (Sunbathing): discard a card of the hand for 4 money (level I: a sponsor) or, level II, for 2 action strength; before or after the sponsors are played
    for (const a of sunActs) S.forkClaimed.add(a);
    const who6 = el('span', 'who', seatName(seat));
    who6.style.color = seatText(seat);
    const op = S.snapMode === 'sun_strength' ? 'discard_strength' : 'discard_money';
    const mine = sunActs.filter((a) => a.args.op === op);
    const sunIcon = (kind) => { if (kind === 'strength') return amountIcon('strength', 2) || document.createTextNode('2 strength'); return amountIcon('money', 4) || document.createTextNode('4 money'); };
    const clear = () => { for (const m of [...cardMarks]) if (/:hand#|^display#/.test(m)) cardMarks.delete(m); };
    if (S.snapMode === 'sun_money' || S.snapMode === 'sun_strength') {
      bar.replaceChildren();
      const picked = marked(seat + ':hand', st.players[seat].hand).filter((k) => mine.some((a) => a.args.card === k));
      const match = picked.length ? mine.find((a) => a.args.card === picked[0]) : null;
      const ok = el('button', 'forkmove forkconfirm', 'Confirm');
      ok.type = 'button'; ok.disabled = !match || S.forkBusy;
      ok.onclick = () => { if (match) playFork(match); };
      const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      back.type = 'button'; back.onclick = () => { S.snapMode = null; clear(); render(); };
      bar.append(who6, el('b', '', ' must choose ' + (sideOpen.level >= 2 ? 'a card' : 'a sponsor') + ' to discard' + (picked.length ? ': ' + cardName(picked[0]) : '')), ok, back);
    } else {
      const open = (mode) => { S.snapMode = mode; clear(); render(); };
      const moneyActs = sunActs.filter((a) => a.args.op === 'discard_money'), strActs = sunActs.filter((a) => a.args.op === 'discard_strength');
      const mb = el('button', 'forkmove');
      mb.type = 'button'; mb.disabled = !moneyActs.length || S.forkBusy;
      mb.style.setProperty('--pc', seatColor(seat));
      if (sideOpen.level >= 2) mb.append('Discard: ', sunIcon('money')); else mb.append('Discard a sponsor to gain ', sunIcon('money'));
      mb.onclick = () => open('sun_money');
      bar.append(mb);
      if (sideOpen.level >= 2) {
        const sb2 = el('button', 'forkmove');
        sb2.type = 'button'; sb2.disabled = !strActs.length || S.forkBusy;
        sb2.style.setProperty('--pc', seatColor(seat));
        sb2.append('Discard: +', sunIcon('strength'));
        sb2.onclick = () => open('sun_strength');
        bar.append(sb2);
      }
    }
  }
  for (const a of acts) if (a.kind === 'choose_effect' && GATED_PICKS.has(effKinds.get(a.args.index)) && S.pickOpen !== a.args.index) S.forkClaimed.add(a);       // (Digging / Pouch / Store: their moves are chosen after their button has been clicked)
  for (const a of acts) if (a.kind === 'choose_effect' && typeof a.args.card === 'string' && ['assertion', 'search_discard'].includes(effKinds.get(a.args.index))) S.forkClaimed.add(a);       // (Assertion / Horse Whisperer: the cards are chosen in the lightbox)
  for (const a of acts) if (a.kind === 'choose_effect' && a.args.keep !== undefined && effKinds.get(a.args.index) === 'scavenge') S.forkClaimed.add(a);       // (Scavenging: the card to keep is chosen in the lightbox)
  revealBar(bar, cur.options, acts, (a) => { if (!S.forkBusy) playFork(a); });          // (Perception / Hunter / Scuba Dive / Scavenging with the lightbox hidden: Confirm / Cancel of the selection made in the hand, reveal.js)
  for (const a of acts) if (a.kind === 'choose_effect' && (Array.isArray(a.args.discard) || (typeof a.args.card === 'string' && /^F\d{3}/.test(a.args.card)))) S.forkClaimed.add(a);       // (Adapt / Resistance / the endgame discard: the cards are chosen in the lightbox, one move per combination is no button)
  const placeActs = acts.filter((a) => a.kind === 'place_building');
  for (const a of placeActs) S.forkClaimed.add(a);
  // BDW2's crane: the "Reposition (crane)" button of the effects starts the move; until then neither the pieces menu nor the skip button is shown, afterwards the skip button sits beside the placement controls
  const moveOnly = placeActs.length > 0 && placeActs.every((a) => a.args.move);
  const freeBuild = placeActs.length && S.placement && S.placement.locked && !S.placement.move && !incomeBarOn(cur.options);          // a building a clicked bonus gives (a project's size-2 enclosure...): BGA's own view
  if (freeBuild) {                                                                   // "You may build a size-2 enclosure for free" + Pass; the ✓ on the zoo map places it, Undo / Restart follow (owner 2026-12-09, BGA: "You may build a building for free (map bonus space)")
    const seat = placeActs[0].player, t = S.placement.type, piece = /^size-\d+$/.test(t) ? t + ' enclosure' : t.replace(/-/g, ' ');
    const badge = bar.querySelector('.acbadge');
    bar.replaceChildren();
    if (badge) bar.append(badge);
    const w = el('span', 'who', snapWho(seat)); w.style.color = seatText(seat);
    const done = acts.filter((a) => a.kind === 'finish_build' || (a.kind === 'skip_effect' && effKinds.get(a.args.index) === 'build'));          // (the bonus's building is an optional `build` effect: its skip; a build action's own end is `finish_build`)
    for (const a of acts) if (a.kind === 'choose_effect' || a.kind === 'skip_effect') S.forkClaimed.add(a);
    bar.append(w, el('b', '', ' ' + (done.length ? 'may' : 'must') + ' build ' + (/^[aeiou]/.test(piece) ? 'an ' : 'a ') + piece + ' for free'));
    for (const a of done) { S.forkClaimed.add(a); const pb = el('button', 'forkmove passbtn', 'Pass'); pb.type = 'button'; pb.disabled = S.forkBusy; pb.onclick = () => { if (!S.forkBusy) playFork(a); }; bar.append(pb); }
  } else if (placeActs.length && !(moveOnly && !S.placement) && !incomeBarOn(cur.options) && !cardSnapOpen(cur.options)) renderPlacementControls(bar, placeActs);          // (an animal's Snapping opened: only its view)          // (the break's income bar: the enclosure starts with its income button and is placed with the ✓ on the map, no "size 2" / Place the building in the bar)          // (the break's income bar: the enclosure starts with its income button)
  if (!freeBuild && !S.placement && !incomeBarOn(cur.options) && !cardSnapOpen(cur.options)) {          // a sponsor's building with no legal place: its grey button, greyed out and unclickable (owner 2026-12-11); the Pass passes it
    for (const e of (((cur.options && cur.options.effects) || [])).filter(blockedBuild)) {
      const wrap = el('div', 'placectl'), b = el('button', 'forkmove placeone abtn incbtn');
      b.type = 'button'; b.disabled = true;
      const piece = /^size-\d+$/.test(e.type) ? 'size-' + e.type.slice(5) + ' enclosure' : String(e.type).replace(/-/g, ' ');
      const sp = spriteOf({ type: e.type });
      if (sp) { const img = el('img'); img.src = encUrl(sp); img.alt = ''; const k = Math.min(0.12, 28 / sp.size[1]); img.style.width = (sp.size[0] * k) + 'px'; img.style.height = (sp.size[1] * k) + 'px'; b.append(img); }
      b.append(el('b', '', cardName(e.source)));
      wrap.append(b); bar.append(wrap);
    }
  }
  const craneIdx = new Set((((cur.options && cur.options.effects) || [])).filter((e) => e.kind === 'build' && /^Crane:/.test(e.name || '')).map((e) => e.index));
  for (const a of acts.filter((x) => x.kind === 'skip_effect' && craneIdx.has(x.args.index))) {
    if (moveOnly && !(S.placement && S.placement.move)) { S.forkClaimed.add(a); continue; }
    S.forkClaimed.add(a); bar.append(btn(a, 'Skip the reposition', false));
  }
  const spGated = sponsorGated();                                                  // (the Sponsors choice: a sponsor is chosen after Play a sponsor; until then its moves are claimed but not offered)
  if (spGated) for (const a of acts) if (a.kind === 'play_sponsor') S.forkClaimed.add(a);
  for (const a of acts) if (closedAnimal(a)) S.forkClaimed.add(a);                  // (map T2: the animal of a placement bonus is chosen once its button was clicked)
  const handActs = S.snapMode ? [] : acts.filter((a) => a.args && a.args.card && !a.args.from_display && !closedAnimal(a) && ['play_animal', 'play_sponsor', 'sponsor_side'].includes(a.kind) && a.args.op !== 'discard_snap' && a.args.op !== 'discard_money' && a.args.op !== 'discard_strength' && a.args.op !== 'discard_play' && !(spGated && a.kind === 'play_sponsor'));
  const dispActs = S.snapMode ? [] : acts.filter((a) => a.args && a.args.card && (a.args.from_display || (a.kind === 'take_cards' && a.args.mode !== 'deck')) && takeAllowed(a) && !(spGated && a.kind === 'play_sponsor'));          // (the break's income bar: only the take that was opened)
  const discardActs = acts.filter((a) => a.kind === 'discard_cards');
  const marketActs = acts.filter((a) => a.kind === 'choose_effect' && typeof a.args.card === 'string' && ((cur.options && cur.options.effects) || []).some((e) => e.index === a.args.index && e.kind === 'marketing'));
  for (const a of marketActs) S.forkClaimed.add(a);
  if (S.autoReveal && S.autoReveal.step <= S.step) {                       // Scuba Dive 3 was chosen (action-bar.js): the reveal it leaves is played at once, after the usual warning that it cannot be taken back
    const want = S.autoReveal;
    S.autoReveal = null;
    const rev = acts.find((a) => a.kind === 'choose_effect' && a.args.index === want.index && a.args.reveal);
    if (rev && !S.forkBusy) { setTimeout(() => playFork(rev), 0); return; }
  }
  if (S.autoMarket !== undefined && S.autoMarket !== null) {               // the marketing bonus was just taken with the Marketing button (action-bar.js `effectButton`): its choice opens by itself
    const idx = marketActs.length ? marketActs[0].args.index : null;
    if (S.autoMarket <= S.step) { if (idx !== null && S.marketMode === null) { S.marketMode = idx; S.forkDockStep = -1; } S.autoMarket = null; }
  }
  const tokenMove = cur.action ? (cur.action.kind === 'use_token' ? cur.action : null) : S.tokenUsed && S.tokenUsed.step === S.step ? { args: { token: S.tokenUsed.token } } : null;          // a notepad token was just used (Marketing, Extra Shift): its effect's choice is the step, opened at once, never the "may resolve an effect" list (owner 2026-12-08; also after F5 / Undo back to it)
  if (tokenMove && S.marketMode === null && !S.bpick) {
    const eff = ((cur.options && cur.options.effects) || []).filter((e) => e.source === tokenMove.args.token).pop();
    if (eff && eff.kind === 'marketing' && marketActs.some((a) => a.args.index === eff.index)) { S.marketMode = eff.index; S.forkDockStep = -1; }
    else if (eff && MAP_PICKS.has(eff.kind) && acts.some((a) => a.kind === 'choose_effect' && a.args.index === eff.index)) { S.bpick = { kind: eff.kind, index: eff.index, sel: [], opt: 0 }; S.forkDockStep = -1; }
  }
  S.choiceAuto = tokenMove ? S.step : null;
  if (S.marketMode !== null && marketActs.some((a) => a.args.index === S.marketMode)) {   // Marketing: only this choice in the bar (owner 2026-12-01): a sponsor of the hand (the others are greyed in the hand), then confirm; Pass, or Cancel back to the other effects
    const mine = marketActs.filter((a) => a.args.index === S.marketMode), p0 = mine[0].player;
    bar.replaceChildren();
    const who0 = el('span', 'who', seatName(p0));
    who0.style.color = seatText(p0);
    const pickedKey = marked(p0 + ':hand', st.players[p0].hand).find((k) => mine.some((a) => a.args.card === k));
    const match = mine.find((a) => a.args.card === pickedKey);
    const ok = match ? btn(match, 'Confirm', true) : el('button', 'forkmove forkconfirm', 'Confirm');
    ok.type = 'button'; ok.disabled = !match || S.forkBusy;
    bar.append(who0, el('b', '', ' must choose a sponsor from ' + (seatName(marketActs[0].player) === 'You' ? 'your' : 'their') + ' hand to market'), ok);
    for (const a of acts.filter((x) => x.kind === 'skip_effect' && x.args.index === S.marketMode)) S.forkClaimed.add(a);          // (no Pass: a click by mistake would give the Marketing up; owner 2026-12-08. Without a token: Cancel goes back to the effects, where it can be passed)
    const auto = S.choiceAuto === S.step;                                     // (opened by a token: the choice is the whole step, there is nothing to go back to)
    if (!auto || cardPicked()) {
      const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      back.type = 'button';
      back.onclick = () => { if (!cardPicked()) S.marketMode = null; cardMarks.clear(); render(); };          // (a sponsor selected: Cancel only unselects it, the Marketing choice stays open)
      bar.append(back);
    }
    if (auto) stepTurnButtons(bar, cur, acts);
    if (S.forkDockStep !== S.step) {                                         // (the hand of the player is open, with the sponsors that can be marketed)
      S.forkDockStep = S.step;
      if (S.dockSel.seat !== p0 || S.dockSel.kind !== 'hand' || S.dockHidden) { S.dockSel = { seat: p0, kind: 'hand' }; S.dockHidden = false; renderDock(curState()); }
    }
    S.forkSolo = true;
    return;
  }
  const unstoreSeat = unstoreSeatOf(acts, st), unstoreActs = acts.filter((a) => a.kind === 'unstore' && a.player === unstoreSeat);          // (both seats can have `unstore` at once only while a Pilfering asks the other one for a card)
  if (S.unstoreMode !== null && S.unstoreMode !== unstoreSeat) S.unstoreMode = null;          // (nothing left to unstore, or the view belongs to the other seat: it closes)          // (nothing left to unstore: the view closes)
  if (S.unstoreMode !== null) {                                                       // the unstore view is open: only its prompt
    unstoreBar(bar, S.unstoreMode, () => { if (PLAY || SANDBOX) playTurnButtons(bar, acts); else forkTurnButtons(bar, st, acts); });
    S.forkSolo = true;
    return;
  }
  const t1Acts = acts.filter((a) => a.kind === 't1_discard');
  if (S.t1Mode && !t1Acts.length) S.t1Mode = false;                                 // (the discard was made or is not offered any more: the view closes)
  if (S.t1Mode) {                                                                  // map T1: the card to discard is picked (BGA's view): only its prompt
    t1Bar(bar, t1Acts[0].player, t1Acts, () => { if (PLAY || SANDBOX) playTurnButtons(bar, acts); else forkTurnButtons(bar, st, acts); });
    S.forkSolo = true;
    return;
  }
  const harborActs = acts.filter((a) => a.kind === 'harbor_sell' && st && a.player === st.active_player);          // (the engine offers the sale to the player whose turn it is, game.py `harbor_ready`: until the turn is confirmed)
  if (S.harborMode !== null && harborActs.some((a) => a.player === S.harborMode)) {          // the sale is open: only its prompt (BGA's)
    harborBar(bar, S.harborMode, harborActs, () => { if (PLAY || SANDBOX) playTurnButtons(bar, acts); else forkTurnButtons(bar, st, acts); });
    S.forkSolo = true;
    return;
  }
  const thrActs = acts.filter((a) => a.kind === 'choose_effect' && (a.args.upgrade || a.args.hire) && ((cur.options && cur.options.effects) || []).some((e) => e.index === a.args.index && (e.kind === 'threshold2' || e.kind === 'upgrade')));
  for (const a of thrActs) S.forkClaimed.add(a);
  if (!S.thresholdMode) {                                                          // an upgrade effect that is the player's only decision: its action cards are shown at once, never a lone "Upgrade" button (owner 2026-12-09: after Undo the lone-button rule does not fire, `S.autoHold`, and the grey button showed)
    const effs = (cur.options && cur.options.effects) || [];
    const up = effs.find((e) => e.kind === 'upgrade' && thrActs.some((a) => a.args.index === e.index && a.args.upgrade));
    const decisions = acts.filter((a) => a.kind === 'choose_effect' || a.kind === 'skip_effect');
    if (up && decisions.every((a) => a.args.index === up.index)) S.thresholdMode = { index: up.index, stage: 'upgrade' };
  }
  if (S.thresholdMode && thrActs.some((a) => a.args.index === S.thresholdMode.index)) {      // 2 conservation: gain a worker or an upgrade (then which action card)
    const mine = thrActs.filter((a) => a.args.index === S.thresholdMode.index), p0 = mine[0].player;
    const hire = mine.filter((a) => a.args.hire), ups = mine.filter((a) => a.args.upgrade);
    bar.replaceChildren();
    const who0 = el('span', 'who', seatName(p0));
    who0.style.color = seatText(p0);
    bar.append(who0);
    {                                                                          // (the choice of the action card to upgrade; the worker / upgrade choice itself is the pair of pentagon buttons of `effectButton`)
      bar.append(el('b', '', ' must choose an action card to upgrade'));
      for (const a of ups) {                                                      // BGA's look (owner 2026-12-09, mock option A): the light-blue action card buttons of the "choose an action card" bar, icon only, no strength
        const mine = (st.players[p0].action_cards || []).find((c) => c.type === a.args.upgrade) || {};        // (the card as the player has it: its tokens and variant badge)
        const b = el('span', 'abtn acbtn choosable' + (S.forkBusy ? ' off' : ''));
        b.append(pic(ACTION_ICON[a.args.upgrade], 22));
        (mine.tokens || []).forEach((t, k) => {
          const id = CARD_TOKEN_ICON[t]; if (!id) return;
          const tk = el('img', 'actoken'); tk.src = iconUrl(id); tk.alt = t; tk.style.setProperty('--k', String(k));
          tk.dataset.actionToken = t; tk.dataset.tokenIndex = k;
          b.append(tk);
        });
        if (S.replay.marine_worlds && mine.variant) {
          const v = el('img', 'variant');
          v.src = '/action_icons/' + mine.type + '_' + mine.variant + '_' + (mine.level === 2 ? 2 : 1) + '.webp'; v.alt = 'Variant ' + mine.variant;
          b.append(v);
        }
        b.onclick = () => { if (!S.forkBusy) playFork(a); };
        bar.append(b);
      }
      const elsewhere = acts.some((a) => (a.kind === 'choose_effect' || a.kind === 'skip_effect') && a.args.index !== S.thresholdMode.index);          // (another decision is open: Cancel goes back to the bonus list; the upgrade alone opens at once and has nothing to go back to)
      if (hire.length || elsewhere) { const back = el('button', 'forkmove passbtn skipcancel', 'Cancel'); back.type = 'button'; back.onclick = () => { S.thresholdMode = null; refreshBar(); }; bar.append(back); }
    }
  }
  const mulActs = acts.filter((a) => a.kind === 'choose_effect' && typeof a.args.multiplier === 'string' && ((cur.options && cur.options.effects) || []).some((e) => e.index === a.args.index && e.kind === 'multiplier'));
  for (const a of mulActs) S.forkClaimed.add(a);
  if (mulActs.length) {                                                             // a Multiplier token: the player's action cards are shown in their order, click the one that gets the token
    const effs = (cur.options && cur.options.effects) || [], p0 = mulActs[0].player;
    const mulIdx = new Set(effs.filter((e) => e.kind === 'multiplier').map((e) => String(e.index)));
    const others = [...bar.querySelectorAll('[data-eff]')].filter((n) => !mulIdx.has(n.dataset.eff) && !n.classList.contains('off'));          // (the buttons the bar really shows for the other effects, not every pending effect: Peacocking / automatic gains have none. The Multiplier alone is no choice of buttons: its view opens by itself and has no Cancel, which would land on a lone x2 button never seen; owner 2026-12-14)
    const idx = S.multiplierMode !== null && mulActs.some((a) => a.args.index === S.multiplierMode) ? S.multiplierMode : !others.length ? mulActs[0].args.index : null;     // (the only effect left: no need to click its button first)
    if (idx !== null) {
      const mine = mulActs.filter((a) => a.args.index === idx);
      bar.replaceChildren();
      const who0 = el('span', 'who', seatName(p0));
      who0.style.color = seatText(p0);
      bar.append(who0, el('b', '', ' must choose an action to put a multiplier token on'));
      (st.players[p0].action_cards || []).forEach((c, i) => {
        const a = mine.find((x) => x.args.multiplier === c.type);
        const b = el('span', 'abtn acbtn' + (c.level === 2 ? ' lvl2' : '') + (a ? ' choosable' : ' off'));
        b.append(pic(ACTION_ICON[c.type], 22), el('b', '', i + 1));
        if (S.replay.marine_worlds && c.variant) { const v = el('img', 'variant'); v.src = '/action_icons/' + c.type + '_' + c.variant + '_' + (c.level === 2 ? 2 : 1) + '.webp'; v.alt = 'Variant ' + c.variant; b.append(v); }
        if (a) b.onclick = () => { if (!S.forkBusy) playFork(a); };
        bar.append(b);
      });
      if (others.length) { const back = el('button', 'forkmove passbtn skipcancel autoback', 'Cancel'); back.type = 'button'; back.onclick = () => { S.multiplierMode = null; refreshBar(); }; bar.append(back); }
    }
  }
  const s1Effs = ((cur.options && cur.options.effects) || []);
  const s1Acts = acts.filter((a) => a.kind === 'choose_effect' && typeof a.args.type === 'string' && s1Effs.some((e) => e.index === a.args.index && e.kind === 'slot1'));
  for (const a of s1Acts) S.forkClaimed.add(a);
  let s1Open = false;                                                              // (the Clever view is open: it stands alone, see below)
  if (s1Acts.length) {                                                              // Clever: the player's action cards are shown in their order, click the one that goes to slot 1
    const p0 = s1Acts[0].player;
    const others = s1Effs.filter((e) => e.kind !== 'slot1' && !(e.kind === 'gain' && (e.res === 'money' || e.res === 'xtoken')) && !/^income_/.test(e.kind));
    const idx = S.slot1Mode !== null && S.slot1Mode !== undefined && s1Acts.some((a) => a.args.index === S.slot1Mode) ? S.slot1Mode : null;          // (opens only when the player clicks the Clever button, which shows the 2 money it costs)
    if (idx !== null) {
      s1Open = true;
      const mine = s1Acts.filter((a) => a.args.index === idx);
      const skip = acts.find((a) => a.kind === 'skip_effect' && a.args.index === idx);
      if (skip) S.forkClaimed.add(skip);
      bar.replaceChildren();
      const who0 = el('span', 'who', seatName(p0));
      who0.style.color = seatText(p0);
      bar.append(who0, el('b', '', ' must choose an action card to put on slot 1'));
      (st.players[p0].action_cards || []).forEach((c, i) => {
        const a = mine.find((x) => x.args.type === c.type);
        const b = el('span', 'abtn acbtn' + (c.level === 2 ? ' lvl2' : '') + (a ? ' choosable' : ' off'));
        b.append(pic(ACTION_ICON[c.type], 22), el('b', '', i + 1));
        if (S.replay.marine_worlds && c.variant) { const v = el('img', 'variant'); v.src = '/action_icons/' + c.type + '_' + c.variant + '_' + (c.level === 2 ? 2 : 1) + '.webp'; v.alt = 'Variant ' + c.variant; b.append(v); }
        if (a) b.onclick = () => { if (!S.forkBusy) playFork(a); };
        bar.append(b);
      });
      if (skip) { const sk = el('button', 'forkmove passbtn', 'Pass'); sk.type = 'button'; sk.onclick = () => { if (!S.forkBusy) playFork(skip); }; bar.append(sk); }
      if (others.length) { const back = el('button', 'forkmove passbtn skipcancel autoback', 'Cancel'); back.type = 'button'; back.onclick = () => { S.slot1Mode = null; refreshBar(); }; bar.append(back); }
    }
  }
  S.forkSolo = false;                                                                // (a prompt that stands alone: none of the other moves is listed beside it)
  if (freeBuild) S.forkSolo = true;                                                  // (the free building's view stands alone: Undo / Restart only)
  if (s1Open) S.forkSolo = true;                                                     // (the Clever view has its own Pass: no second one for "pass all optional effects" beside it, owner 2026-12-12)
  for (const a of acts) if (a.kind === 'choose_effect' && (MAP_PICKS.has(effKinds.get(a.args.index)) || (effKinds.get(a.args.index) === 'expedition' && a.args.send !== undefined))) S.forkClaimed.add(a);       // (Cut Down / Enlarge / Reposition / Move in / Archaeologist: chosen on the map after the effect's button)
  const bp = bpickInfo();
  if (bp) bpickBar(bar, bp, cur, acts);
  const singleActs = acts.filter((a) => a.kind === 'animals_single');
  for (const a of singleActs) S.forkClaimed.add(a);
  const slotActs = acts.filter((a) => a.kind === 'choose_slot');
  for (const a of slotActs) S.forkClaimed.add(a);
  const hadPick = !!S.slotPick;
  S.slotPick = null;
  if (slotActs.length && !S.placement) {                                             // Support a conservation project, second step (BGA's words): "Which slot of <project>?", "First slot / Second slot / Third slot" for the free ones,
    const pSl = slotActs[0].player;                                                  // the same slots on the project's strip of the board (projects.js `slotTargets`), Cancel back to the choice of the project (owner 2026-12-09)
    const pkey = ((cur.options || {}).association || {}).project || ((cur.action || {}).args || {}).project || null;          // (the options of a fork saved before the server sent the key: the step's own move names the project)
    bar.replaceChildren();
    bar.append(el('b', '', pkey ? 'Which slot of ' + cardName(pkey) + '?' : 'Which slot?'));
    const bySlot = new Map();
    for (const a of slotActs) { if (!bySlot.has(a.args.slot)) bySlot.set(a.args.slot, []); bySlot.get(a.args.slot).push(a); }
    // A slot that can be reached in several ways (the project icon token of the notepad, a token of Breeding Cooperation / Breeding Program): the page picks one by itself (owner
    // 2026-12-10): the fewest tokens, a Breeding token before the icon token (which warns when it is spent), no menu.
    const tokensOf = (x) => (x.args.icon ? 1 : 0) + (Array.isArray(x.args.token) ? x.args.token.length : x.args.token ? 1 : 0);
    const best = (list) => [...list].sort((x, y) => tokensOf(x) - tokensOf(y) || (x.args.icon ? 1 : 0) - (y.args.icon ? 1 : 0))[0];
    const pick = (slot) => { const list = bySlot.get(slot); if (S.forkBusy || !list) return; playFork(best(list)); };
    const slotGains = ((cur.options || {}).association || {}).slots || {};
    for (const slot of [...bySlot.keys()].sort((x, y) => x - y)) {
      const b = el('button', 'forkmove forkchoice slotbtn');
      b.append(...slotGainNodes(slotGains[slot]), document.createTextNode((slotGains[slot] ? ' ' : '') + SLOT_NAMES[slot]));          // (what the slot gives first, then its name; owner 2026-12-17)
      b.type = 'button'; b.disabled = S.forkBusy; b.style.setProperty('--pc', seatColor(pSl));
      b.onclick = () => pick(slot);
      bar.append(b);
    }
    const cancel = el('button', 'forkmove passbtn skipcancel stepback', 'Cancel');
    cancel.type = 'button'; cancel.disabled = S.forkBusy;
    cancel.onclick = () => projectCancel();
    bar.append(cancel);
    if (pkey) S.slotPick = { key: pkey, slots: [...bySlot.keys()], pick };
    slotTargets();
    if (S.forkMenu) {                                                                // (a slot with several ways to pay / to cover it: the choices of the button)
      const row = el('span', 'forkmenu');
      for (const a of S.forkMenu.acts) { const mb = el('button', 'forkmove', a.text); mb.type = 'button'; mb.disabled = S.forkBusy; mb.onclick = () => playFork(a); row.append(mb); }
      bar.append(row);
    }
    S.forkSolo = true;
    if (PLAY || SANDBOX) playTurnButtons(bar, acts);
    else forkTurnButtons(bar, st, acts);
    return;
  }
  if (hadPick) slotTargets();                                                       // (the slot choice is over: its targets leave the strip)
  if (singleActs.length && animalsChoicePending()) {                                 // Ignore Animals: how the animals are played, asked before the first one
    const pS = singleActs[0].player;
    bar.replaceChildren();
    const whoS = el('span', 'who', seatName(pS));
    whoS.style.color = seatText(pS);
    const two = el('button', 'forkmove forkchoice', 'Play 2 animals'), one = el('button', 'forkmove forkchoice', 'Play 1 animal and ignore 1 condition');
    for (const b of [two, one]) { b.type = 'button'; b.disabled = S.forkBusy; b.style.setProperty('--pc', seatColor(pS)); }
    two.onclick = () => { S.animalsMode = 'two'; render(); };
    one.onclick = () => { if (!S.forkBusy) playFork(singleActs[0]); };
    bar.append(whoS, el('b', '', ' must choose how to play animals'), two, one);
    S.forkSolo = true;
    if (PLAY || SANDBOX) playTurnButtons(bar, acts);
    else forkTurnButtons(bar, st, acts);
    return;
  }
  const endActs = acts.filter((a) => a.kind === 'choose_effect' && typeof a.args.card === 'string' && effKinds.get(a.args.index) === 'endgame_discard');
  for (const a of endActs) S.forkClaimed.add(a);
  if (endActs.length) {                                                             // conservation 10: the endgame card to discard is chosen in the endgame tab of the hand, then confirmed
    const p0 = endActs[0].player;
    if (S.forkDockStep !== S.step) { S.forkDockStep = S.step; S.dockSel = { seat: p0, kind: 'endgame' }; S.dockHidden = false; renderDock(curState()); }
    const picked = marked(p0 + ':endgame', st.players[p0].endgame_hand || []).find((k) => endActs.some((a) => a.args.card === k));
    const match = endActs.find((a) => a.args.card === picked);
    bar.replaceChildren();
    const whoE = el('span', 'who', seatName(p0));
    whoE.style.color = seatText(p0);
    const ok = el('button', 'forkmove forkconfirm', 'Confirm');
    ok.type = 'button'; ok.disabled = !match || S.forkBusy;
    ok.onclick = () => { if (match) playFork(match); };
    bar.append(whoE, el('b', '', ' must choose an endgame card to discard' + (picked ? ': ' + cardName(picked) : '')), ok);
    S.forkSolo = true;
  }
  const glideActs = acts.filter((a) => a.kind === 'choose_effect' && typeof a.args.gain === 'string' && effKinds.get(a.args.index) === 'glide_gain');
  for (const a of glideActs) S.forkClaimed.add(a);
  if (glideActs.length) {                                                           // Glide: the bonuses are chosen one by one (one per sea animal icon), only this prompt is left
    const first = Math.min(...glideActs.map((a) => a.args.index)), p0 = glideActs[0].player;
    bar.replaceChildren();
    const whoG = el('span', 'who', seatName(p0));
    whoG.style.color = seatText(p0);
    bar.append(whoG, el('b', '', ' must choose a bonus (Glide effect)'));
    for (const [gain, label, icon] of [['reputation', '1 reputation', amountIcon('reputation', 1)], ['kiosk', '1 kiosk', (() => { const i = el('img', 'icon'); i.src = iconUrl(ICON_IDS['bonus:kiosk']); i.alt = '1 kiosk'; i.height = 28; return i; })()], ['appeal', '2 appeal', amountIcon('appeal', 2)]]) {
      const a = glideActs.find((x) => x.args.index === first && x.args.gain === gain);
      const b = el('button', 'forkmove forkchoice');
      b.type = 'button'; b.disabled = !a || S.forkBusy;
      b.style.setProperty('--pc', seatColor(p0));
      if (icon) b.append(icon); else b.append(el('span', '', label));          // (the icon alone: its number says how many)
      if (a) b.onclick = () => playFork(a);
      bar.append(b);
    }
  }
  const cardActsAll = acts.filter((a) => a.kind === 'choose_effect' && Array.isArray(a.args.cards));      // an effect that takes cards of the hand or the display (Sunbathing, Glide, Shark Attack, the break discard)
  const cardEff = cardActsAll.filter((a) => !CARD_PICKS.has(effKinds.get(a.args.index)) || S.pickOpen === a.args.index);          // (Sunbathing / Glide / Shark Attack: the choice is open once their button was clicked)
  for (const a of [...handActs, ...dispActs, ...discardActs, ...cardActsAll]) S.forkClaimed.add(a);
  const pickGroups = [];                                                            // an effect that takes one card of the hand or the display: select it, then confirm
  {
    const byIdx = new Map();
    for (const a of acts) if (cardPickAct(a)) { if (!byIdx.has(a.args.index)) byIdx.set(a.args.index, []); byIdx.get(a.args.index).push(a); }
    for (const [idx, list] of byIdx) {
      const hand0 = st.players[list[0].player].hand;
      if (!list.every((a) => st.display.includes(pickCardOf(a)) || hand0.includes(pickCardOf(a)))) continue;
      for (const a of list) S.forkClaimed.add(a);
      pickGroups.push({ idx, p: list[0].player, list });
    }
  }
  const initActs = acts.filter((a) => a.kind === 'initial_discard');
  for (const a of initActs) S.forkClaimed.add(a);
  const actor = (handActs[0] || discardActs[0] || cardEff[0] || initActs[0] || (pickGroups[0] && pickGroups[0].list[0]) || (S.marketMode !== null ? marketActs[0] : null) || {}).player;
  if (actor !== undefined && S.forkDockStep !== S.step) {                              // the hand of the player who has to choose is open
    S.forkDockStep = S.step;
    const grew = S.step > 0 && S.dockSel.kind === 'hand' && !S.dockHidden && S.dockSel.seat !== actor
      && ((curState().players[S.dockSel.seat] || {}).hand || []).length > ((S.replay.steps[S.step - 1].state.players[S.dockSel.seat] || {}).hand || []).length;
    const open = () => { if (S.step === step0) S.dockActive = actor; if (S.step === step0 && (S.dockSel.seat !== actor || S.dockSel.kind !== 'hand' || S.dockHidden)) { S.dockSel = { seat: actor, kind: 'hand' }; S.dockHidden = false; renderDock(curState()); } };
    const step0 = S.step;
    if (grew) {                                                                      // (another player's hand just got a card, e.g. the 2nd Lagoon person sponsor: that hand stays open while the card flies in, then the chooser's hand opens)
      const t0 = performance.now(), wait = () => { if (S.step !== step0) return; if (performance.now() - t0 < 20000 && cardAnimationsBusy()) setTimeout(wait, 100); else setTimeout(open, 250); };
      setTimeout(wait, 150);
    } else open();
  }
  const chosen = [];                                                                // [card, its legal moves] of the selected cards
  for (const [s2, p] of st.players.entries()) {
    for (const k of marked(s2 + ':hand', p.hand)) {
      const mine = handActs.filter((a) => a.player === s2 && a.args.card === k && !a.args.stored);
      if (mine.length) chosen.push([k, mine]);
    }
    if (S.unstoreMode === null) for (const k of marked(s2 + ':stored', p.stored || [])) {          // map 11: an animal clicked in the storage is played from there (owner 2026-12-07)
      const mine = handActs.filter((a) => a.player === s2 && a.args.card === k && a.args.stored);
      if (mine.length) chosen.push([k, mine]);
    }
  }
  for (const k of marked('display', st.display)) {
    const mine = dispActs.filter((a) => a.args.card === k);
    if (k && mine.length) chosen.push([k, mine]);
  }
  const ownBar = (p, text) => {                                                     // a selection with a prompt of its own: that prompt replaces the general one (one name, one prompt; the action badge stays, the other moves wait)
    const badge = bar.querySelector('.acbadge');
    bar.replaceChildren();
    if (badge) bar.append(badge);
    const w = el('span', 'who', seatName(p));
    w.style.color = seatText(p);
    bar.append(w, el('b', '', ' ' + text));
    S.forkSolo = true;
  };
  const keepLine = () => {                                                          // the bar as it is, only the name and the prompt line stay (the other buttons wait while a card is selected)
    const badge = bar.querySelector('.acbadge'), who = bar.querySelector('.who'), line = who && who.nextElementSibling;
    if (!who || !line || line.tagName !== 'B') return false;
    bar.replaceChildren();
    if (badge) bar.append(badge);
    bar.append(who, line);
    S.forkSolo = true;
    return true;
  };
  const snapBar = (p) => {                                                          // the Snapping bonus, a card selected: the line of its view stays ("Snapping: ... must snap one card"), Confirm / Cancel are added (owner 2026-12-09)
    const badge = bar.querySelector('.acbadge');
    bar.replaceChildren();
    if (badge) bar.append(badge);
    const snapOf = ((cur.options && cur.options.effects) || []).find((e) => e.index === S.takeOpen);
    bar.append(...snapPrompt(p, 'must', snapOf && snapOf.small ? snapOf : null));
    S.forkSolo = true;
  };
  const cancelSel = () => {                                                         // (unselects the card: the general prompt and the other moves come back)
    const c = el('button', 'forkmove passbtn skipcancel', 'Cancel');
    c.type = 'button';
    c.onclick = () => { S.animalEnc = null; for (const m of [...cardMarks]) if (/:hand#|^display#|:stored#/.test(m)) cardMarks.delete(m); render(); };
    return c;
  };
  const animalIdx = openAnimal();
  if (animalIdx !== null && !chosen.length) {                                       // map T2's placement bonus: an animal of the hand is chosen, or passed; Cancel back to the other effects (none when this is the only one)
    ownBar(handActs[0].player, 'may play an animal from hand');
    for (const a of acts.filter((x) => x.kind === 'skip_effect' && x.args.index === animalIdx)) { S.forkClaimed.add(a); bar.append(btn(a, 'Pass', false)); }
    if (S.pickOpen !== null) {
      const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      back.type = 'button'; back.onclick = () => { S.pickOpen = null; render(); };
      bar.append(back);
    }
  }
  if (chosen.length) {                                                              // one selected card: its moves (a single one is a confirm button)
    const k = chosen[0][0], mine = chosen[0][1].filter((a, i, all) => all.findIndex((b) => b.kind === a.kind && b.player === a.player && JSON.stringify(b.args) === JSON.stringify(a.args)) === i);          // (the same move listed twice, e.g. the take of two card hexes of one building pending at once: one move, one Confirm; owner 2026-12-11)
    const openEff = S.takeOpen !== null && S.takeOpen !== undefined && incomeBarOn(cur.options) ? ((cur.options.effects || []).find((e) => e.index === S.takeOpen) || null) : null;
    if (openEff && mine.every((a) => a.kind === 'take_cards')) return;          // the break's income take: the selected display card is confirmed in the take's own bar (action-bar.js `incomeBar`)
    const withEnc = mine.filter((a) => a.kind === 'play_animal' && 'x' in a.args);
    if (withEnc.length) {                                                           // an animal: click an enclosure of the zoo that can take it (black border; the clicked one turns blue), then confirm (as on BGA: nothing is preselected, no Confirm before a click; owner 2026-12-10)
      const seatA = mine[0].player;
      const enc = S.animalEnc && S.animalEnc.card === k ? S.animalEnc : null;
      ownBar(seatA, 'must select an enclosure for ' + cardName(k));
      const match = enc ? withEnc.find((a) => a.args.x === enc.x && a.args.y === enc.y) : null;
      if (match) { const ok = btn(match, 'Confirm', true); ok.type = 'button'; ok.disabled = S.forkBusy; bar.append(ok); }
      for (const a of mine) S.forkClaimed.add(a);
      for (const a of mine.filter((x) => !('x' in x.args)).slice(0, 1)) bar.append(btn(a, 'Flock', false));       // (a flock animal needs no enclosure)
      bar.append(cancelSel());
    } else {                                                                        // a sponsor, a card of the display...: "must confirm: Play Explorer" (several ways: one button each)
      if (mine.length === 1 && mine[0].kind === 'take_cards' && mine[0].args.mode === 'snap' && snapPickOpen() && cur.options && cur.options.take && cur.options.take.remaining !== undefined) ownBar(mine[0].player, secondSnap(cur.options) ? 'may snap a second card' : 'must snap 1 card from the display');          // (the Cards action's Snap pick: the line stays the same with a card selected; owner 2026-12-11)
      else if (mine.length === 1 && mine[0].kind === 'take_cards' && mine[0].args.mode === 'snap' && (snapViewActive(cur.options) || cardSnapOpen(cur.options))) snapBar(mine[0].player);          // (a bonus's snap view, or an animal's Snapping opened with its button)
      else if (mine.length === 1 && mine[0].kind === 'take_cards' && mine[0].args.mode === 'range' && cur.options && cur.options.take && cur.options.take.remaining !== undefined) ownBar(mine[0].player, 'must take ' + cardName(k) + ' from reputation range');          // (the Cards action's take from the display range; owner 2026-12-11)
      else if (mine.length === 1 && mine[0].kind === 'take_cards' && cur.options && cur.options.take && cur.options.take.remaining === undefined && keepLine()) { /* (a card take of a bonus, a card selected: its line stays ("must take 1 card from deck or display (placement bonus)"), only Confirm / Cancel are added; owner 2026-12-11) */ }
      else if (mine.every((a) => a.kind === 'play_sponsor') && cur.options && cur.options.sponsors && (S.sponsorPick === S.step || sponsorChoice(cur.options))) ownBar(mine[0].player, 'must play a sponsor from ' + (cur.options.sponsors.level >= 2 ? 'hand or display' : 'hand'));          // (the Sponsors pick: the line stays the same with a sponsor selected, only Confirm / Cancel are added; owner 2026-12-11)
      else if (mine.length === 1 && keepLine()) { /* (any other card with one move: a sponsor of the Sponsors action's second play, a flock animal...: the line stays, only Confirm / Cancel are added; owner 2026-12-11) */ }
      else ownBar(mine[0].player, mine.length === 1 ? 'must confirm: ' + mine[0].text : 'must choose how to use ' + cardName(k));
      for (const a of mine) bar.append(btn(a, mine.length === 1 ? (a.args.flock ? 'Flock' : 'Confirm') : a.text, mine.length === 1));
      bar.append(cancelSel());
    }
  } else if (handActs.length || dispActs.length) {
    // (no hint: the cards that can be clicked are lit)
  }
  if (discardActs.length) {                                                         // discards: pick the cards in the hand, then confirm
    const p = discardActs[0].player, need = (discardActs[0].args.cards || []).length;
    const picked = marked(p + ':hand', st.players[p].hand).sort();
    const match = discardActs.filter((a) => [...a.args.cards].sort().join() === picked.join());
    ownBar(p, 'must select ' + need + ' card' + (need === 1 ? '' : 's') + ' in the hand to discard (' + picked.length + '/' + need + ')');
    for (const a of match) bar.append(btn(a, match.length === 1 ? 'Confirm' : a.text, true));
    if (!match.length) { const b = el('button', 'forkmove forkconfirm', 'Confirm'); b.type = 'button'; b.disabled = true; bar.append(b); }
  }
  if (cardEff.length) {                                                             // up to X cards of the hand, then confirm or pass
    const p = cardEff[0].player, idx = cardEff[0].args.index, max = Math.max(...cardEff.map((a) => a.args.cards.length));
    const eff = ((cur.options && cur.options.effects) || []).find((e) => e.index === idx)
      || ((((cur.engine_state || {}).prompt || {}).args || {}).pending || [])[idx] || {};          // (the other player's effect, e.g. their hand limit at a break: not among the options of the seat the step is shown for)
    const fromDisplay = eff.kind === 'shark';                                         // (Shark Attack: the animals are chosen on the display, and only this prompt is left)
    const picked = (fromDisplay ? marked('display', st.display).filter(Boolean) : marked(p + ':hand', st.players[p].hand)).sort();
    const match = cardEff.find((a) => a.args.index === idx && [...a.args.cards].sort().join() === picked.join());
    if (eff.kind === 'break_discard') {                                               // the hand limit at a break: only this prompt
      bar.replaceChildren();
      const whoB = el('span', 'who', seatName(p));
      whoB.style.color = seatText(p);
      bar.append(whoB, el('b', '', ' must choose cards to discard during the break (' + picked.length + '/' + max + ')'));
      S.forkSolo = true;
    } else if (fromDisplay) {
      bar.replaceChildren();
      const whoS = el('span', 'who', seatName(p));
      whoS.style.color = seatText(p);
      bar.append(whoS, el('b', '', ' must choose up to ' + max + ' animal' + (max === 1 ? '' : 's') + ' from display to eat (' + picked.length + '/' + max + ')'));
      S.forkSolo = true;                                                          // (only this choice: no generic Pass or other moves beside it)
    } else {                                                                          // Sunbathing / Glide: only this prompt is left, the other effects wait
      bar.replaceChildren();
      const whoC = el('span', 'who', seatName(p));
      whoC.style.color = seatText(p);
      bar.append(whoC, el('b', '', ' must choose up to ' + max + ' card' + (max === 1 ? '' : 's') + (eff.kind === 'sell' ? ' to sunbathe' : eff.kind === 'glide' ? ' to glide' : '') + ' (' + picked.length + '/' + max + ')'));
      S.forkSolo = true;                                                          // (only this choice: its own Pass, no generic Pass of another effect beside it; owner 2026-12-10)
    }
    const ok = match ? btn(match, 'Confirm', true) : el('button', 'forkmove forkconfirm', 'Confirm');
    ok.type = 'button'; ok.disabled = !match || S.forkBusy;
    bar.append(ok);
    if (CARD_PICKS.has(eff.kind)) {                                                   // (Cancel goes back to the effects, the choice closes)
      const cancel = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      cancel.type = 'button';
      cancel.onclick = () => { if (!cardPicked()) S.pickOpen = null; for (const m of [...cardMarks]) if (/:hand#|^display#/.test(m)) cardMarks.delete(m); render(); };          // (cards selected: Cancel only unselects them, the choice stays open; nothing selected: it closes)
      bar.append(cancel);
    }
    for (const a of acts.filter((x) => x.kind === 'skip_effect' && x.args.index === idx)) { S.forkClaimed.add(a); bar.append(btn(a, 'Pass', false)); }
  }
  for (const grp of pickGroups) {
    const eff = ((cur.options && cur.options.effects) || []).find((e) => e.index === grp.idx) || {};
    const picked = [...marked(grp.p + ':hand', st.players[grp.p].hand), ...marked('display', st.display).filter(Boolean)].filter((k) => grp.list.some((a) => pickCardOf(a) === k));
    const mine = picked.length ? grp.list.filter((a) => pickCardOf(a) === picked[0]) : [];
    if (eff.kind === 'digging' || eff.kind === 'mark' || eff.kind === 'pouch' || eff.kind === 'store') { bar.replaceChildren(); S.forkSolo = true; }         // (the Digging / Pouch / Store button was clicked / a Mark is to be resolved: only its prompt is left)
    const gated = eff.kind === 'digging' || eff.kind === 'mark' || eff.kind === 'pouch' || eff.kind === 'store';
    if (picked.length && !gated) { const badge = bar.querySelector('.acbadge'); bar.replaceChildren(); if (badge) bar.append(badge); S.forkSolo = true; }          // (a card is selected: only its prompt and its confirm)
    const who3 = el('span', 'who', seatName(grp.p));
    who3.style.color = seatText(grp.p);
    const yours = seatName(grp.p) === 'You';
    const must = acts.some((x) => x.kind === 'skip_effect' && x.args.index === grp.idx) ? ' may' : ' must';          // (a Pass / Skip is offered: the choice can be passed)
    const inHand = grp.list.some((a) => st.players[grp.p].hand.includes(pickCardOf(a))), onDisplay = grp.list.some((a) => st.display.includes(pickCardOf(a)));
    const kind = eff.kind || ((cur.options && cur.options.pending) || [])[grp.idx];          // (the other player's choice in this turn, a Pilfering: the summary lists only the turn player's effects, `pending` names them all)
    const promptText = kind === 'mark' ? must + ' select an animal of the display to mark, then confirm'
      : kind === 'pouch' ? must + ' choose a card from ' + (yours ? 'your' : 'their') + ' hand to pouch'
      : kind === 'store' ? must + ' choose a card from ' + (yours ? 'your' : 'their') + ' hand to store'
      : kind === 'digging' ? must + (grp.list.some((a) => a.args.rescue) ? ' discard or rescue' : ' discard') + ' a card from ' + [inHand ? (yours ? 'your' : 'their') + ' hand' : '', onDisplay ? 'the display' : ''].filter(Boolean).join(' or ')
      : must + ' select a card ' + [inHand ? 'from ' + (yours ? 'your' : 'the') + ' hand' : '', onDisplay ? 'on the display' : ''].filter(Boolean).join(' or ');          // (only where a card can be chosen)
    const promptB = el('b', '', promptText + (picked.length ? ': ' + cardName(picked[0]) : ''));
    const baseWho = bar.querySelector(':scope > span.who');
    if (baseWho && baseWho.textContent === seatName(grp.p)) {                                                                  // (nothing selected yet: this prompt takes the place of the general one, the other effects' buttons stay)
      const nb = baseWho.nextElementSibling;
      if (nb && nb.tagName === 'B') nb.remove();
      baseWho.replaceWith(who3, promptB);
    } else bar.append(who3, promptB);
    const confirmWith = (a, label) => {
      const ok = a ? btn(a, label, true) : el('button', 'forkmove forkconfirm', label);
      ok.type = 'button'; ok.disabled = !a || S.forkBusy;
      return ok;
    };
    if (!(eff.kind === 'store' && !picked.length)) bar.append(confirmWith(mine.find((a) => !a.args.rescue), 'Confirm'));          // (Store: no Confirm before a card is selected)
    if (grp.list.some((a) => a.args.rescue)) bar.append(confirmWith(mine.find((a) => a.args.rescue), "Confirm and use map 10's effect"));
    if (picked.length && !gated) bar.append(cancelSel());
    if (eff.kind === 'pouch' || (eff.kind === 'store' && picked.length)) {                                // (Pouch / Store: Cancel goes back to the effects, the card choice closes; Store: only once a card is selected, Undo does the rest)
      const cancel = el('button', 'forkmove passbtn skipcancel', 'Cancel');
      cancel.type = 'button';
      cancel.onclick = () => { if (!cardPicked()) { S.pickOpen = null; S.bpick = null; } for (const m of [...cardMarks]) if (/:hand#|^display#/.test(m)) cardMarks.delete(m); render(); };          // (a card selected: Cancel only unselects it)
      bar.append(cancel);
    }
    for (const a of acts.filter((x) => x.kind === 'skip_effect' && x.args.index === grp.idx)) { S.forkClaimed.add(a); bar.append(btn(a, 'Pass', false)); }
  }
  for (const [n0, seat0] of [...new Set(initActs.map((a) => a.player))].entries()) {                 // the initial discard: pick the cards to keep in the hand, then confirm
    const mine = initActs.filter((a) => a.player === seat0);
    const offer = new Set(mine.flatMap((a) => a.args.cards));
    const hand0 = st.players[seat0].hand.filter((k) => offer.has(k));
    const keep = hand0.length - mine[0].args.cards.length;
    const picked = marked(seat0 + ':hand', st.players[seat0].hand).filter((k) => offer.has(k));
    const drop = hand0.filter((k) => !picked.includes(k)).sort().join();
    const match = picked.length === keep ? mine.find((a) => [...a.args.cards].sort().join() === drop) : null;
    const who1 = el('span', 'who', seatName(seat0));
    who1.style.color = seatText(seat0);
    const ok = match ? btn(match, 'Confirm', true) : el('button', 'forkmove forkconfirm', 'Confirm');
    ok.type = 'button'; ok.disabled = !match || S.forkBusy;
    const grp0 = el('span', 'initgrp');                                               // (one group per player; owner 2026-12-13: a dotted line between the two groups)
    grp0.append(who1, el('b', '', ' must choose ' + keep + ' card' + (keep === 1 ? '' : 's') + ' to keep (' + picked.length + '/' + keep + ')'), ok);
    if (n0) bar.append(el('span', 'initsep'));
    bar.append(grp0);
  }
  let committed = false;
  if (S.forkMenu) {                                                                   // the choices of a button with several moves: they own the bar ("must choose ..."), Cancel goes back
    const lbl = S.forkMenu.label || '';
    const speciesMenu = S.forkMenu.acts.every((a) => a.kind === 'choose_effect' && a.args.category);          // a free "any science" university (notepad / conservation / reputation 16 / map placement bonus): the species, as in the Association action (owner 2026-12-17; was six "Take Tile" buttons)
    const boostOf = S.forkMenu.acts.every((a) => a.kind === 'choose_effect' && typeof a.args.slot === 'number' && effKinds.get(a.args.index) === 'boost') ? (((cur.options && cur.options.effects) || []).find((e) => e.index === S.forkMenu.acts[0].args.index) || {}).type : null;          // (Boost: the slots the named action card can go to)
    ownBar(S.forkMenu.acts[0].player, boostOf ? 'may place ' + boostOf[0].toUpperCase() + boostOf.slice(1) + ' in slot ' + S.forkMenu.acts.map((a) => a.args.slot).join(' or ') : speciesMenu ? 'must choose a university' : /^[a-z]/.test(lbl) ? 'must choose ' + lbl : 'must choose' + (lbl ? ': ' + lbl : ''));
    const row = el('span', 'forkmenu');
    const tradeOf = S.forkMenu.acts.filter((a) => a.kind === 'choose_effect' && a.args.trade);
    if (tradeOf.length) {                                                             // a Trade ability: the two trades with their icons, the one that cannot be afforded greyed out
      const icon = ([k, n]) => amountIcon(k, n) || document.createTextNode(n + ' ' + k);
      for (const [which, give, get] of [['money', ['xtoken', 1], ['money', 5]], ['xtoken', ['money', 5], ['xtoken', 1]]]) {
        const a = tradeOf.find((x) => x.args.trade === which);
        const b = el('button', 'forkmove');
        b.type = 'button'; b.disabled = !a || S.forkBusy;
        b.style.setProperty('--pc', seatColor(seat));
        b.append(icon(give), tradeArrow(), icon(get));
        b.setAttribute('aria-label', 'Trade ' + give[1] + ' ' + give[0] + ' for ' + get[1] + ' ' + get[0]);
        if (a) b.onclick = () => playFork(a);
        row.append(b);
      }
    } else if (speciesMenu) {
      row.style.display = 'contents';                                                 // (the species buttons sit in the bar like the Association's, action-bar.js `associationBar`)
      for (const a of S.forkMenu.acts) {
        const b = el('span', 'abtn deckbtn tilebtn specbtn');
        const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(ICON_IDS['fac-science-' + a.args.category] || ICON_IDS['bonus:Fac']); i.alt = a.args.category; i.height = 44;
        b.append(i);
        b.classList.add('choosable');
        b.onclick = () => { if (!S.forkBusy) playFork(a); };
        row.append(b);
      }
    } else for (const a of S.forkMenu.acts) row.append(btn(a, boostOf ? 'Slot ' + a.args.slot : a.text, false));
    bar.append(row);
    const back = el('button', 'forkmove passbtn skipcancel', 'Cancel');
    back.type = 'button';
    back.onclick = () => { S.forkMenu = null; render(); };
    if (S.forkMenu.acts.every((a) => a.kind === 'choose_effect')) {                   // the player committed to this effect: its choices and its Skip, nothing else
      bar.querySelectorAll('.abtn:not(.specbtn)').forEach((n) => n.remove());          // (not the species buttons of a free university, drawn above)
      for (const a of acts.filter((x) => x.kind === 'skip_effect' && x.args.index === S.forkMenu.acts[0].args.index)) { S.forkClaimed.add(a); bar.append(btn(a, 'Pass', false)); }
      committed = true;
    }
    bar.append(back);
  }
  // Passing an effect is never listed with the engine's sentence ("Skip: Build", "Skip: <effect>"): owner 2026-12-09, every gameplay mode. An effect is passed with the Pass of
  // its own view or menu, or (owner 2026-12-10) with ONE Pass once every effect left is optional: it passes all of them (action-bar.js `passAllOptional`, one Undo). While a
  // mandatory effect waits there is no Pass. An effect that can do nothing has no button and no Pass: passed by itself (`deadSkip`). A building effect whose piece is being placed
  // (Posturing ...) keeps the Pass of the placement, which passes that building only.
  const deadIdx = new Set((((cur.options && cur.options.effects) || [])).filter(deadEffect).map((e) => e.index));
  const placingIdx = S.placement ? (((cur.options && cur.options.effects) || []).find((e) => e.kind === 'build' && e.type === S.placement.type) || {}).index : undefined;
  const placePass = S.placement && !committed && !S.forkSolo ? acts.find((a) => a.kind === 'skip_effect' && a.args.index === placingIdx && !S.forkClaimed.has(a)) : null;
  const passAll = !S.placement && !committed && !S.forkSolo && optionalOnly(cur.options);
  for (const a of acts) if (a.kind === 'skip_effect') S.forkClaimed.add(a);
  const passes = placePass ? [placePass] : [];
  const extraSkips = acts.filter((a) => (a.kind === 'skip_extra' || a.kind === 'skip_snap') && !S.forkClaimed.has(a) && !committed && !S.forkSolo);          // (declining a second action, Action: X, or the second snap of Snap Cards: the grey Pass, owner 2026-12-10)
  for (const a of extraSkips) S.forkClaimed.add(a);
  // The end of a level II action (finish_animals / finish_build / finish_sponsors / finish_association) is the grey Pass, as on BGA; never a "Finish ..." button (owner 2026-12-10).
  const finishes = acts.filter((a) => FINISH_KINDS.has(a.kind) && !S.forkClaimed.has(a) && !committed && !S.forkSolo);
  for (const a of finishes) S.forkClaimed.add(a);
  for (const a of acts) if (a.kind === 'choose_effect' && autoEffectAct(a, cur.options)) S.forkClaimed.add(a);          // (a bonus that is played by itself, action-bar.js `isAutoBonus`: never a leftover button; owner 2026-12-11)
  const rest = acts.filter((a) => a.kind !== 'skip_effect' && !S.forkClaimed.has(a) && !committed && !S.forkSolo);                           // the moves that no control of the bar stands for
  if (rest.length) {
    const holder = rest.length > 10 ? el('details', 'forkmore') : el('span', 'forkmore');
    if (rest.length > 10) holder.append(el('summary', '', 'More moves (' + rest.length + ')'));
    const reefTake = !!(cur.options && cur.options.take && cur.options.take.reef) && !!ICON_IDS.reef;          // (the card to take comes from a Reef Dweller effect: its deck button carries the coral icon)
    for (const a of rest) holder.append(((b) => { if (reefTake && a.kind === 'take_cards' && a.args.mode === 'deck') { const ri = el('img', 'icon'); ri.src = iconUrl(ICON_IDS.reef); ri.alt = 'Reef'; ri.height = 26; b.prepend(ri, ': '); } if (a.kind === 'go_extra') { const di = el('img', 'icon'); di.decoding = 'sync'; di.src = iconUrl(ICON_IDS['bonus:Determination']); di.alt = ''; di.height = 28; b.replaceChildren(di, el('b', '', 'Determination')); } const lead = a.kind === 'self_clever' ? ['bonus:Determination', 'Take another action'] : a.kind === 'take_instead' ? ['bonus:take-in-range-or-deck', 'Draw instead of donating'] : null; if (lead) { const li = el('img', 'icon'); li.decoding = 'sync'; li.src = iconUrl(ICON_IDS[lead[0]]); li.alt = ''; li.height = 28; b.replaceChildren(li, el('b', '', lead[1])); } if (a.kind === 'donate') { const dn = el('img', 'icon donateicon'); dn.decoding = 'sync'; dn.src = '/icons/donation.webp'; dn.alt = ''; dn.height = 30; b.replaceChildren(dn, el('b', '', 'Donation')); } return b; })(btn(a, (new Set(rest.map((x) => x.player)).size > 1 ? S.replay.players[a.player].name + ': ' : '') + (a.kind === 'skip_effect' && effKinds.get(a.args.index) === 'mark' ? 'Pass: no animal can be marked' : a.kind === 'skip_extra' ? 'Pass' : a.text), false)));          // (Hypnosis: the button that gives the extra action up)
    bar.append(holder);
  }
  for (const a of passes) bar.append(btn(a, 'Pass', false));
  const heldDead = !S.placement && !committed && !S.forkSolo ? heldDeadSkip(cur.options) : null;          // (taken back onto effects that can do nothing: their Pass, never an empty bar, action-bar.js `heldDeadSkip`)
  if (heldDead && !passAll) bar.append(btn(heldDead, 'Pass', false));
  if (passAll) { const pa = el('button', 'forkmove passbtn', 'Pass'); pa.type = 'button'; pa.disabled = S.forkBusy; pa.onclick = () => { if (!S.forkBusy) passAllOptional(); }; bar.append(pa); }
  for (const a of extraSkips) bar.append(btn(a, 'Pass', false));
  for (const a of finishes) bar.append(btn(a, 'Pass', false));
  if (!committed && !S.forkSolo) {                                                // the notepad tokens (Marketing, Extra Shift): one button each, the tile and its name
    const live = acts.filter((x) => x.kind === 'use_token');          // (the engine offers a token only to the player who may use it now: the turn's player, up to its Confirm, `bonuses._token_window`)
    const free = cur.options && cur.options.free;                                 // (the tokens the player owns, shown on their turn even when not usable now: paled out, engine/game.py `free_buttons`)
    const toks = (free ? free.filter((f) => f.kind === 'token').map((f) => live.find((a) => a.args.token === f.token) || { off: true, args: { token: f.token } }) : live)
      .sort((x, y) => BONUS_TOKEN_TYPES.indexOf(x.args.token) - BONUS_TOKEN_TYPES.indexOf(y.args.token));          // (the order of the player box's tokens, left to right: side-panel.js)
    const pill = bar.parentElement;
    if (pill) {
      for (const a of toks) {                                                      // icon-only buttons in the right dock, left of the map's own button (Harbor's sale / Unstore / T1's discard are appended after them)
        const TOK = { 'bonus-sponsor-gray': ['r6c5', 'Marketing'], 'bonus-extra-shift': ['r5c15', 'Extra Shift'] }[a.args.token];
        if (a.off) {                                                               // paled out: the same button, disabled (`.forkmove:disabled`, like a paled Confirm)
          const b = el('button', 'forkmove sellbtn tokenbtn'); b.type = 'button'; b.disabled = true;
          b.setAttribute('aria-label', TOK ? TOK[1] : a.args.token); b.title = TOK ? TOK[1] : a.args.token;
          if (TOK) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(TOK[0]); i.alt = ''; i.height = 30; b.append(i); }
          rightDock(pill).append(b);
          continue;
        }
        const b = btn(a, '', false);
        b.addEventListener('click', () => { if (!S.forkBusy) S.tokenUsed = { step: S.step + 1, token: a.args.token }; }, true);          // (the step that comes back: see `tokenMove`, for the steps that do not carry their move)
        b.className = 'forkmove sellbtn tokenbtn';
        b.replaceChildren();
        b.setAttribute('aria-label', TOK ? TOK[1] : a.text); b.title = TOK ? TOK[1] : a.text;
        if (TOK) { const i = el('img', 'icon'); i.decoding = 'sync'; i.src = iconUrl(TOK[0]); i.alt = ''; i.height = 30; b.append(i); } else b.append(a.text);
        rightDock(pill).append(b);
      }
      if (toks.length) sizeDock(bar, pill);
    }
  }
  if (speciesChoiceOpen()) { /* the species of a blank university: only the species and Cancel, no Undo / Restart (up to six species, longer names: owner 2026-12-10) */ }
  else if ((PLAY || SANDBOX) && !incomeBarOn(cur.options)) playTurnButtons(bar, acts);          // (the break's income bar draws its own Undo / Restart, only in a take's menu)
  else if (!(PLAY || SANDBOX)) forkTurnButtons(bar, st, acts);       // Undo / Restart at every step of a turn, and the Confirm while the turn waits for it
  const freeOff = (kind) => !committed && !S.forkSolo && cur.options && (cur.options.free || []).some((f) => f.kind === kind && !f.on) ? cur.options.seat : null;          // (shown but not usable now: paled out)
  if (!S.placement) {
    if (harborActs.length) sellButton(bar, harborActs[0].player);
    else if (freeOff('harbor') !== null) sellButton(bar, freeOff('harbor'), true);
    if (unstoreActs.length) unstoreButton(bar, unstoreSeat);
    else if (freeOff('unstore') !== null) unstoreButton(bar, freeOff('unstore'), true);
    if (t1Acts.length && !committed) t1Button(bar);
    else if (freeOff('t1') !== null) t1Button(bar, true);
  }
  if (!acts.length) bar.append(el('span', 'forkerror', 'The engine offers no move in this position (a rule that is not complete yet). Go back a step and play something else.'));
  if (S.forkError) bar.append(el('span', 'forkerror', S.forkError));
}

// Commercial Harbor (maps 4 / 4a), as on BGA: one "Sell 1 card for 3" button at the right end of the move bar (the prompt stays centred in the room left of it,
// `.hassell` + `--sellw`, parkposter.css) while the player can sell. A click opens the sale: "Map 4 effect: X can sell 1 card for 3", a card of the hand is picked,
// then Confirm Sell (BGA's yellow) or Cancel (the card is unselected). Undo leaves the sale (on BGA opening it is a step that Undo takes back); Restart as always.
// The buttons beside the move bar that are always there (the notepad tokens, then the map's own button) sit in one dock at the right end; the bar keeps the room (`--sellw`) so its text stays centred in the rest.
function rightDock(pill) {
  let d = pill.querySelector(':scope > .rightdock');
  if (!d) { d = el('div', 'rightdock'); pill.append(d); }
  return d;
}
function sizeDock(bar, pill) {
  bar.classList.add('hassell');
  const d = rightDock(pill), set = () => bar.style.setProperty('--sellw', (d.offsetWidth + 16) + 'px');
  set();
  if (!d.sizeWatch && window.ResizeObserver) { d.sizeWatch = new ResizeObserver(set); d.sizeWatch.observe(d); }          // (the dock's real width: its icons may not be loaded yet when it is first measured; the dock is made again with every bar)
}
export function sellButton(bar, seat, off = false) {
  const pill = bar.parentElement;
  if (!pill) return;
  const b = el('button', 'forkmove sellbtn');
  b.type = 'button'; b.disabled = S.forkBusy || off;                         // (`off`: no card in the hand to sell, paled out)
  const sun = el('span', 'sunicon'), si = el('img', 'icon');                // BGA's Sunbathing icon with a 1 inside it : 3 money (icons instead of "Sell 1 card for 3": the move bar keeps its room)
  si.decoding = 'sync'; si.src = iconUrl('r7c12'); si.alt = ''; si.height = 28;
  sun.append(si, el('span', 'sunone', '1'));
  b.setAttribute('aria-label', 'Sell 1 card for 3 money');
  b.append(sun, el('b', 'sellcolon', ':'), labelNode('3 money'));
  b.onclick = () => { if (S.forkBusy) return; S.harborMode = seat; cardMarks.clear(); S.forkDockStep = -1; refreshBar(); renderDock(curState()); };
  rightDock(pill).append(b);
  sizeDock(bar, pill);
}
// Map T1 (owner 2026-12-08): "Discard a card: +1 strength" is ONE button in the right dock (the trash can, a colon, the strength box with +1), shown while the action card is chosen
// once the ability is unlocked and not used this turn; paled out (`off`) with no card in the hand. A click opens BGA's view (`S.t1Mode`, `t1Bar`: the hand card to discard, Confirm /
// Cancel / Undo / Restart); Confirm plays the engine's `t1_discard`, after which it is not offered any more (the button is gone).
export function t1Button(bar, off = false) {
  const pill = bar.parentElement;
  if (!pill) return;
  const b = el('button', 'forkmove sellbtn t1btn');
  b.type = 'button'; b.disabled = S.forkBusy || off;
  const img = el('img', 'icon t1can'); img.decoding = 'sync'; img.src = iconUrl('discard'); img.alt = '';
  const st = el('span', 't1str'), si = el('img', 'icon'); si.decoding = 'sync'; si.src = iconUrl('r5c5'); si.alt = '';
  st.append(si, el('b', '', '+1'));
  b.setAttribute('aria-label', 'Discard a card for +1 strength');
  b.append(img, el('b', 'sellcolon', ':'), st);
  b.onclick = () => { if (S.forkBusy || off) return; S.t1Mode = true; cardMarks.clear(); S.forkDockStep = -1; refreshBar(); renderDock(curState()); };
  rightDock(pill).append(b);
  sizeDock(bar, pill);
}
// Map 11 (Caves), as on BGA: one icon button at the right end of the move bar (the store icon with the arrow pointing away from the notepad) while the player has stored
// cards to take back. A click opens the unstore view (the stored tab of the hand): any number of cards is picked (the seal of Sunbathing with the unstore icon), then Confirm
// (all the picked cards in one `unstore` move, as BGA makes it; owner 2026-12-10) or Cancel (the picks are cleared). Undo closes the view; Restart as always.
// whose stored cards the one unstore button opens. A viewer bound to a seat (live play: only that seat's actions arrive; a fork / sandbox seen from one player, `pov`) gets only
// that seat's, never the other one's (its cards are hidden there); seeing all: the seat whose prompt it is, else the seat that can unstore (a Pilfering of the other player).
function unstoreSeatOf(acts, st) {
  const seats = [...new Set(acts.filter((a) => a.kind === 'unstore').map((a) => a.player))];
  if (!seats.length) return null;
  if (PLAY) return seats.length === 1 ? seats[0] : null;
  if (S.pov !== null) return seats.includes(S.pov) ? S.pov : null;
  const pr = st && st.prompt ? st.prompt.player : null;
  return seats.includes(pr) ? pr : seats.includes(st && st.active_player) ? st.active_player : seats[0];
}
export function unstoreButton(bar, seat, off = false) {
  const pill = bar.parentElement;
  if (!pill) return;
  const b = el('button', 'forkmove sellbtn unstorebtn');
  b.type = 'button'; b.disabled = S.forkBusy || off;                         // (`off`: the store is empty, paled out)
  const img = el('img', 'icon'); img.decoding = 'sync'; img.src = iconUrl('unstore'); img.alt = ''; img.height = 30;
  b.setAttribute('aria-label', 'Unstore a card');
  b.append(img);
  b.onclick = () => { if (S.forkBusy) return; S.unstoreMode = seat; cardMarks.clear(); S.forkDockStep = -1; refreshBar(); renderDock(curState()); };
  rightDock(pill).append(b);
  sizeDock(bar, pill);
}
export function unstoreBar(bar, seat, turnBtns) {
  const st = curState();
  bar.replaceChildren();
  const who = el('span', 'who', seatName(seat));
  who.style.color = seatText(seat);
  bar.append(who, el('b', '', ' must choose stored cards to put back into the hand'));
  const picked = orderedKeys(seat + ':stored', st.players[seat].stored || []).filter((k, i) => cardMarks.has(seat + ':stored#' + i));
  if (picked.length) {
    const ok = el('button', 'turnbtn confirm', 'Confirm');
    ok.type = 'button'; ok.disabled = S.forkBusy;
    ok.onclick = async () => {
      if (S.forkBusy) return;
      S.unstoreMode = null;
      if (picked.length === 1) { const a = forkActs((x) => x.kind === 'unstore' && x.player === seat && x.args.card === picked[0])[0]; if (a) playFork(a); }
      else playFork({ player: seat, kind: 'unstore', args: { cards: picked } });          // (several cards: one move, as BGA makes it; engine game.py `unstore`, replay/fork.py `is_legal`)
    };
    const cancel = el('button', 'forkmove passbtn skipcancel', 'Cancel');
    cancel.type = 'button';
    cancel.onclick = () => { cardMarks.clear(); refreshBar(); renderDock(curState()); };
    bar.append(ok, cancel);
  }
  turnBtns();
  const undo = el('button', 'turnbtn undo', 'Undo');                                  // (Undo closes the view: nothing was played yet)
  undo.type = 'button';
  undo.onclick = () => { S.unstoreMode = null; cardMarks.clear(); render(); };
  const old = bar.querySelector('.turnbtn.undo');
  if (old) old.replaceWith(undo);
  else { const r = bar.querySelector('.turnbtn.restart'); if (r) r.before(undo); else bar.append(undo); }
  if (!bar.querySelector('.turnbtn.restart')) {
    const restart = el('button', 'turnbtn restart', 'Restart');
    restart.type = 'button';
    restart.onclick = () => { S.unstoreMode = null; cardMarks.clear(); render(); };
    bar.append(restart);
  }
  if (S.forkDockStep !== S.step) {                                                   // (the player's stored cards open)
    S.forkDockStep = S.step;
    if (S.dockSel.seat !== seat || S.dockSel.kind !== 'stored' || S.dockHidden) { S.dockSel = { seat, kind: 'stored' }; S.dockHidden = false; renderDock(curState()); }
  }
}
export function t1Bar(bar, seat, mine, turnBtns) {
  const st = curState();
  bar.replaceChildren();
  bar.append(el('b', '', 'Map T1 effect: Choose a card to discard to gain +1'));
  const hand = st.players[seat].hand;
  const picked = orderedKeys(seat + ':hand', hand).filter((k, i) => cardMarks.has(seat + ':hand#' + i)).find((k) => mine.some((a) => a.args.card === k));
  if (picked) {
    const a = mine.find((x) => x.args.card === picked);
    const ok = el('button', 'forkmove forkconfirm', 'Confirm');          // (a regular Confirm, owner 2026-12-08; was BGA's yellow `sellconfirm`)
    ok.type = 'button'; ok.disabled = S.forkBusy;
    ok.onclick = () => { if (S.forkBusy) return; S.keepSpend = S.forkSpend; playFork(a); };          // (the view stays, with Confirm greyed out, until the discard step arrives: playback.js closes it on the step change)
    const cancel = el('button', 'forkmove passbtn skipcancel', 'Cancel');              // (Cancel only takes the card selection back)
    cancel.type = 'button';
    cancel.onclick = () => { cardMarks.clear(); refreshBar(); renderDock(curState()); };
    bar.append(ok, cancel);
  }
  turnBtns();
  const close = () => { S.t1Mode = false; cardMarks.clear(); render(); };               // (the view is not a step of the game: Undo goes back to the step before the +1 button, nothing was played)
  const undo = el('button', 'turnbtn undo', 'Undo');
  undo.type = 'button';
  undo.onclick = close;
  const old = bar.querySelector('.turnbtn.undo');
  if (old) old.replaceWith(undo);
  else { const r = bar.querySelector('.turnbtn.restart'); if (r) r.before(undo); else bar.append(undo); }
  if (!bar.querySelector('.turnbtn.restart')) {                                      // (this step is the start of the turn: nothing to restart but the view itself)
    const restart = el('button', 'turnbtn restart', 'Restart');
    restart.type = 'button';
    restart.onclick = close;
    bar.append(restart);
  }
  if (S.forkDockStep !== S.step) {                                                   // (the player's hand opens, the cards that can be discarded lit)
    S.forkDockStep = S.step;
    if (S.dockSel.seat !== seat || S.dockSel.kind !== 'hand' || S.dockHidden) { S.dockSel = { seat, kind: 'hand' }; S.dockHidden = false; renderDock(curState()); }
  }
}

export function harborBar(bar, seat, mine, turnBtns) {
  const st = curState();
  bar.replaceChildren();
  const who = el('span', 'who', seatName(seat));
  who.style.color = seatText(seat);
  const q = el('span', 'harborq');
  q.append(el('b', '', 'Map 4 effect: '), who, el('b', '', ' can sell 1 card for '), labelNode('3 money'));
  bar.append(q);
  const hand = st.players[seat].hand;
  const picked = orderedKeys(seat + ':hand', hand).filter((k, i) => cardMarks.has(seat + ':hand#' + i)).find((k) => mine.some((a) => a.args.card === k));
  if (picked) {
    const a = mine.find((x) => x.args.card === picked);
    const ok = el('button', 'forkmove forkconfirm', 'Confirm');          // (a regular Confirm, owner 2026-12-08; was BGA's yellow "Confirm Sell")
    ok.type = 'button'; ok.disabled = S.forkBusy;
    ok.onclick = () => { if (S.forkBusy) return; playFork(a); };          // (the sale stays open until the step arrives, playback.js: closing it here showed the action cards again, with the seal still on the card, while the move was pending)
    const cancel = el('button', 'forkmove passbtn skipcancel', 'Cancel');
    cancel.type = 'button';
    cancel.onclick = () => { cardMarks.clear(); refreshBar(); renderDock(curState()); };
    bar.append(ok, cancel);
  }
  turnBtns();
  const undo = el('button', 'turnbtn undo', 'Undo');                                  // (Undo closes the sale: nothing was played yet)
  undo.type = 'button';
  undo.onclick = () => { S.harborMode = null; cardMarks.clear(); render(); };
  const old = bar.querySelector('.turnbtn.undo');
  if (old) old.replaceWith(undo);
  else { const r = bar.querySelector('.turnbtn.restart'); if (r) r.before(undo); else bar.append(undo); }
  if (!bar.querySelector('.turnbtn.restart')) {                                      // (BGA has Undo last step and Restart turn in the sale: at the start of a turn there is nothing to restart but the sale itself)
    const restart = el('button', 'turnbtn restart', 'Restart');
    restart.type = 'button';
    restart.onclick = () => { S.harborMode = null; cardMarks.clear(); render(); };
    bar.append(restart);
  }
  if (S.forkDockStep !== S.step) {                                                   // (the player's hand opens, the cards that can be sold lit)
    S.forkDockStep = S.step;
    if (S.dockSel.seat !== seat || S.dockSel.kind !== 'hand' || S.dockHidden) { S.dockSel = { seat, kind: 'hand' }; S.dockHidden = false; renderDock(curState()); }
  }
}

// The choice of Cut Down / Enlarge / Reposition / Move in / Archaeologist, opened by the effect's button: only this prompt is left. The enclosures are clicked on the zoo map (board.js
// draws the clickable ones, what is selected and the preview of the result), then Confirm; Cancel closes it again.
function bpickBar(bar, bp, cur, acts) {
  const p0 = bp.seat, st = cur.state, effs = (cur.options && cur.options.effects) || [], eff = effs.find((e) => e.index === bp.index) || {};
  const key = (b) => b.join(',');
  const skip = acts.find((a) => a.kind === 'skip_effect' && a.args.index === bp.index);
  bar.replaceChildren();
  const who = el('span', 'who', seatName(p0));
  who.style.color = seatText(p0);
  const confirm = (act, label) => {
    const ok = el('button', 'forkmove forkconfirm', label || 'Confirm');
    ok.type = 'button'; ok.disabled = !act || S.forkBusy;
    ok.onclick = () => { if (act && !S.forkBusy) playFork(act); };
    return ok;
  };
  const custom = (enabled, label, fn) => { const b = el('button', 'forkmove forkconfirm', label); b.type = 'button'; b.disabled = !enabled || S.forkBusy; b.onclick = () => { if (!S.forkBusy) fn(); }; return b; };
  const cancel = el('button', 'forkmove passbtn skipcancel', 'Cancel');
  cancel.type = 'button'; cancel.onclick = () => { S.bpick = null; render(); };
  const choice = (label, onclick, on) => { const b = el('button', 'forkmove forkchoice' + (on ? ' on' : ''), label); b.type = 'button'; b.disabled = S.forkBusy; b.style.setProperty('--pc', seatColor(p0)); b.onclick = onclick; return b; };
  let prompt = '', promptIcon = null, extra = [], ok = null;
  if (bp.kind === 'cut_down') {
    const sel = bp.sel[0], cut = (eff.cuts || []).find((c) => key(c.building) === sel), act = sel ? bp.acts.find((a) => a.args.building && key(a.args.building) === sel) : null;
    prompt = ' must choose an empty enclosure to cut down' + (cut ? ': size ' + cut.type.replace('size-', '') + ', you gain ' + cut.money + ' money' : '');
    ok = confirm(act, 'Cut down');
  } else if (bp.kind === 'enlarge') {
    const sel = bp.sel[0], opts = sel ? bp.acts.filter((a) => a.args.building && key(a.args.building) === sel) : [], n = opts.length, i = n ? bp.opt % n : 0;
    prompt = sel ? (n > 1 ? ' must choose the shape of the enlarged enclosure' : ' must confirm the enlarged enclosure') : ' must choose an enclosure to enlarge';
    if (n > 1) extra = [choice('‹ Previous shape', () => { S.bpick.opt = (i + n - 1) % n; render(); }), choice('Next shape ›', () => { S.bpick.opt = (i + 1) % n; render(); })];
    ok = confirm(opts[i] || null, 'Enlarge');
  } else if (bp.kind === 'reposition') {
    const act = bp.sel.length ? bp.acts.find((a) => a.args.remove && a.args.remove.map(key).sort().join('|') === bp.sel.slice().sort().join('|')) : null;
    prompt = ' must choose up to 3 buildings to pick up (' + bp.sel.length + '/3)';
    ok = confirm(act, 'Pick up');
  } else if (bp.kind === 'move_in') {                                              // the animal is clicked among the played cards (lit there), confirmed, then the enclosure it leaves is clicked on the map and confirmed
    const sel = bp.sel[0], mine = sel ? bp.acts.filter((a) => a.args.move === sel) : [], enc = bp.stage === 'enc';
    if (!enc) {
      prompt = ' must choose an animal to move in' + (sel ? ': ' + cardName(sel) : '');
      ok = custom(!!mine.length, 'Confirm', () => { S.bpick.stage = 'enc'; S.bpick.enc = mine.length === 1 ? key(mine[0].args.from) : null; render(); });
    } else {
      const at = bp.enc || (mine.length === 1 ? key(mine[0].args.from) : null), act = mine.find((a) => key(a.args.from) === at);
      prompt = ' must choose the enclosure to free up for ' + cardName(sel);
      ok = confirm(act || null, 'Confirm');
    }
  } else if (bp.kind === 'release') {                                              // like Move in: the animal among the played cards, then (when it can leave several enclosures) the enclosure to empty
    const sel = bp.sel[0], mine = sel ? bp.acts.filter((a) => a.args.release === sel) : [], sources = mine.filter((a) => a.args.building);
    if (bp.stage !== 'enc') {
      prompt = ' must choose an animal to release' + (sel ? ': ' + cardName(sel) : '');
      ok = custom(!!mine.length, 'Confirm', () => { if (sources.length > 1) { S.bpick.stage = 'enc'; S.bpick.enc = null; render(); } else playFork(mine[0]); });
    } else {
      const at = bp.enc || (sources.length === 1 ? key(sources[0].args.building) : null), act = sources.find((a) => key(a.args.building) === at);
      prompt = ' must choose the enclosure to empty for ' + cardName(sel);
      ok = confirm(act || null, 'Release');
    }
  } else if (bp.kind === 'expedition') {                                           // Marine Research Expedition: the person sponsor that goes away, named (1 conservation each)
    prompt = ' must choose a person sponsor to send away (Marine Research Expedition)';
    for (const a of bp.acts.filter((x) => x.args.send !== undefined)) {
      const b = choice(cardName(a.args.send), () => playFork(a));
      b.append(amountIcon('conservation', 1) || ' +1 conservation');
      extra.push(b);
    }
  } else if (bp.kind === 'symbiosis') {                                            // the sea animal is clicked among the played cards, then its ability (a button for each when there are several)
    const sel = bp.sel[0], mine = sel ? bp.acts.filter((a) => a.args.animal === sel) : [], abilities = [...new Set(mine.map((a) => a.args.ability))];
    if (bp.stage !== 'ability') {
      prompt = ' must choose a sea animal to copy the ability of' + (sel ? ': ' + cardName(sel) : '');
      ok = custom(!!mine.length, 'Confirm', () => { if (abilities.length === 1) playFork(mine[0]); else { S.bpick.stage = 'ability'; render(); } });
    } else {
      prompt = ' must choose the ability of ' + cardName(sel) + ' to copy';
      extra = [...abilities.map((n) => choice(n, () => playFork(mine.find((a) => a.args.ability === n))))];
    }
  } else if (bp.kind === 'extra_shift') {                                          // the zone of the association board to take a worker back from
    prompt = ' must choose a zone to take a worker back from';
    const icons = { reputation: 'bonus:reputation', 'partner zoo': 'bonus:Partner-Zoo', university: 'bonus:Fac', project: 'bonus:project-support' };
    for (const zone of [...new Set((eff.workers || []).map((w) => w.zone))]) {
      const w = eff.workers.find((x) => x.zone === zone), act = bp.acts.find((a) => a.args.worker === w.worker);
      const b = choice(zone.charAt(0).toUpperCase() + zone.slice(1), () => act && playFork(act));
      if (icons[zone] && ICON_IDS[icons[zone]]) { const i = el('img', 'icon'); i.src = iconUrl(ICON_IDS[icons[zone]]); i.alt = ''; i.height = 26; b.prepend(i); }
      extra.push(b);
    }
  } else if (bp.kind === 'waza') {
    prompt = ' must choose the animals to focus on';
    for (const [w, label, badge] of [['small', 'Small', 'ANIMAL-SIZE-2'], ['large', 'Large', 'ANIMAL-SIZE-4']]) {
      const act = bp.acts.find((a) => a.args.waza === w), b = choice(label, () => act && playFork(act));
      const i = el('img', 'icon'); i.src = '/badges/' + badge + '.webp'; i.alt = ''; i.height = 28; b.prepend(i);
      extra.push(b);
    }
  } else if (bp.kind === 'pilfer') {                                               // what the victim sees: pay 5 money or give a random card of the hand (the rules: the card is drawn at random, never chosen)
    const pay = bp.acts.find((a) => a.args.pay), nothing = bp.acts.find((a) => a.args.nothing), random = bp.acts.find((a) => a.args.give_random), start = bp.acts.find((a) => a.args.start);
    const money = Math.min(5, ((st.players[p0] || {}).money) || 0);          // (no cards and less than 5 money: all the money there is)
    prompt = start ? ' must start the Pilfering effect' : pay && random ? ' must give 5 money or a random card' : random ? ' must give a random card' : pay ? ' must give ' + money + ' money' : ' is not affected';
    if (start) extra.push(choice('Start Pilfering', () => playFork(start)));          // (live play: the player of the animal starts it, then the victim answers; owner 2026-12-21)
    if (pay) { const b = choice('Give', () => playFork(pay)); b.append(amountIcon('money', money) || money + ' money'); extra.push(b); }
    if (random) extra.push(choice('Give a random card', () => playFork(random)));          // (a game played in the page: the card is drawn at random from the hand, owner 2026-12-18)
    if (nothing) extra.push(choice('Nothing happens', () => playFork(nothing)));
  } else if (bp.kind === 'continent') {                                            // map 9: the continent marker to remove (a badge each), then the bonus it pays
    const conts = [...new Set(bp.acts.filter((a) => a.args.continent).map((a) => a.args.continent))], stage = bp.stage || (conts.length === 1 ? 'bonus' : 'continent'), c = bp.sel[0] || conts[0];
    const ico = (id, alt) => { const i = el('img', 'icon'); i.src = iconUrl(ICON_IDS[id] || id); i.alt = alt; i.height = 28; return i; };
    if (stage === 'continent') {
      prompt = ' must choose a continent marker to remove';
      for (const name of conts) {
        const b = choice('', () => { S.bpick.sel = [name]; S.bpick.stage = 'bonus'; render(); });
        const i = el('img', 'icon'); i.src = '/badges/' + name + '.webp'; i.alt = name; i.height = 30; i.style.borderRadius = '50%'; b.append(i, name);
        extra.push(b);
      }
    } else {
      prompt = ' must choose a bonus for the ' + c + ' marker';
      const kp = () => { const i = el('img', 'icon'); i.src = '/icons_256/kiosk-pavilion-pair.webp'; i.alt = 'Kiosk / pavilion'; i.height = 32; return i; };          // (the pair of hexes with the slash, as in the map text)
      const bonuses = [[1, () => amountIcon('appeal', 2)], [0, () => amountIcon('reputation', 1)], [2, () => amountIcon('money', 4)], [3, () => ico('bonus:Clever', 'Clever')], [4, kp]];          // (shown in the order of the map text: appeal, reputation, money, Clever, kiosk / pavilion; `pick` is the engine's number: map_rules.CONTINENT_BONUSES)
      bonuses.forEach(([j, mk]) => {
        const act = bp.acts.find((a) => a.args.continent === c && a.args.pick === j);
        const b = choice('', () => {
          if (!act) return;
          if (j === 3) S.autoOpen = { from: S.step, type: 'Clever', map: (curState().players[act.player] || {}).map_id };          // (Clever becomes an effect of its own: its view opens at once, no second click on a lone button; `autoOpenBonus`, action-bar.js. The kiosk / pavilion needs none: the bar shows the two pieces at once, a real choice)
          playFork(act);
        });
        b.append(mk() || String(j));
        b.disabled = !act || S.forkBusy;
        extra.push(b);
      });
    }
  } else if (bp.kind === 'threshold_bonus') {                                      // the bonuses of the conservation space that are left, each as its icon (and the 5 money that is always there)
    prompt = ' must choose a conservation bonus' + (eff.t ? ' at' : '');
    promptIcon = eff.t ? amountIcon('conservation', eff.t) : null;          // (the 5 / 8 conservation points icon in place of "(space 8)", owner 2026-12-08)
    (eff.opts || []).forEach((opt, j) => {
      const act = bp.acts.find((a) => a.args.option === j), b = choice('', () => act && playFork(act));
      b.classList.add('bonuschoice');          // (a button of the size and the blue of the others: `.bonuschoice`, parkposter.css)
      for (const bo of opt) {                                                          // the bonus as it lies on the conservation track (its pentagon)
        const mi = bo.type === 'money' ? amountIcon('money', bo.value) : null;          // (the 5 money: the regular money icon of the bars, not the track's rounded square in a pentagon, owner 2026-12-08)
        if (mi) { mi.classList.add('bigmoney'); b.append(mi); continue; }          // (as big as the pentagon tiles beside it: `.bigmoney`, parkposter.css)
        const t = bonusTile(bo.type, bo.value);
        if (t) {          // (the pentagon's svg has a transparent margin: its viewBox is 88 x 94 for the 80 pentagon, so 38 px high shows a pentagon of 32 px, as high as the 32 px money icon)
          t.style.cssText = 'position:static;transform:none;height:38px;width:auto;display:block;filter:none'; b.append(t); }
        else b.append(placementBonusName(bo));
      }
      b.disabled = !act || S.forkBusy;
      extra.push(b);
    });
  } else if (bp.kind === 'archaeologist') {
    prompt = ' must choose a bonus (Archaeologist)';
    const sig = (a) => { const q = (eff.cells || []).find((r) => key(r.cell) === key(a.args.cell)); return JSON.stringify(((q && q.bonus) || []).map((bo) => [bo.type, bo.value])); };
    const groups = new Map();          // (one button per bonus: hexes that pay the same are the same choice, which one is taken does not matter; owner 2026-12-12)
    for (const a of bp.acts.filter((x) => x.args.cell)) { const g = sig(a); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(a); }
    for (const [, same] of groups) {
      const a = same[0], cells = same.map((x) => x.args.cell), hk = cells.map((x) => key(x)).join(';');
      const c = (eff.cells || []).find((q) => key(q.cell) === key(a.args.cell));
      const b = el('button', 'forkmove forkchoice');
      b.type = 'button'; b.disabled = S.forkBusy; b.style.setProperty('--pc', seatColor(p0));
      for (const bo of (c && c.bonus) || []) {
        const ai = amountIcon(bo.type, bo.value);
        const id = ICON_IDS['bonus:' + bo.type];
        if (ai) b.append(ai);
        else if (id) { const i = el('img', 'icon'); i.src = iconUrl(id); i.alt = ''; i.height = 28; b.append(i, el('span', '', placementBonusName(bo))); }
        else b.append(el('span', '', placementBonusName(bo)));
      }
      if (!b.childNodes.length) b.textContent = 'Hex ' + key(a.args.cell);
      b.onmouseenter = () => { if (S.bpick.hover && S.bpick.hover.map((x) => key(x)).join(';') === hk) return; S.bpick.hover = cells; renderZoos(); };          // (only on a change: `renderZoos` rebuilds the bar, the new button under the pointer got its own mouseenter and the bar was rebuilt again and again, so a click never landed)
      b.onmouseleave = () => { if (!S.bpick.hover) return; S.bpick.hover = null; renderZoos(); };
      b.onclick = () => {          // the bonus that becomes an effect of its own (Shark Attack, Clever, Draw, Mark ...) opens that effect's view at once, as a placement bonus among several does (`autoOpenBonus`, action-bar.js): no second click on a lone button
        const t = ((c && c.bonus) || []).map((bo) => bo.type).find(Boolean);
        if (t) { S.autoOpen = { from: S.step, type: String(t), map: (curState().players[a.player] || {}).map_id }; if (t === 'kiosk') S.autoPlace = 'kiosk'; }
        playFork(a);
      };
      extra.push(b);
    }
  }
  if (seatName(p0) === 'You') prompt = prompt.replace(/^ is /, ' are ').replace(/^ has /, ' have ');          // ("You are not affected", not "You is"; owner 2026-12-21)
  const promptB = el('b', '', prompt);
  if (promptIcon) { promptB.append(' '); promptB.append(promptIcon); }
  bar.append(who, promptB, ...extra);
  if (ok) bar.append(ok);
  const auto = S.choiceAuto === S.step;                                       // (opened by a token: no Cancel back to the effects; Undo / Restart are there)
  if (!auto) bar.append(cancel);
  if (skip && bp.kind !== 'extra_shift') { const sk = el('button', 'forkmove' + (bp.kind === 'move_in' ? '' : ' passbtn'), bp.kind === 'move_in' ? 'Done' : 'Pass'); sk.type = 'button'; sk.onclick = () => { if (!S.forkBusy) playFork(skip); }; bar.append(sk); }
  S.forkSolo = true;                                                               // (the Undo / Restart of the step follow from forkBar's end)
}
// The Undo / Restart of the step (the turn Confirm's buttons: the engine's in the sandbox / live play, the page's in a fork), for a choice that stands alone in the bar.
// A fork's turn buttons (action-bar.js `turnButtons`): Undo / Restart at every step of a turn, plus the Confirm while the engine waits at `confirm_turn`
function forkTurnButtons(bar, st, acts) {
  if (st.phase !== 'turn' && st.phase !== 'final_turns') return;
  turnButtons(bar, st.turn, st.active_player, acts.find((a) => a.kind === 'confirm_turn') || null);
}
function stepTurnButtons(bar, cur, acts) {
  const st = cur.state;
  if (PLAY || SANDBOX) { if (!bar.querySelector('.turnbtn')) playTurnButtons(bar, acts); }
  else if (!bar.querySelector('.turnbtn')) forkTurnButtons(bar, st, acts);
}

// The legal moves are played from the action bar (see forkBar); this clears the old panel under it and keeps the error of the last move.
export function renderForkMoves(error) {
  const box = $('forkpanel');
  if (!box) return;
  box.replaceChildren();
  S.forkError = error || '';
  if (error) { refreshBar(); return; }
  if (S.forkBusy) refreshBar();
}
