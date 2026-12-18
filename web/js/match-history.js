// [module] The match history of the logged-in player (web/match-history.html, owner 2026-12-18; it was the "Your tables" and "Your tournament matches" sections of the own profile):
// the tables in progress (the way back to them), the tournament matches and the finished tables with their result, end page and replay. GET /api/me/games, /api/matches/mine.
import { openAccountDialog } from './account.js';
const $ = (id) => document.getElementById(id);
const mk = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
const link = (href, text) => { const a = mk('a', null, text); a.href = href; return a; };

function loggedOut(enabled) {
  $('page').hidden = true; $('msg').hidden = false; $('msg').replaceChildren();
  if (!enabled) { $('msg').textContent = 'Accounts are not available here.'; return; }
  const b = mk('button', 'linkbtn', 'Log in'); b.type = 'button'; b.onclick = () => openAccountDialog('login');
  $('msg').append(b, document.createTextNode(' to see your match history.'));
}
function table(head, rows) {
  const t = mk('table', 'hist');
  const tr = mk('tr'); for (const h of head) tr.append(mk('th', null, h)); t.append(tr);
  for (const r of rows) { const row = mk('tr'); for (const c of r) { const td = mk('td'); if (c instanceof Node) td.append(c); else td.textContent = c; row.append(td); } t.append(row); }
  return t;
}
const opponent = (g) => (g.opponent_id ? link('/profile.html?id=' + encodeURIComponent(g.opponent_id), g.opponent) : g.opponent);
const day = (s) => { const d = new Date(typeof s === 'number' ? s * 1000 : s); return isNaN(d) ? '' : d.toLocaleDateString(); };

async function draw() {
  const me = await fetch('/api/auth/me', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (!me || !me.account) { loggedOut(!!me); return; }
  const tr = await fetch('/api/me/games', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  $('msg').hidden = true; $('page').hidden = false;
  const games = (tr && tr.games) || [];
  const live = games.filter((g) => g.status === 'live'), done = games.filter((g) => g.status !== 'live');
  $('livebox').hidden = !live.length;
  $('live').replaceChildren(table(['Table', 'Against', 'Kind', 'Started', ''], live.map((g) => [g.game_id, opponent(g), g.rated ? 'Rated' : 'Friendly', day(g.created_at), g.play_url ? link(g.play_url, 'Back to the table') : ''])));
  if (!done.length) $('done').replaceChildren(mk('p', 'muted', 'No finished games yet. Games you start from a lobby or play as a rated game are listed here.'));
  else {
    const result = (g) => (g.status === 'abandoned' ? 'Abandoned' : g.result === 'win' ? 'Won' : g.result === 'loss' ? 'Lost' : g.result === 'draw' ? 'Draw' : 'Ended');
    const links = (g) => { const s = mk('span'); for (const [href, text] of [[g.end_url, 'Result'], [g.replay_url, 'Replay']]) if (href) s.append(link(href, text), document.createTextNode(' ')); return s; };
    $('done').replaceChildren(table(['Table', 'Against', 'Kind', 'Ended', 'Result', ''], done.map((g) => [g.game_id, opponent(g), g.rated ? 'Rated' : 'Friendly', day(g.ended_at || g.created_at), result(g), links(g)])));
  }
  const tm = await fetch('/api/matches/mine', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (tm && tm.matches && tm.matches.length) {                                       // (docs/casting_plan.md 4: the way to the match page, the time in your own zone)
    const { localTime } = await import('/js/localtime.js');
    $('matchesbox').hidden = false;
    $('matches').replaceChildren(table(['Match', 'Tournament', 'Against', 'Time', 'Status'], tm.matches.map((m) => {
      const other = m.you.side === 'a' ? m.players.b : m.players.a;
      return [link('/match?id=' + encodeURIComponent(m.id), m.id), m.tournament.name || '', other.username, m.time.at ? localTime(m.time.at) + (m.time.agreed ? '' : ' (proposed)') : 'No time set', m.status];
    })));
  } else $('matchesbox').hidden = true;
}
document.addEventListener('account-changed', () => draw());
draw();
