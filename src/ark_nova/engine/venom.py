"""Venom and Constriction tokens on action cards (rules given by the user).

Venom X (animal): if the other player has more appeal than the player who activates it, they get a Venom token on their action cards at
strength 1 (and 2 for Venom 2). A player who performs an action with a Venom card (or puts it back for an X token) loses that token; if they
removed a token this turn they owe nothing, otherwise they pay 2 money before the turn ends when any Venom token is left on any of their cards
(at any time of the turn; BGA's logs show that nothing is blocked while it is unpaid, so `blocked()` is always False and the 2 money are taken at the end of the action or of the turn). Constriction: if the other player is ahead in appeal and in conservation points, their cards at strength 5 and 4 get a token, if
only in one of them the card at strength 5; a card with a token has 2 less strength, the token goes when the action is performed (or put back)
and at the break. A game played in the page (`state.played`, owner 2026-12-22) asks for the full 2 money: a move that cannot be taken back is refused while the player could not
pay after it (`stopped`), and a turn that cannot pay has no Confirm (`unpaid`), only Undo / Restart. Putting a card back with Clever does not remove tokens. `ActionCardState.tokens` holds the tokens.
"""
import heapq
import itertools
import pickle

from ark_nova.engine.state import Phase, played

VENOM_COST = 2
CONSTRICTION_PENALTY = 2


def _tracks():
    from ark_nova.engine import tracks
    return tracks


def _g():
    from ark_nova.engine import game
    return game


def _paid(state, seat: int, n: int) -> None:
    """Counts what was paid for Venom (`stats[seat]["venom_paid"]`; a refund counts back): the live log (live/bgalog.py) writes a line when it moves."""
    if n:
        from ark_nova.engine import gamestats
        gamestats.count(state, seat, "venom_paid", n)


def count(p, kind: str) -> int:
    return sum(c.tokens.count(kind) for c in p.action_cards)


def due(p) -> bool:
    """The player still has to pay for Venom this turn."""
    return not p.flags.get("venom_removed") and not p.flags.get("venom_paid") and count(p, "Venom") > 0


def can_pay(state, p) -> bool:
    """The "pay Venom" button: at any time of the player's own turn, like a sale at the Commercial Harbor; payment is only required before the turn ends,
    unless a Venom token is removed during it (808330821 turn 58: paid in the first action of two, kept when the second removed the token)."""
    return (state.active_player == p.seat and count(p, "Venom") > 0 and not p.flags.get("venom_paid") and not p.flags.get("venom_removed")
            and p.money >= VENOM_COST)


def pay_now(state, seat: int) -> None:
    p = state.players[seat]
    if not can_pay(state, p):
        raise _g().IllegalAction("there is no Venom to pay now")
    p.flags.pop("venom_owed", None)
    _g()._gain(state, seat, money=-VENOM_COST)
    _paid(state, seat, VENOM_COST)
    p.flags["venom_paid"] = 1                                  # (a chosen payment is final: the token removed later takes nothing back)
    p.flags.pop("venom_early", None)


def blocked(state, seat: int) -> bool:
    """Drawing cards from the deck is never blocked by an unpaid Venom: BGA let a player with 1 money draw (839471673 turn 57, 820888770 turn 35) and took the
    2 money only at the end of the turn, after the card was sold for money."""
    return False


def settle(state, seat: int) -> None:
    """Commit the payment of Venom before an irreversible action (the money is taken at the end of the action; with less money the player pays what is left)."""
    p = state.players[seat]
    if due(p):
        p.flags["venom_paid"] = 1                              # (the payment is committed; BGA takes the money when the action is over)
        p.flags["venom_owed"] = 1


def remove_tokens(p, card, owner_paid: bool = True, state=None) -> None:
    """The action of this card is performed (or put back for an X token): its Venom and Constriction tokens go. At the end of a Hypnosis the
    tokens of the opponent's card go too, without counting as the owner's Venom removal (`owner_paid` False)."""
    if "Venom" in card.tokens and owner_paid:
        if state is not None and played(state.config) and p.flags.pop("venom_owed", None):
            p.flags.pop("venom_paid", None)                       # (committed by a draw but not paid yet: a token removed in the turn, nothing is owed)
        if p.flags.pop("venom_early", None) and state is not None:
            _g()._gain(state, p.seat, money=VENOM_COST)           # the payment of the first action was early: the turn removed a token after all, nothing is owed
            _paid(state, p.seat, -VENOM_COST)
            p.flags.pop("venom_paid", None)
        p.flags["venom_removed"] = 1
    card.tokens = [t for t in card.tokens if t not in ("Venom", "Constriction")]


def strength_penalty(card) -> int:
    return CONSTRICTION_PENALTY * card.tokens.count("Constriction")


def end_of_action(state, seat: int) -> None:
    """The action is over: Venom that is still due is paid now when the player can (BGA does not wait for an extra action that follows); with less than
    2 money the payment waits for the end of the turn, after the player has sold cards for money (839471673 turn 57)."""
    p = state.players[seat]
    if (p.flags.get("venom_owed") or due(p)) and p.money >= VENOM_COST:
        p.flags.pop("venom_owed", None)
        p.flags["venom_early"] = 1                               # (an extra action of this turn that removes a Venom token takes the payment back: 844027463 turn 34)
        _g()._gain(state, seat, money=-VENOM_COST)
        _paid(state, seat, VENOM_COST)
        p.flags["venom_paid"] = 1


def finish_turn(state, seat: int) -> None:
    """End of the player's turn: pay for Venom that is still due. A player with less than 2 money who can still sell cards at the Commercial Harbor
    (map 4) pays after the sale (`pay_late`, 839471673 turn 57)."""
    p = state.players[seat]
    if p.flags.pop("venom_owed", None) or due(p):
        if p.money < VENOM_COST and p.map_id in ("4", "4a") and p.hand:
            p.flags["venom_late"] = 1
        else:
            n = min(VENOM_COST, p.money)
            _g()._gain(state, seat, money=-n)
            _paid(state, seat, n)
    p.flags.pop("venom_removed", None)
    p.flags.pop("venom_paid", None)
    p.flags.pop("venom_early", None)


def pay_late(state, seat: int) -> None:
    p = state.players[seat]
    if p.flags.pop("venom_late", None):
        n = min(VENOM_COST, p.money)
        _g()._gain(state, seat, money=-n)
        _paid(state, seat, n)


def _attacked(card) -> bool:
    return "Venom" in card.tokens or "Constriction" in card.tokens


def give_venom(state, seat: int, n: int) -> None:
    """Venom n by `seat`: the other player gets a token on their cards at strength 1 (and 2) when they are ahead on appeal.
    In a game played in the page a card holds one attack token, Venom or Constriction: a card that is hit and has one gets nothing, the token does not move on (owner 2026-12-22)."""
    me, other = state.players[seat], state.players[1 - seat]
    start = (state.current_action or {}).get("appeal_start")            # the appeal when the action began: what the animal gains itself does not count (105 logged Venoms)
    mine, theirs = (start[seat], start[1 - seat]) if start else (me.appeal, other.appeal)
    if theirs > mine and not _tracks().is_protected(other.appeal) and "S225" not in other.sponsors:
        if played(state.config):
            hit = [c for c in other.action_cards[:n] if not _attacked(c)]
        else:
            hit = [c for c in other.action_cards[:2] if "Venom" not in c.tokens][:n]          # (only the two cards at strength 1 and 2 can carry one, a card one token: a second Venom of the same turn goes on the next card, 671283576 turn 55, 771466733 turn 56)
        for card in hit:
            card.tokens.append("Venom")


def give_constriction(state, seat: int) -> None:
    me, other = state.players[seat], state.players[1 - seat]
    if _tracks().is_protected(other.appeal) or "S225" in other.sponsors:                            # below 5 appeal a player is protected
        return
    late = (state.current_action or {}).get("late_appeal", 0) if seat == state.active_player else 0          # (BGA logs the Explorer's gains after the Constriction of the same animal: 664979088 turn 36)
    ahead = (other.appeal > me.appeal - late) + (other.conservation > me.conservation)    # (the appeal now: the animal's own appeal and the sponsors' triggers are effects of their own that the player may resolve first)
    for card in other.action_cards[::-1][:ahead]:                       # the cards at strength 5, then 4
        if played(state.config) and _attacked(card):                    # (one attack token per card, see `give_venom`)
            continue
        card.tokens.append("Constriction")


def clear_at_break(state) -> None:
    """Every token on the action cards goes at the break (BGA: 'All tokens are removed from player cards'), Multiplier tokens too."""
    for p in state.players:
        p.tokens = [t for t in p.tokens if not t.location.startswith("actionCard_")]
        for c in p.action_cards:
            c.tokens = []


# ---- a game played in the page: Venom has to be paid in full (owner 2026-12-22, C2 of the audit) ----------------------

SEARCH = 60               # moves tried before the search for a way to pay gives up (then the move counts as one without a way); was 400: up to 5 s for one check, the answers were the same in 1,957 positions
PLACES = 12               # building places looked at per position (those that cover a bonus first)
PICKS = 4                 # ways to discard looked at per position; also the answers of the other player


def owes(p) -> bool:
    """Venom is due this turn and its 2 money were not taken yet (also when a draw has committed the payment)."""
    return not p.flags.get("venom_removed") and bool(p.flags.get("venom_owed") or due(p))


def _own_turn(state, seat: int) -> bool:
    return (played(state.config) and state.phase in (Phase.TURN, Phase.FINAL_TURNS) and state.active_player == seat
            and (state.current_action or {}).get("type") != "break")


def _settled(state, seat: int) -> bool:
    """Nothing is due, or the 2 money are there (or come for certain with what is left of the turn: a sale of any card of the hand)."""
    p = state.players[seat]
    if not _own_turn(state, seat) or not owes(p) or p.money >= VENOM_COST:
        return True
    if not p.hand:
        return False
    if _g().harbor_ready(state, seat):
        return True
    pr = state.prompt
    return pr is not None and any(e.get("kind") == "sell" and e.get("player", pr.player) == seat for e in pr.args.get("pending") or [])


def _hide(state, seat: int, known: set) -> None:
    """The cards the player did not know before the move leave the hand: what is drawn never decides whether a move is stopped (else the button would tell what lies in the deck)."""
    p = state.players[seat]
    p.hand = [c for c in p.hand if c in known]


def known_cards(state, seat: int) -> set:
    p = state.players[seat]
    return set(p.hand) | set(p.stored) | {c for c in state.display if c}


def _moves(state, seat: int, known: set) -> tuple:
    """(the player's moves worth a look, the other player's). Taking the turn back is no way to pay; a card not known before is never played."""
    from ark_nova.engine.board import placement_entries
    from ark_nova.engine.build_action import footprint
    pr = state.prompt
    pending = (pr.args.get("pending") or []) if pr is not None else []
    mine, other, places, picks = [], [], [], 0
    for a in _g().legal_actions(state):
        if a.kind in ("undo_last", "restart_turn", "confirm_turn"):
            continue
        if a.player != seat:
            if len(other) < PICKS:
                other.append(a)
            continue
        i = a.args.get("index", -1)
        plays = a.kind.startswith("play_") or (a.kind == "choose_effect" and isinstance(i, int) and 0 <= i < len(pending) and pending[i].get("kind") == "marketing")
        if plays and a.args.get("card") and a.args["card"] not in known:
            continue
        if a.kind == "discard_cards":
            picks += 1
            if picks > PICKS:
                continue
        if a.kind == "place_building":
            places.append(a)
        else:
            mine.append(a)
    if len(places) > PLACES:
        spots = {(e["x"], e["y"]) for e in placement_entries(state.players[seat])}
        places.sort(key=lambda a: -sum(c in spots for c in footprint(a.args["type"], a.args["x"], a.args["y"], a.args["rotation"])))
        places = places[:PLACES]
    return mine + places, other


def _key(state, seat: int) -> bytes:
    p = state.players[seat]
    return pickle.dumps(repr((state.prompt, state.current_action, p, state.display, [(c.type, c.tokens) for c in state.players[1 - seat].action_cards])))


def can_settle(state, seat: int, known: set, seen: set | None = None, depth: int = 0) -> bool:
    """Whether the player has a certain way to a turn that can be confirmed: nothing due, or 2 money. A search through the moves that are left in the turn, the ones with
    the most money first. Luck does not count: cards that come from the deck are not used (`_hide`), the other player's answers must all leave a way."""
    if _settled(state, seat):
        return True
    from ark_nova.engine.game import IllegalAction, apply
    seen = set() if seen is None else seen
    state.checkpoint = None                                       # (`state` is the search's own copy; Undo is no way to pay, and copying the checkpoint with every move took most of the time)
    _hide(state, seat, known)
    order = itertools.count()
    heap, looked = [(-state.players[seat].money, next(order), state)], 0
    while heap:
        _, _, st = heapq.heappop(heap)
        try:
            mine, other = _moves(st, seat, known)
        except NotImplementedError:
            continue
        if not mine and other and depth < 3:                      # (the other player decides now: every answer must leave a way)
            after = []
            for a in other:
                try:
                    after.append(apply(st, a))
                except (IllegalAction, NotImplementedError):
                    continue
            if after and all(can_settle(x, seat, known, set(), depth + 1) for x in after):
                return True
            continue
        for a in mine:
            looked += 1
            if looked > SEARCH:
                return False
            try:
                new = apply(st, a)
            except (IllegalAction, NotImplementedError):
                continue
            if new.active_player != seat or new.turn != st.turn:
                continue
            if _settled(new, seat):
                return True
            _hide(new, seat, known)
            k = _key(new, seat)
            if k not in seen:
                seen.add(k)
                heapq.heappush(heap, (-new.players[seat].money, next(order), new))
    return False


def _most(state, action) -> int:
    """The most a move can cost when that is known without making it, else a high number."""
    if action.kind == "place_building":
        from ark_nova.engine import build_action, map_rules
        return 0 if (state.prompt is not None and state.prompt.kind == "effects") else build_action.cost(action.args["type"]) + 3 + (99 if state.players[action.player].map_id == "BDW3" else 0)
    return 0 if action.kind in ("take_cards", "discard_cards", "sponsor_break", "skip_effect", "unstore", "harbor_sell", "t1_discard", "skip_action") else 999


def _other_decides(state, seat: int) -> bool:
    """The other player has a decision open (the scoring card discard of both players at 8 conservation points): their answer can make every move of the player final at any moment."""
    if state.config.one_player or state.prompt is None:
        return False
    return any(e.get("player") not in (None, seat) and not (e.get("kind") == "pilfer" and not e.get("started")) for e in state.prompt.args.get("pending") or [])


def stopped(state, acts: list) -> list:
    """The moves refused because the player could not pay for Venom after them: those that cannot be taken back and leave no certain way to 2 money or to removing a Venom
    token in this turn. Moves that can be taken back stay: the player may go below 2 money and earn it back, or take the turn back. While the other player has a decision open
    (`_other_decides`) no move counts as one that can be taken back."""
    from ark_nova.engine import turns
    from ark_nova.engine.game import IllegalAction, apply
    seat = state.active_player
    if not played(state.config) or state.prompt is None or state.prompt.kind == "confirm_turn" and state.players[seat].money >= VENOM_COST:
        return []
    p = state.players[seat]
    if not _own_turn(state, seat) or not owes(p):
        return []
    out, seen, known = [], set(), known_cards(state, seat)
    for a in acts:
        if a.player != seat or a.kind in ("undo_last", "restart_turn", "confirm_turn", "choose_action_card") or p.money - _most(state, a) >= VENOM_COST:
            continue
        try:
            after = apply(state, a)
        except (IllegalAction, NotImplementedError):
            continue
        if _settled(after, seat) or not (turns.irreversible(state, a, after) or _other_decides(after, seat)):
            continue
        if after.active_player == seat and after.turn == state.turn and can_settle(after, seat, known, seen):
            continue
        out.append(a)
    if out and not _way_back(state, seat):                        # (never a player without a way: a fork taken in the middle of a turn that cannot pay any more)
        return []
    return out


def _way_back(state, seat: int) -> bool:
    """From here, or from where Undo leads to, the turn can still be paid for."""
    from ark_nova.engine.state import GameState, clone
    cp = state.checkpoint
    undo = cp is not None and bool(cp.get("actions")) and not cp.get("break")
    start = (cp["state"].get("prompt") or {}) if undo else {}
    if undo and start.get("kind") == "choose_action_card" and not start.get("args") and not cp["state"].get("current_action"):
        return True                                               # (the start of the turn: the card with the token is used or put back for an X token, with 5 X tokens the Sponsors action breaks for money)
    if can_settle(clone(state), seat, known_cards(state, seat)):
        return True
    if not undo:
        return False
    st = GameState.from_dict(clone(cp["state"]))
    return can_settle(st, seat, known_cards(st, seat))


def unpaid(state) -> bool:
    """The turn waits for its Confirm, the 2 money for Venom are due and not there: no Confirm. Only while the player has another way (`_way_back`)."""
    pr = state.prompt
    if pr is None or pr.kind != "confirm_turn" or not _own_turn(state, pr.player):
        return False
    p = state.players[pr.player]
    return owes(p) and p.money < VENOM_COST and _way_back(state, pr.player)


def at_confirm(state) -> None:
    """The turn waits for its Confirm and money came in there (a sale at the Commercial Harbor, a sponsor played with a token): Venom is paid now."""
    pr = state.prompt
    if pr is not None and pr.kind == "confirm_turn" and _own_turn(state, pr.player) and owes(state.players[pr.player]):
        end_of_action(state, pr.player)
