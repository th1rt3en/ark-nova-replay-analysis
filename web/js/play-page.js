// The lobby of play.html (create a game, the seat links, join with a name) and the start of the board (window.FORK_MODE / PLAY_MODE, then /js/main.js). It was the page's
// inline script; it is a file of its own so the page can have a Content-Security-Policy without 'unsafe-inline' (docs/casting_plan.md section 9). A classic script, not a module.
(async () => {
  const params = new URLSearchParams(location.search);
  const $ = (id) => document.getElementById(id);
  const game = params.get('game');
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } };
  const api = async (path, body, token) => {
    let res;
    try {
      res = await fetch('/api/games' + path, body === undefined ? { headers: token ? { 'X-Seat-Token': token } : {} }
        : { method: 'POST', headers: { 'Content-Type': 'application/json', ...(token ? { 'X-Seat-Token': token } : {}) }, body: JSON.stringify(body) });
    } catch (err) { return { ok: false, status: 0, body: { message: 'The server cannot be reached. Check the connection and try again.' } }; }       // (offline)
    return { ok: res.ok, status: res.status, body: await res.json().catch(() => ({})) };
  };
  const show = () => { $('lobby').hidden = false; };
  const start = () => {
    for (const id of ['acctbar', 'acctdlg']) { const n = $(id); if (n) n.remove(); }                // (the account widget belongs to the lobby, not to the board)
    $('lobby').hidden = true; $('loading').hidden = false; if (window.preScale) window.preScale();
    window.FORK_MODE = true; window.PLAY_MODE = true;
    const s = document.createElement('script'); s.type = 'module'; s.src = '/js/main.js'; document.body.append(s);
  };
  const { helpMark, setHelp } = await import('/js/helpmark.js');
  // a labelled control on its own line (the label, with its "?" help on the same line, above the control)
  const stack = (label, input, help) => {                                               // (`help`: a "?" from helpMark, on the line of the label)
    const d = document.createElement('div'); d.className = 'lobbyfield';
    const l = document.createElement('span'), t = document.createElement('span'); t.append(label); if (help) t.append(help); l.append(t);
    if (/^(INPUT|SELECT)$/.test(input.tagName)) input.setAttribute('aria-label', label);       // (the visible label is a plain span)
    d.append(l, input);
    return d;
  };
  const check = (label, input, text) => {
    const l = document.createElement('label'); l.className = 'lobbycheck';
    const t = document.createElement('span'); const b = document.createElement('b'); b.textContent = label; t.append(b);
    if (text) t.append(helpMark(text));
    l.append(input, t);
    return l;
  };
  const field = (label, input) => { const l = document.createElement('label'); l.className = 'lobbyrow'; l.append(label + ' ', input); return l; };
  const button = (text) => { const b = document.createElement('button'); b.type = 'submit'; b.textContent = text; return b; };
  const link = (text, href) => { const a = document.createElement('a'); a.href = href; a.textContent = text; return a; };
  // Rated or friendly: only offered when the accounts are on. A rated game needs a logged-in creator; anonymous players can only play friendly games.
  const whoAmI = async () => { try { const r = await fetch('/api/auth/me'); return r.ok ? await r.json() : null; } catch (e) { return null; } };
  async function ratedChoice() {
    const me = await whoAmI();
    if (!me) return null;                                               // no accounts on this server: every game is friendly
    const radio = (checked) => { const i = document.createElement('input'); i.type = 'radio'; i.name = 'kind'; i.checked = checked; return i; };
    const friendly = radio(true), rated = radio(false);
    const note = document.createElement('small'); note.className = 'lobbyhelp';
    const refresh = () => {
      const acc = window.arkAccount !== undefined ? window.arkAccount : me.account;
      rated.disabled = !acc;
      if (!acc) friendly.checked = true;
      note.textContent = acc ? 'A rated game moves the Elo of both players (K=20). Both players must be logged in, and you cannot play against yourself.'
                             : 'Rated games need an account: log in with the button at the top right. Without one you can play friendly games.';
    };
    document.addEventListener('account-changed', refresh);
    refresh();
    const box = document.createElement('div');
    box.append(check('Friendly', friendly, 'Anyone can play, no account needed, no rating changes.'), check('Rated', rated), note);
    return { node: stack('Kind of game', box), isRated: () => rated.checked && !rated.disabled };
  }

  if (!game) { location.replace('/adventure-playground' + location.hash); return; }   // /play without a game is the Adventure Playground (owner 2026-12-15); the old create-a-game form below is kept, unused
  if (!game) {                                                       // no game yet: make one
    $('lobbytext').textContent = 'Play a game against a friend. You get two links: keep one, send the other.';
    const mw = document.createElement('input'); mw.type = 'checkbox';
    const peaceful = document.createElement('input'); peaceful.type = 'checkbox';
    const mode = document.createElement('select');
    const opts = await fetch('/api/live/options').then((r) => (r.ok ? r.json() : Promise.reject(r))).catch(() => ({ game_modes: [], default: '' }));          // (live games off: 404, read as no options)
    for (const m of opts.game_modes) { const o = document.createElement('option'); o.value = m.id; o.textContent = m.label; o.title = m.description; mode.append(o); }
    mode.value = opts.default;
    const hint = helpMark('');
    const showHint = () => { const m = opts.game_modes.find((x) => x.id === mode.value); setHelp(hint, m ? m.description : ''); };
    mode.onchange = showHint; showHint();
    // time control: a speed (simple) or a starting clock and an increment (fine-grained)
    const tcOpts = opts.time_control || { presets: [], default: 'normal', start_range: [180, 1800], increment_range: [0, 120] };
    const fmt = (s) => (s >= 60 ? Math.floor(s / 60) + 'm' + (s % 60 ? String(s % 60).padStart(2, '0') + 's' : '') : s + 's');
    const speed = document.createElement('select');
    for (const p of tcOpts.presets) { const o = document.createElement('option'); o.value = p.id; o.textContent = p.id[0].toUpperCase() + p.id.slice(1) + ': ' + fmt(p.start) + ' + ' + fmt(p.increment) + ' per turn'; speed.append(o); }
    speed.value = tcOpts.default; speed.setAttribute('aria-label', 'Time control speed');
    const startIn = document.createElement('input'); startIn.type = 'number'; startIn.min = tcOpts.start_range[0] / 60; startIn.max = tcOpts.start_range[1] / 60; startIn.step = 1; startIn.value = 4;
    const incIn = document.createElement('input'); incIn.type = 'number'; incIn.min = tcOpts.increment_range[0]; incIn.max = tcOpts.increment_range[1]; incIn.step = 1; incIn.value = 74;
    const fine = document.createElement('div'); fine.hidden = true;
    fine.append(field('Starting clock (minutes, also the maximum)', startIn), field('Increment per turn (seconds)', incIn));
    const simple = document.createElement('div'); simple.append(speed);
    const toggle = document.createElement('input'); toggle.type = 'checkbox'; toggle.setAttribute('role', 'switch'); toggle.setAttribute('aria-label', 'Fine-grained time control');
    let custom = false;
    const mode_label = document.createElement('span'); mode_label.textContent = 'Simple';                  // (names the mode that is on now)
    toggle.onchange = () => { custom = toggle.checked; fine.hidden = !custom; simple.hidden = custom; mode_label.textContent = custom ? 'Fine-grained' : 'Simple'; };
    const sw = document.createElement('label'); sw.className = 'lobbyswitch'; sw.title = 'Choose the starting clock and the increment yourself';
    const track = document.createElement('span'); track.className = 'switchtrack';
    sw.append(mode_label, toggle, track);
    const hintTc = helpMark('Each player has a clock; it gains the increment at the start of their turn (never more than the starting clock) and runs while they have to decide. A clock can go below zero; then the opponent may end the game and win on overtime.');
    const tcBox = document.createElement('div'); tcBox.append(simple, fine);
    const tcField = stack('Time control', tcBox, hintTc);
    const tcHead = tcField.firstChild; tcHead.className = 'lobbyhead'; tcHead.append(sw);                // (the switch sits on the line of the label)
    const syncTc = () => { const m = opts.game_modes.find((x) => x.id === mode.value); tcField.style.display = m && m.fixed_time_control ? 'none' : ''; };      // (a mode with its own time control, Ark960, has no choice)
    mode.addEventListener('change', syncTc); syncTc();
    const kind = await ratedChoice();
    const { mapOptionControls } = await import('/js/mapopts.js'); const mo = mapOptionControls();
    $('lobbyform').append(...(kind ? [kind.node] : []), stack('Game mode', mode, hint), tcField, check('Marine Worlds', mw), check('Peaceful mode', peaceful, 'The animals with hostile abilities help their owner instead: Venom gives X tokens, Constriction becomes Clever, Pilfering 1 gives 3 money or Sprint 1, Pilfering 2 becomes Sprint 2, Hypnosis becomes Determination.'), ...mo.nodes, button('Create the game'));
    $('lobbyform').onsubmit = async (e) => {
      e.preventDefault();
      const submit = e.submitter; if (submit) submit.disabled = true;                      // (one click, one game)
      const time_control = custom ? { start: Math.round(+startIn.value * 60), increment: Math.round(+incIn.value) } : { speed: speed.value };
      const r = await api('', { marine_worlds: mw.checked, peaceful: peaceful.checked, map_options: mo.value(), game_mode: mode.value, time_control, rated: kind ? kind.isRated() : false });
      if (!r.ok) { $('lobbytext').textContent = r.body.message || 'The game could not be created.'; if (submit) submit.disabled = false; return; }
      const g = r.body, base = location.origin + '/play.html?game=' + g.game_id;
      $('lobbyform').hidden = true;
      $('lobbytitle').textContent = 'Game ' + g.game_id;
      $('lobbytext').textContent = 'Open your link, then send the other one to your opponent. Each link is a seat: do not share your own. Who plays first is drawn at random.';
      const me = g.creator_seat || 0;                                   // the creator's seat is drawn: either player may be the first one
      const mine = base + '#s=' + encodeURIComponent(g.tokens[me]), theirs = base + '#s=' + encodeURIComponent(g.tokens[1 - me]);   // (in the fragment: never sent to a server, so never in a log: security audit F7)
      const box = $('links');
      const row = (title, url, open) => {
        const d = document.createElement('div'); d.className = 'lobbyrow';
        const input = document.createElement('input'); input.value = url; input.readOnly = true; input.size = 40; input.onfocus = () => input.select();
        const copy = document.createElement('button'); copy.type = 'button'; copy.textContent = 'Copy';
        copy.onclick = async () => { try { await navigator.clipboard.writeText(url); copy.textContent = 'Copied'; } catch (err) { input.select(); } };
        d.append(title, input, copy);
        if (open) d.append(link('Open', url));
        box.append(d);
      };
      row('Your seat', mine, true);
      row('Your opponent', theirs, false);
      row('Spectators', base, false);
    };
    show();
    return;
  }
  if (!/^(E\d+|p\d{10,})$/.test(game)) { location.replace('/play.html'); return; }
  // The seat token comes in the fragment of a seat link (#s=..., older links: ?s=...). It is kept in this browser and taken out of the address bar at once, so it is not
  // in the history, a bookmark or a copied address, and the page's own requests carry it only in the X-Seat-Token header (security audit F7).
  const hashParams = new URLSearchParams(location.hash.slice(1));
  const linked = hashParams.get('s') || params.get('s');
  let token = linked;
  if (token) {
    store('playToken.' + game, token);
    hashParams.delete('s'); params.delete('s');
    const rest = hashParams.toString();
    history.replaceState(history.state, '', location.pathname + '?' + params.toString() + (rest ? '#' + rest : ''));
  } else token = store('playToken.' + game);
  window.PLAY_TOKEN = linked || null;                                    // (play.js reads it, the address no longer has it; without a link it asks the account's seat first, then localStorage)
  const setup = await api('/' + game + '/setup', undefined, token);
  if (!setup.ok && setup.status === 404) { location.replace('/end.html?game=' + game); return; }     // the table is gone: it ended and was exported (the end page says so when there never was one)
  if (!setup.ok) { $('lobbytitle').textContent = setup.status === 0 ? 'No connection' : 'No such game'; $('lobbytext').textContent = setup.body.message || 'Check the link.'; show(); return; }
  const info = setup.body;
  if (['finished', 'conceded'].includes(info.status)) { location.replace('/end.html?game=' + game); return; }
  if (token && info.seat !== null && !info.named[info.seat]) {          // a seat that has not given its name yet
    $('lobbytitle').textContent = 'Join game ' + game + (info.rated || info.peaceful ? ' (' + [...(info.rated ? ['rated'] : []), ...(info.peaceful ? ['peaceful mode'] : [])].join(', ') + ')' : '') + ((info.rules || []).length ? ' · ' + info.rules.join(' ') : '');
    const name = document.createElement('input'); name.type = 'text'; name.maxLength = 40; name.required = true; name.value = store('playerName') || '';
    if (info.rated) {                                                  // a rated game: the seat belongs to an account, its name is the account's
      const me = await whoAmI();
      const draw = () => {
        const acc = window.arkAccount !== undefined ? window.arkAccount : me && me.account;
        $('lobbyform').replaceChildren();
        if (acc) {
          $('lobbytext').textContent = 'This is a rated game: you play as ' + acc.username + ' (rating ' + acc.rating + ') and the result changes both ratings. The game starts when both players have joined.';
          $('lobbyform').append(button('Join the rated game'));
        } else {
          $('lobbytext').textContent = 'This is a rated game: log in (or sign up) with the button at the top right to take the seat.';
        }
      };
      document.addEventListener('account-changed', draw);
      draw();
    } else {
      $('lobbytext').textContent = 'Type your name to take the seat; the game starts when both players have one.';
      $('lobbyform').append(field('Your name', name), button('Join'));
    }
    $('lobbyform').onsubmit = async (e) => {
      e.preventDefault();
      const submit = e.submitter; if (submit) submit.disabled = true;
      const r = await api('/' + game + '/join', { name: name.value }, token);
      if (!r.ok) { $('lobbytext').textContent = r.body.message || 'Could not join.'; if (submit) submit.disabled = false; return; }
      if (!info.rated) store('playerName', name.value);
      start();
    };
    show();
    return;
  }
  start();
})();
