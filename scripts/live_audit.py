"""Live play audit (4 December 2026): a random game through `LiveService` + `FakeKeeper` (Undo / Restart included); after every move, what each viewer received is
checked against the true engine state, and the turn rules are checked.

    python scripts/live_audit.py SEED MODE MW MAXMOVES [UNDO_P]      e.g. python scripts/live_audit.py 22 ark960 1 4000
    (MODE: random-mirrored / original / free-select / ark960; MW: 1 = Marine Worlds; prints one JSON line: moves, counts and the problems with examples)

Checks:
- the seats with a decision are exactly the engine's movers;
- no card of a deck, a discard pile or the other seat's hidden cards (and none inside the open prompt) in a viewer's view, in-between board or log line
  (card names; the viewer's own cards are allowed; the cards public by the visibility sheet, e.g. a search or a pilfer, show up and must be read);
- the active player never changes without confirm_turn, the other seat only resolves its own effects, Undo / Restart never take back a draw, the other seat's
  hand or a move of the other seat;
- UNDO EXPLOIT: a hidden card in a seat's own decision while the turn can still be taken back to a position where it was not shown.
False alarms that are known: the in-between board of a move that shows a card which was public for a moment (a display card discarded in the same move), the player's
own scoring cards drawn and discarded within one move, Undo after a Hunter keep (the kept card goes back on top: it was revealed before).
DUMP=step,step prints the details of those moves; OPPDUMP=1 prints every move of the seat whose turn it is not.
"""
import json
import random
import re
import sys
from collections import Counter, defaultdict

from ark_nova import data
from ark_nova.engine import turns
from ark_nova.engine.game import legal_actions
from ark_nova.engine.state import Phase
from ark_nova.live.fake import FakeKeeper
from ark_nova.live.service import LiveService

seed, mode, mw, maxmoves = int(sys.argv[1]), sys.argv[2], sys.argv[3] == "1", int(sys.argv[4])
undo_p = float(sys.argv[5]) if len(sys.argv) > 5 else 0.12
rng = random.Random(seed)
import os
DUMP = {int(x) for x in os.environ.get('DUMP', '').split(',') if x}

CARDS = data.cards_by_key()
KEY = re.compile(r"\b([ASPF]\d{3})(?:_MW)?\b")
NAME = {k: c.get("name", "") for k, c in CARDS.items() if re.fullmatch(r"[ASPF]\d{3}", k)}
by_name = defaultdict(set)
for k, n in NAME.items():
    if n:
        by_name[n].add(k)

problems = Counter()
examples = {}


def flag(kind, detail):
    problems[kind] += 1
    examples.setdefault(kind, []).append(detail) if len(examples.get(kind, [])) < 4 else None


def keys_of(obj):
    return set(KEY.findall(json.dumps(obj)))


def paths_with(obj, keys, path=""):
    """Where in a JSON value the given keys occur."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += paths_with(v, keys, path + "/" + str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += paths_with(v, keys, path + "[]")
    elif isinstance(obj, str):
        m = KEY.findall(obj)
        if set(m) & keys:
            out.append(path)
    return out


def public(st):
    """Card keys every viewer may see in this position."""
    pub = set(st.display) | set(st.base_projects) | set(st.projects_in_play if isinstance(st.projects_in_play, list) else keys_of(st.projects_in_play))
    for p in st.players:
        d = p.to_dict() if hasattr(p, "to_dict") else None
        for f in ("animals", "sponsors", "released", "rescued", "uni_cards"):
            pub |= keys_of(getattr(p, f, []) or [])
    if st.phase is Phase.OVER and st.result is not None and st.result.conceded is None:          # (the final scoring turned the kept endgame cards over)
        for p in st.players:
            pub |= set(p.endgame_hand)
    return pub


def secret_for(st, seat):
    """Card keys this viewer (None = spectator) must not see: decks, discards, unused base projects, the other seats' hidden cards, cards inside the open prompt."""
    s = set(st.main_deck) | set(st.endgame_deck) | set(st.main_discard) | set(st.endgame_discard) | set(st.base_projects_unused)
    for p in st.players:
        if p.seat != seat:
            s |= set(p.hand) | set(p.endgame_hand) | set(p.stored) | set(p.pouched) | set(p.initial_offer) | keys_of(p.under)
    if st.prompt is not None:
        s |= keys_of(st.prompt.args)
    s |= keys_of(st.pending)
    own = set((getattr(st.players[seat], 'initial_undo', None) or {}).get('cards', [])) if seat is not None else set()          # (the starting cards the player has given up, still shown to them: `undo_initial`)
    return s - public(st) - own


svc = LiveService(FakeKeeper(), engine_version="audit")
kw = dict(marine_worlds=mw, game_mode=mode, tail_seed=seed, map_options={"pack1": True, "pack2": True, "alt": "include"})
g = svc.create(**kw)
gid, tokens = g["game_id"], g["tokens"]
for i, t in enumerate(tokens):
    svc.join(gid, t, f"P{i}")

moves = undos = restarts = opp_in_turn = 0
kinds = Counter()
for step in range(maxmoves):
    c = svc._cache[gid]
    old = c.state
    if old.phase is Phase.OVER:
        break
    views = [svc.view(gid, t) for t in tokens]
    movers = [s for s in (0, 1) if views[s].get("decision")]
    true_to_act = sorted({a.player for a in legal_actions(old)})
    if sorted(movers) != true_to_act:
        flag("decision seats differ from the engine", (step, movers, true_to_act, old.prompt.kind if old.prompt else None))
    if not movers:
        flag("nobody can move", (step, old.phase, old.prompt.kind if old.prompt else None))
        break
    s = rng.choice(movers)
    acts = [a for a in views[s]["decision"]["actions"] if not a.get("blocked")]          # (the blocked ones are listed for "Action stopped" and refused)
    rew = [a for a in acts if a["kind"] in ("undo_last", "restart_turn")]
    if rew and rng.random() < undo_p:
        a = rng.choice(rew)
    else:
        rest = [a for a in acts if a["kind"] not in ("undo_last", "restart_turn", "concede")] or acts
        a = rng.choice(rest)
    cp_before = old.checkpoint
    try:
        svc.move(gid, tokens[s], views[s]["version"], a)
    except Exception as e:                                              # noqa: BLE001
        flag("move refused / crashed", (step, a["kind"], type(e).__name__, str(e)[:120]))
        break
    moves += 1
    kinds[a["kind"]] += 1
    new = svc._cache[gid].state
    if step in DUMP:
        pend = [(e.get('kind'), e.get('player')) for e in (old.prompt.args.get('pending') or [])] if old.prompt else None
        print('STEP', step, 'seat', s, 'act', a['kind'], json.dumps(a['args'])[:160], '| phase', old.phase, '->', new.phase, 'active', old.active_player, '->', new.active_player,
              '| prompt', old.prompt.kind if old.prompt else None, old.prompt.player if old.prompt else None, 'pending', pend, '-> prompt', new.prompt.kind if new.prompt else None)
        print('   cp actions', [(x['player'], x['kind'], json.dumps(x.get('args'))[:80]) for x in ((cp_before or {}).get('actions') or [])][-8:])
        print('   rng same', new.rng == old.rng, 'deck', len(old.main_deck), len(new.main_deck), 'discard', old.main_discard[-4:], new.main_discard[-4:], 'eg deck', len(old.endgame_deck), len(new.endgame_deck))
        for q in (0, 1):
            print('   seat', q, 'hand', sorted(old.players[q].hand), '->', sorted(new.players[q].hand), 'money', old.players[q].money, '->', new.players[q].money)
        print('   labels', repr((svc.view(gid, None).get('label') or '')[:300]))

    # ---- turn rules -------------------------------------------------------------------------------------------------------------------
    playing = old.phase in turns.PLAYING
    if playing and new.phase in turns.PLAYING and a["kind"] != "confirm_turn" and old.active_player != new.active_player:
        flag("active player changed without confirm_turn", (step, a["kind"], old.active_player, new.active_player))
    if playing and s != old.active_player:
        opp_in_turn += 1
        if os.environ.get("OPPDUMP"):
            ek = (old.prompt.args.get('pending') or [{}])[a['args'].get('index', 0)].get('kind') if old.prompt and old.prompt.kind == 'effects' and a['args'].get('index') is not None else None
            print('OPP', step, a['kind'], ek, 'prompt', old.prompt.kind if old.prompt else None, 'checkpoint', None if old.checkpoint is None else len(old.checkpoint['actions']), 'break' if (old.current_action or {}).get('type') == 'break' else '')
        if a["kind"] in ("undo_last", "restart_turn", "confirm_turn"):
            flag("the non-active seat took back / confirmed a turn", (step, a["kind"]))
        elif a["kind"] in ("choose_effect", "skip_effect"):
            e = (old.prompt.args.get("pending") or [])[a["args"]["index"]]
            if e.get("player") != s:
                flag("the non-active seat resolved an effect that is not theirs", (step, e.get("kind")))
            kinds["opp:" + e.get("kind", "?")] += 1
        else:
            flag("the non-active seat made a non-effect move in a turn", (step, a["kind"]))
    if a["kind"] in ("undo_last", "restart_turn"):
        undos += a["kind"] == "undo_last"
        restarts += a["kind"] == "restart_turn"
        if new.rng != old.rng or len(new.main_deck) != len(old.main_deck) or len(new.endgame_deck) != len(old.endgame_deck):
            flag("undo/restart rewound a draw or the discard pile", (step, a["kind"]))
        o = 1 - s
        po, pn = old.players[o], new.players[o]
        if sorted(po.hand) != sorted(pn.hand) or sorted(po.endgame_hand) != sorted(pn.endgame_hand):
            flag("undo/restart changed the opponent's hand", (step, a["kind"]))
        taken = (cp_before or {}).get("actions") or []
        taken = taken[-1:] if a["kind"] == "undo_last" else taken
        if any(int(x["player"]) != s for x in taken):
            flag("undo/restart took back a move of the other seat", (step, a["kind"], [x["kind"] for x in taken if int(x["player"]) != s]))
        if new.active_player != old.active_player:
            flag("undo/restart changed whose turn it is", (step,))

    # ---- what each viewer received -----------------------------------------------------------------------------------------------------
    pub_old = public(old)
    for role, tok in (("0", tokens[0]), ("1", tokens[1]), ("spectator", None)):
        seat = None if role == "spectator" else int(role)
        v = svc.view(gid, tok)
        sec = secret_for(new, seat)
        sec_old = secret_for(old, seat)
        board = {k: x for k, x in v.items() if k not in ("label", "sub_label", "subs", "decision")}
        hit = keys_of(board) & sec - keys_of(v.get("decision") or {})          # (`seat_state` repeats the open choice: the cards the seat was shown)
        if hit:
            flag(f"secret card in the view ({role})", (step, a["kind"], sorted(hit), paths_with(board, hit)[:4]))
        for sub in v.get("subs") or []:
            own_old = set() if seat is None else set(old.players[seat].hand) | set(old.players[seat].endgame_hand) | set(old.players[seat].stored) | set(old.players[seat].pouched)
            h2 = keys_of(sub.get("patch")) & (sec & sec_old) - own_old
            if h2:
                flag(f"secret card in an in-between board ({role})", (step, a["kind"], sorted(h2), paths_with(sub.get("patch"), h2)[:4]))
        if v.get("decision") and any(x["kind"] in ("undo_last", "restart_turn") for x in v["decision"]["actions"]) and new.checkpoint:
            from ark_nova.engine.state import GameState as _GS
            from ark_nova.live import projection as _pj
            cps = _GS.from_dict(new.checkpoint["state"])
            seen_cp = keys_of(_pj.project(cps, role)) | keys_of(_pj.decision(cps, seat) or {})
            hid = set(new.main_deck) | set(new.endgame_deck) | set(new.main_discard) | set(new.endgame_discard)
            for q in new.players:
                if q.seat != seat:
                    hid |= set(q.hand) | set(q.endgame_hand) | set(q.stored) | set(q.pouched)
            h4 = (keys_of(v["decision"]) & hid) - seen_cp
            if h4:
                flag(f"UNDO EXPLOIT: hidden card shown, then the turn can be taken back ({role})", (step, a["kind"], sorted(h4)[:5], paths_with(v["decision"], h4)[:3]))
        # the log text: names of cards that are secret now and were not public before the move
        texts = [v.get("label") or "", v.get("sub_label") or ""] + [x.get("label") or "" for x in v.get("subs") or []]
        text = "\n".join(texts)
        visible_names = {NAME[k] for k in (public(new) | pub_old) if k in NAME}
        own = set()
        if seat is not None:
            p = new.players[seat]
            q = old.players[seat]
            own = set(p.hand) | set(p.endgame_hand) | set(p.stored) | set(p.pouched) | set(q.hand) | set(q.endgame_hand) | set(q.stored) | set(q.pouched)
            if a["player"] == seat:
                own |= keys_of(old.prompt.args if old.prompt else {}) | set(old.endgame_deck[:6]) | set(old.main_deck[:8])          # (what the acting viewer drew or was shown in this move: their own lines)
        for k in (sec | (sec_old - public(new))) - pub_old - own:
            n = NAME.get(k)
            if n and n not in visible_names and re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", text):
                flag(f"secret card named in the log ({role})", (step, a["kind"], k, n, text[:200]))

print(json.dumps({"seed": seed, "mode": mode, "mw": mw, "moves": moves, "phase": str(svc._cache[gid].state.phase), "turn": svc._cache[gid].state.turn,
                  "undos": undos, "restarts": restarts, "opp_in_turn": opp_in_turn, "maps": [p.map_id for p in svc._cache[gid].state.players],
                  "opp_kinds": {k: v for k, v in kinds.items() if k.startswith("opp:")}, "problems": dict(problems), "examples": examples}, default=str))
