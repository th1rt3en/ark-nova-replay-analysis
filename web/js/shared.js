// [module] Shared area of the table: card folders, the display, the reputation track, upgrade / worker thresholds, the conservation track.
import { $, el, seatRawColor, svg } from './util.js';
import { FORK, PLAY, S, SANDBOX } from './state.js';
import { curState } from './pov.js';
import { PREVIEW_CARDS, card, cardMarks, ghost, zoneNew } from './cards.js';
import { ICON_IDS, iconUrl, moneyTile, moneyTwo } from './icons.js';
import { associationBoard } from './association.js';
import { blockedCube, markCube, markOwner, projectPanel } from './projects.js';
import { actionBar, afterMark, cardPickAct, forkActs, forkCardChoosable, forkSingleSelect, incomeBarOn, pickCardOf, sharkActs, snapPickOpen, sponsorGated, takeAllowed } from './action-bar.js';
import { CT_BONUS_DX, CT_H, conservationTrackSvg, pentagonShape } from './ctrack.js';
import { REP16_X, REP_W, reputationTrackSvg } from './reptrack.js';
import { WCT_BONUS_DX, WCT_CUBE_Y, WCT_H, winterConservationSvg, winterReputationSvg } from './wintertracks.js';
import { fitDisplay } from './layout.js';
import { sbButton, sbEdit, sbMeta, sbPickProjects, sbSlotButtons } from './sandbox.js';
import { drawHdBonus, hdBonus, marketingTile, shieldNumberTransform, GROW, SHIELD_DY } from './bonusart.js';




// zoo place printed on the tab of each display folder (BGA: folder 1..6)
const FOLDER_PLACES = ['San Diego, USA', 'Frankfurt, GER', 'Johannesburg, SA', 'São Paulo, BR', 'Okinawa, JP', 'Sydney, AUS'];

// The conservation track for the first 10 points, above the display (BGA's picture); a cube per player. It goes away when both players are past 10.
// At 5 and 8 the two random bonuses of the game still on offer lie to the left and right of the arrows, like the upgrade / worker at 2.
const CT_X = (n) => (88 + 182.4 * n) / 2000;                        // (as a fraction of the width)                       // centre of the space n on the picture (2000 px wide version)
const ctBonusX = (dx) => ({ 5: [1000 - dx, 1000 + dx], 8: [88 + 182.4 * 8 - dx, 88 + 182.4 * 8 + dx] });
const CT_BONUS_X = ctBonusX(CT_BONUS_DX), WCT_BONUS_X = ctBonusX(WCT_BONUS_DX);       // where the two random bonus tiles lie under the arrows (the Winter theme: BGA's winter picture has its side arrows closer to the shield)
// a bonus tile of the conservation track: the bonus tokens (bonus-...) are whole tiles of the icon sheet; the others (university, partner zoo, money, X tokens...)
// are drawn like the placement bonuses of the zoo map: the yellow pentagon with the icon, and the amount for money and X tokens
export function bonusTile(name, value, po) {
  if (name === 'bonus-sponsor') return marketingTile();                         // (Marketing has no pentagon on BGA: its picture alone, in HD, bonusart.js)
  const hd = hdBonus(name);
  if (hd) {                                                                    // the pictures in HD, centred in the pentagon (bonusart.js); the Marine Worlds ones on a beige ground with the mark
    const t = svg('svg', { class: 'ctbonus ctcomposed', viewBox: '-4 -4 88 94' }), edge = (po && po.edge) ?? 2.2;
    pentagonShape(t, 40, 40, 80, { fill: hd.fill, edge, shadow: (po && po.shadow) ?? 2 });
    drawHdBonus(t, name, edge);
    if (name === 'conservation' && value) t.append(Object.assign(svg('text', { x: 40, y: 55.5, class: 'bonus-number dk conservation', transform: shieldNumberTransform() }), { textContent: value }));
    return t;
  }
  if (name.startsWith('bonus-') && S.iconNames[name]) {
    const t = el('img', 'ctbonus');
    t.src = iconUrl(S.iconNames[name]); t.alt = name;
    return t;
  }
  const id = ICON_IDS['bonus:' + name];
  if (!id) return null;
  // drawn in the units of the placement bonuses of the zoo map (pentagon 80, icon 48, numbers in the same typography)
  const t = svg('svg', { class: 'ctbonus ctcomposed', viewBox: '-4 -4 88 94' });
  const picture = (iconId, cx, cy, h) => {
    const [w0, h0] = S.iconSizes[iconId] || [h, h];
    t.append(svg('image', { href: iconUrl(iconId), x: cx - (w0 * h / h0) / 2, y: cy - h / 2, width: w0 * h / h0, height: h }));
  };
  pentagonShape(t, 40, 40, 80, { edge: (po && po.edge) ?? 2.2, shadow: (po && po.shadow) ?? 2 });                     // (a vector pentagon with an ink edge and shadow, like the bonuses of the association strip)
  if (name === 'money') {
    moneyTile(t, 40, 43, 48);
    if (value) t.append(Object.assign(svg('text', String(value).length > 1 ? { ...moneyTwo(value, 40, 43, 36, 8), class: 'bonus-number two' } : { x: 40, y: 56, class: 'bonus-number' }), { textContent: value }));      // on top of the money icon (two digits: smaller, tighter and centred, `moneyTwo`)
  } else if (name === 'reputation' || name === 'appeal' || name === 'conservation') {
    const cons = name === 'conservation';
    picture(id, 40, cons ? 43 + SHIELD_DY : 43, cons ? 48 * GROW.conservation : 48);
    if (value) t.append(Object.assign(svg('text', { x: 40, y: name === 'conservation' ? 55.5 : 59, class: 'bonus-number' + (name === 'appeal' || name === 'conservation' ? ' dk ' + name : ''), ...(cons ? { transform: shieldNumberTransform() } : {}) }), { textContent: value }));      // the amount over the icon, like the other reputation bonuses (on the shield of the conservation points it sits 3.5 higher: the shield narrows towards its tip, so the foot of a 1 would hang over it)
  } else if (name === 'take-in-range-or-deck' && value > 1) {
    picture(id, 46, 44, 48);
    t.append(Object.assign(svg('text', { x: 19, y: 54, class: 'bonus-number dk', style: 'font-size:29px' }), { textContent: value }));   // as on BGA: a big card and a small black amount to its left, centred on the card's height
  } else if (name === 'xtoken' && value > 1) {
    picture(id, 50, 43, 44);
    t.append(Object.assign(svg('text', { x: 18.5, y: 54, class: 'bonus-number dk', style: 'font-size:32px' }), { textContent: value }));   // as on BGA (and the Cards 3 bonus): a big X and a small black amount to its left, centred on the X's height
  } else {
    picture(id, 40, 43, 48);
  }
  return t;
}
function conservationTrack(st) {
  const wrap = el('div', 'ctrackwrap');                                // (always drawn, also when both players are past 10: then without cubes)
  const winter = !!S.winterTheme, BX = winter ? WCT_BONUS_X : CT_BONUS_X, TH = winter ? WCT_H : CT_H;     // (the Winter theme: BGA's winter picture behind our shields and pentagons, wintertracks.js)
  wrap.append(winter ? winterConservationSvg() : conservationTrackSvg());
  if (winter) wrap.classList.add('winter');
  if (st.endgame_discard_done && st.players.every((q) => (q.endgame_hand || []).length <= 1)) { const sign = wrap.querySelector('.ctend'); if (sign) sign.remove(); }       // (the sign "discard an endgame card" at 10 goes once every player has discarded: the engine sets the flag when the discard is due, the log when it is done, so both are checked with the hands)
  wrap.style.setProperty('--ct-h', TH); 
  const first = SANDBOX ? sbMeta().initial : S.replay.steps[0].state.conservation_options || {};     // the options of the game as dealt: a taken one leaves its place empty
  for (const th of ['5', '8']) {   // (known from the start of the game, also during the action card draft)
    const left = (st.conservation_options || {})[th] || [];
    (first[th] || []).forEach((opt, i) => {
      if (SANDBOX && !S.replay.setup && sbMeta().unset['b' + th][i]) {                            // not set yet: randomize / choose
        const b = sbSlotButtons(th, i);
        b.style.left = (BX[th][i] / 2000 * 100) + '%';
        wrap.append(b);
        return;
      }
      if (!left.some((o) => JSON.stringify(o) === JSON.stringify(opt))) return;
      const [name] = Object.keys(opt);
      const t = bonusTile(name, opt[name]);
      if (!t) return;
      t.dataset.ctopt = th; t.dataset.ctname = name;          // (assoc-motion.js: a bonus token taken from here glides from this tile to the info box)
      t.style.left = (BX[th][i] / 2000 * 100) + '%';
      wrap.append(t);
    });
  }
  st.players.forEach((p, seat) => {
    if (p.conservation > 10) return;                                   // past the end of this track
    const same = st.players.filter((q) => q.conservation === p.conservation);
    const cube = blockedCube(0, seatRawColor(seat), undefined, 'cylinders');
    cube.setAttribute('class', 'trackcube'); cube.dataset.track = 'cons'; cube.dataset.seat = String(seat);          // (assoc-motion.js glides it when the score changes)
    cube.style.left = ((CT_X(p.conservation) + (same.length > 1 ? (seat - 0.5) * 0.03 : 0)) * 100) + '%';
    cube.style.top = 'calc(' + ((winter ? WCT_CUBE_Y(p.conservation) : 57) / TH * 100) + '% - 18px)';          // 18 px above the centre of the shield, so the cube stands on the shield and the number stays readable
    wrap.append(cube);
  });
  return wrap;
}

// the pentagons under the reputation track: thinner edge and shadow than the big ones of the zoo map
const repPent = () => (window.REP_V && window.REP_V.pent) || { edge: 1.4, shadow: 1.2 };

export function renderShared(st) {
  actionBar(st);
  const root = $('shared');
  root.replaceChildren();
  // the display: each card lies in a folder, numbered 1-6 on the brown tab (the number is the cost in reputation range / position of the slot)
  const row = el('div', 'cards folders');
  const displayNew = zoneNew('display', st.display);
  const displayGone = displayNew.gone;
  Array.from({ length: Math.max(6, (st.display || []).length) }, (_, i) => (st.display || [])[i] || null).forEach((k, i) => {            // (six folders always: before the first replenish the display is empty, the folders stay)
    const f = el('div', 'folder');
    const allowed = (S.replay.steps[S.step].options || {}).take;                       // while taking cards, the cards that cannot be taken are greyed out
    const sps = (S.replay.steps[S.step].options || {}).sponsors;
    const pickKeys = FORK ? forkActs(cardPickAct).map(pickCardOf) : [];
    const sharks = FORK ? sharkActs() : [];
    const snapKeys = FORK && S.snapMode === 'snap' ? forkActs((a) => a.kind === 'sponsor_side' && a.args.op === 'discard_snap' && a.args.card === S.snapCard).map((a) => a.args.take) : (FORK && (S.snapMode === 'discard' || S.snapMode === 'sun_money' || S.snapMode === 'sun_strength' || S.snapMode === 'mk_discard' || S.snapMode === 'mk_play') ? [] : null);       // (Sponsors variant 4: the sponsors that can be snapped; none while the sponsor to discard is chosen)
    const ao = S.replay.steps[S.step].options || {};
    const animalsOpen = FORK && ao.prompt === 'animals_play' && forkActs((a) => a.player === ao.seat).length > 0;          // (the Animals action of the viewer: a display card the engine does not offer to play from the display is greyed out, owner 2026-12-21)
    const incOpen = FORK && incomeBarOn(S.replay.steps[S.step].options) && S.takeOpen !== null && S.takeOpen !== undefined;          // (the break's income bar with a card take open: the cards it cannot take are greyed out, the others' ranges do not count)
    const takePickDim = (allowed, k) => {                                      // a take (snap / range) and a card pick (a Mark) open at once, e.g. Waza Small Animal Program's snap and the Mark of Mark Animals:
      const takeDim = !!(allowed && k && (FORK && allowed.remaining !== undefined && !incomeBarOn(S.replay.steps[S.step].options) ? !(snapPickOpen() ? allowed.snap : allowed.range).includes(k) : !allowed.range.includes(k) && !allowed.snap.includes(k)));
      const pickDim = !!(pickKeys.length && k && !pickKeys.includes(k));
      return allowed && pickKeys.length ? takeDim && pickDim : takeDim || pickDim;          // (a card either of them can use stays lit: a big animal to mark, a small one to snap)
    };
    const dim = incOpen ? !!k && !forkActs((a) => a.kind === 'take_cards' && a.args.card === k && takeAllowed(a)).length : takePickDim(allowed, k) || (sps && sps.level >= 2 && k && !sps.display.includes(k)) || (sps && k && (sponsorGated() || (FORK && S.sponsorPick === S.step && !sps.display.includes(k)))) || false || (snapKeys && k && !snapKeys.includes(k)) || (sharks.length && k && !sharks.some((a) => a.args.cards.includes(k))) || (FORK && S.marketMode !== null && !!k && forkActs((a) => a.kind === 'choose_effect' && a.args.index === S.marketMode && typeof a.args.card === 'string').length > 0) || (animalsOpen && !!k && !forkActs((a) => a.kind === 'play_animal' && a.args.from_display && a.args.card === k).length);          // (Marketing: a sponsor of the HAND is chosen, so the whole display is greyed out; owner 2026-12-12)
    const shown = k ? card(k, (displayNew.isNew(k) ? 'card-new' : '') + (dim ? ' dim' : '') + (FORK && cardMarks.has('display#' + i) ? ' marked' : ''), 'display') : null;
    if (shown) f.append(shown);
    if (k && FORK) {                                                              // a card of the display can be chosen for a move
      f.classList.add('markable');
      f.dataset.key = k;                                                          // (the cursor check of action-bar.js reads it)
      f.addEventListener('click', () => { if (dim && (forkSingleSelect() || sharks.length)) return; if (incOpen && dim) return; const m = 'display#' + i; if (!cardMarks.has(m) && !forkCardChoosable(k)) return; if (cardMarks.has(m)) cardMarks.delete(m); else { for (const x of [...cardMarks]) if ((x.startsWith('display#') && !sharks.length) || /:hand#/.test(x)) cardMarks.delete(x); cardMarks.add(m); } renderShared(curState()); fitDisplay(); afterMark(); });
    }
    if (k && PREVIEW_CARDS.has(k)) {                                                // a sponsor building of the display: a right click previews it on either zoo (bpreview.js)
      if (S.preview && S.preview.seat === 'display' && S.preview.card === k) { const c = f.querySelector('.card'); if (c) c.classList.add('previewing'); }
      f.addEventListener('contextmenu', (e) => {
        if (!S.previewBuilding) return;
        e.preventDefault();
        document.dispatchEvent(new CustomEvent('bpreview-toggle', { detail: { seat: 'display', key: k } }));
      });
    }
    for (const g of displayGone) if (g.index === i) f.append(ghost(g.key));       // the card that left this slot fades away on top of it
    f.append(el('span', 'folname', FOLDER_PLACES[i] || ''));
    f.append(el('span', 'folnum', i + 1));
    const owner = k ? markOwner(st, k) : -1;                         // a Mark cube of a player lies on the animal
    if (owner >= 0 && shown) shown.append(markCube(owner));                   // (inside the card: it hides, slides and lands with it)
    row.append(f);
  });
  const box = el('div', 'displaybox');
  const ctrack = conservationTrack(st);
  if (ctrack) box.append(ctrack);
  box.append(row);
  // the reputation track under the folders: its 6 equal stretches (hat | 2-3 | 4-6 | 7-9 | 10-12 | 13-15) lie under folders 1-6, i.e. the cards a player can reach
  // at 1 | 2-3 | 4-6 | 7-9 | 10-12 | 13-15 reputation (engine cards_action.reputation_range)
  const track = S.winterTheme ? winterReputationSvg() : reputationTrackSvg();          // (the Winter theme: BGA's winter spaces behind our numerals and cap)
  const repWrap = el('div', 'reptrackwrap');
  repWrap.append(track);
  // a cube per player on the stretch of the track they can draw from (the cell with their reputation lies under the last folder in reach)
  const repX = [163, 163, 406, 568, 703, 811, 919, 1027, 1135, 1242, 1351, 1459, 1567, 1675, 1783, 1891];       // centres of the cells 1..15 (+ the first one again) on the 2000 px wide picture
  const repCubes = st.players.map((p, seat) => ({ seat, x: repX[Math.max(0, Math.min(15, p.reputation))] / REP_W, rep: p.reputation }));
  repCubes.forEach((c, i) => {
    const same = repCubes.filter((o) => o.x === c.x);
    const cube = blockedCube(0, seatRawColor(c.seat), undefined, 'cylinders');
    cube.setAttribute('class', 'trackcube'); cube.dataset.track = 'rep'; cube.dataset.seat = String(c.seat);
    cube.style.left = ((c.x + (same.length > 1 ? (same.indexOf(c) - 0.5) * 0.026 : 0)) * 100) + '%';
    cube.style.top = '50%';
    repWrap.append(cube);
  });
  // what each stretch of the track pays when it is reached, under its space (5 upgrade, 8 worker, 10 / 13 a card, 11 / 14 conservation, 12 / 15 X token),
  // and the card upgrade requirements icon on the border between 9 and 10
  const REP_REWARDS = { 5: ['upgrade-card', 1, 'upgrade an action card'], 8: ['Worker', 1, 'hire a worker'], 10: ['take-in-range-or-deck', 1, 'take a card from the deck or the reputation range'],
                        11: ['conservation', 1, '1 conservation'], 12: ['xtoken', 1, '1 X token'], 13: ['take-in-range-or-deck', 1, 'take a card from the deck or the reputation range'],
                        14: ['conservation', 1, '1 conservation'], 15: ['xtoken', 1, '1 X token'] };
  for (const [rep, [name, value, text]] of Object.entries(REP_REWARDS)) {
    const t = bonusTile(name, value, repPent());
    if (!t) continue;
    t.classList.add('repreward');
    t.style.left = (repX[+rep] / REP_W * 100) + '%';
    repWrap.append(t);
  }
  // Marine Worlds: the bonus drawn for 16 reputation (a point gained at 15 may be traded for it) sits above the appeal space at the end of the track, until it is taken
  const bonus16 = S.replay.marine_worlds && ((st.conservation_options || {})['99'] || [])[0];
  if (SANDBOX && !S.replay.setup && S.replay.marine_worlds && sbMeta().unset.b99 && sbMeta().unset.b99[0]) {
    const b = sbSlotButtons('99', 0);
    b.classList.add('rep16');
    b.style.left = (REP16_X / REP_W * 100) + '%';
    repWrap.append(b);
  } else if (bonus16) {
    const [name] = Object.keys(bonus16);
    const t = bonusTile(name, bonus16[name], repPent());
    if (t) {
      t.classList.add('rep16');
      t.dataset.ctopt = '99'; t.dataset.ctname = name;
      t.style.left = (REP16_X / REP_W * 100) + '%';
      repWrap.append(t);
    }
  }
  const req = el('div', 'repupgrade');                                 // the icon in a red circle with a white border, a dark red box with a white "II" below it
  const disc = el('span', 'repupdisc'), icon = el('img');
  icon.src = iconUrl('r3c10'); icon.alt = 'Action card upgrade requirements';
  disc.append(icon, el('span', 'repupbox', 'II'));
  req.append(disc);
  req.style.left = ((repX[9] + repX[10]) / 2 / REP_W * 100) + '%';
  repWrap.append(req);
  box.append(repWrap);
  const dispcol = el('div', 'sect displaycol');                      // (no heading: the display is easy to recognise)
  dispcol.append(box);
  root.append(dispcol);
  const col = el('div', 'tablecol');
  // projects played during the game: the newest enters on the left and pushes the others right; a third one pushes the oldest off to the discard
  col.append(projectPanel(st, st.projects_in_play, 2, 'conservation-project', 'Conservation projects in play'));
  col.append(associationBoard(st));
  if (SANDBOX && !S.replay.setup) {                                            // the sandbox starts with empty base project slots: two buttons in the centre set them
    const unset = sbMeta().unset.projects;
    const panel = projectPanel(st, st.base_projects.map((k, n) => (unset[n] ? null : k)), 3, 'conservation-project-base', 'Base conservation projects', true);
    const taken = st.base_projects.filter((k, n) => !unset[n]);
    [...panel.querySelectorAll('.projslot')].forEach((slotEl, n) => {            // each empty slot has its own two buttons
      if (!unset[n]) return;
      const over = el('div', 'sbcenter');
      over.append(sbButton('Randomize', 'Draw this base project at random', () => sbEdit('set_projects', { slots: [n], keys: [null] })),
                  sbButton('Choose…', 'Choose this base project', async () => { const keys = await sbPickProjects(1, taken); if (keys) sbEdit('set_projects', { slots: [n], keys }); }));
      slotEl.classList.add('sbhost');
      slotEl.append(over);
    });
    col.append(panel);
  } else col.append(projectPanel(st, (S.replay.base_projects || []).length ? S.replay.base_projects : [null, null, null], 3, 'conservation-project-base', 'Base conservation projects', true));
  root.append(col);
}
