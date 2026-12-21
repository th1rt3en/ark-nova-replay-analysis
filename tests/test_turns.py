"""Live play: the turn waits for a confirm and can be taken back (engine/turns.py)."""
import copy
import random

from ark_nova.engine.actions import Action
from ark_nova.engine.game import IllegalAction, apply, legal_actions, new_game
from ark_nova.engine.state import Phase

REWIND = ("undo_last", "restart_turn")


def _game(seed=1, confirm=True, mw=False):
    return new_game({"game_mode": "random-mirrored", "marine_worlds_flag": mw, "confirm_turns": confirm}, ["1", "2"], seed)


def _step(st, rng, kinds=None, avoid=REWIND):
    """One random legal move that is not one of `avoid` (None when the engine has nothing or hits an unwritten rule)."""
    acts = [a for a in legal_actions(st) if a.kind not in avoid and (kinds is None or a.kind in kinds)]
    if not acts:
        return None
    a = rng.choice(acts)
    try:
        return a, apply(st, a)
    except NotImplementedError:
        return None


def test_the_turn_waits_for_the_confirm_and_then_passes():
    rng = random.Random(3)
    st = _game()
    seen_confirm = 0
    for _ in range(600):
        was = (st.active_player, st.turn)
        r = _step(st, rng)
        if r is None:
            break
        a, st = r
        if st.prompt is not None and st.prompt.kind == "confirm_turn":
            seen_confirm += 1
            assert (st.active_player, st.turn) == was or a.kind == "confirm_turn"     # nothing has passed: the same player, the same turn
            assert st.phase in (Phase.TURN, Phase.FINAL_TURNS)
            assert any(x.kind == "confirm_turn" and x.player == st.prompt.player for x in legal_actions(st))
            nxt = apply(st, next(x for x in legal_actions(st) if x.kind == "confirm_turn"))
            assert nxt.turn == st.turn + 1 and nxt.active_player == 1 - st.active_player and nxt.checkpoint is None or nxt.checkpoint["actions"] == []
            st = nxt
    assert seen_confirm >= 5


def test_undo_gives_back_exactly_the_state_before_the_last_move_and_restart_the_turn_start():
    rng = random.Random(4)
    st = _game(seed=2)
    history = [st]                                                                       # the states since the turn's checkpoint (the last one is the current state)
    undone = restarted = 0
    for _ in range(900):
        offered = {a.kind: a for a in legal_actions(st) if a.kind in REWIND}
        roll = rng.random()
        if offered and roll < 0.25:
            if "undo_last" in offered and (roll < 0.15 or "restart_turn" not in offered):
                back = apply(st, offered["undo_last"])
                history.pop()
                assert back.to_dict() == history[-1].to_dict()
                st = back
                undone += 1
            else:
                back = apply(st, offered["restart_turn"])
                assert back.to_dict() == history[0].to_dict()
                st = back
                history = [st]
                restarted += 1
            continue
        r = _step(st, rng)
        if r is None:
            break
        st = r[1]
        if st.checkpoint is not None and st.checkpoint["actions"] == []:           # a checkpoint was just made: the turn start or an irreversible move
            history = [st]
        else:
            history.append(st)
    assert undone >= 3 and restarted >= 2


def test_taking_back_twice_goes_back_two_moves():
    rng = random.Random(7)
    st = _game(seed=3)
    states = [st]
    for _ in range(400):
        offered = [a for a in legal_actions(st) if a.kind == "undo_last"]
        if offered and len(st.checkpoint["actions"]) >= 2:
            first = apply(st, offered[0])
            second = apply(first, next(a for a in legal_actions(first) if a.kind == "undo_last")) if first.checkpoint["actions"] else first
            assert first.to_dict() == states[-2].to_dict()
            assert second.to_dict() == states[-3].to_dict() or not first.checkpoint["actions"]
            return
        r = _step(st, rng)
        if r is None:
            break
        st = r[1]
        states.append(st)
    raise AssertionError("no turn with two reversible moves was found")


def test_a_move_that_draws_cards_cannot_be_taken_back():
    rng = random.Random(5)
    st = _game(seed=6)
    for _ in range(900):
        r = _step(st, rng, kinds=None)
        if r is None:
            break
        a, nxt = r
        if len(nxt.main_deck) != len(st.main_deck):
            assert nxt.checkpoint["actions"] == []                                # the draw is the new checkpoint
            assert not [x for x in legal_actions(nxt) if x.kind in REWIND]
            return
        st = nxt
    raise AssertionError("no move drew a card")


def test_a_replay_game_is_unchanged():
    rng = random.Random(8)
    st = _game(confirm=False)
    for _ in range(300):
        assert not [a for a in legal_actions(st) if a.kind in REWIND + ("confirm_turn",)]
        r = _step(st, rng)
        if r is None:
            break
        st = r[1]
        assert st.checkpoint is None and (st.prompt is None or st.prompt.kind != "confirm_turn")


def test_only_the_player_whose_turn_it_is_can_take_it_back_and_only_when_there_is_something_to_take_back():
    st = _game(seed=9)
    rng = random.Random(1)
    while not st.checkpoint or not st.checkpoint["actions"]:
        r = _step(st, rng)
        assert r is not None
        st = r[1]
    offered = [a for a in legal_actions(st) if a.kind in REWIND]
    assert {a.player for a in offered} == {st.active_player}
    bogus = type(offered[0])(1 - st.active_player, "undo_last", {})
    try:
        apply(st, bogus)
    except IllegalAction:
        pass
    else:
        raise AssertionError("the other player could take the turn back")


def test_a_state_never_shares_its_prompt_with_the_dict_it_was_built_from():
    """The bug self-play found: `from_dict` handed the prompt's lists to the state, so a later move changed the checkpoint it came from and an undo failed."""
    from ark_nova.engine.state import GameState
    st = _game(seed=1)
    d = st.to_dict()
    snapshot = json_copy(d)
    rebuilt = GameState.from_dict(d)
    rebuilt.prompt.args["probe"] = ["x"]
    rebuilt.checkpoint = {"state": d, "actions": []} if rebuilt.checkpoint is None else rebuilt.checkpoint
    assert d == snapshot


def json_copy(x):
    import json
    return json.loads(json.dumps(x))


def test_undo_survives_moves_that_change_the_prompt_in_place():
    """Level II animals: the prompt lists the animals played so far and is changed in place by every animal; taking the turn back must not keep them."""
    rng = random.Random(36)
    st = _game(seed=36)
    for _ in range(2600):
        acts = legal_actions(st)
        if not acts:
            break
        plain = [a for a in acts if a.kind not in REWIND]
        rewind = [a for a in acts if a.kind in REWIND]
        a = rng.choice(rewind if rewind and (rng.random() < 0.04 or not plain) else plain)
        st = apply(st, a)                                                                   # (the seed that used to end in an IllegalAction at an undo)
    assert True


def test_random_games_never_end_in_a_position_without_a_move():
    """The dead ends self-play found: no place for a bonus building, an empty draw pile with cards in the discard pile, an animals action with nothing to play,
    a Hire Association task without a worker left (seeds 129, 192, 128, 928 and 540)."""
    for seed, mw, mode in ((129, False, "random-mirrored"), (192, False, "random-mirrored"), (128, False, "random-mirrored"), (928, True, "free-select"), (540, True, "random-mirrored")):
        rng = random.Random(seed)
        st = new_game({"game_mode": mode, "marine_worlds_flag": mw, "confirm_turns": True}, ["1", "2"], seed)
        for _ in range(4000):
            acts = legal_actions(st)
            if st.phase is Phase.OVER:
                break
            assert acts, f"seed {seed}: no move at prompt {st.prompt.kind if st.prompt else None}"
            plain = [a for a in acts if a.kind not in REWIND]
            rewind = [a for a in acts if a.kind in REWIND]
            st = apply(st, rng.choice(rewind if rewind and (rng.random() < 0.04 or not plain) else plain))


def _until_both_discard(seed=1, kinds=("break_discard",)):
    """A random game up to the first position in which both players have a discard to make."""
    rng = random.Random(seed)
    st = _game(seed=seed)
    for _ in range(3000):
        pr = st.prompt
        if pr is not None and pr.kind == "effects":
            who = {e.get("player") for e in pr.args["pending"] if e["kind"] in kinds}
            if who == {0, 1}:
                return st
        acts = legal_actions(st)
        plain = [a for a in acts if a.kind not in REWIND]
        st = apply(st, rng.choice(plain or acts))
    raise AssertionError("no position with two discards")


def test_both_players_discard_at_once_and_each_sees_their_own_discard():
    from ark_nova.live import projection
    st = _until_both_discard()
    views = projection.views(st)
    assert views["0"]["view"]["to_act"] == views["1"]["view"]["to_act"] == [0, 1]
    for seat in (0, 1):
        d = views[str(seat)]["decision"]
        assert d["options"]["seat"] == seat and d["options"]["discard"]["count"] == st.players[seat].hand.__len__() - __import__("ark_nova.engine.breaks", fromlist=["x"]).hand_limit(st.players[seat])
        assert {a["player"] for a in d["actions"]} == {seat}
    # one player discards: the other one is waited for, and a move made on the older position is still taken
    first = next(a for a in legal_actions(st) if a.player == 1 and a.kind == "choose_effect")
    second = next(a for a in legal_actions(st) if a.player == 0 and a.kind == "choose_effect")
    after = apply(st, first)
    from ark_nova.live.service import simultaneous_match
    again = simultaneous_match(after, second)
    assert again is not None and again.player == 0 and again.args["cards"] == second.args["cards"]
    assert any(a == again for a in legal_actions(after))
    done = apply(after, again)
    assert done.prompt is None or done.prompt.kind != "effects" or not [e for e in done.prompt.args["pending"] if e["kind"] == "break_discard"]


def test_a_move_on_an_old_position_is_refused_outside_the_simultaneous_prompts():
    from ark_nova.live.service import simultaneous_match
    rng = random.Random(3)
    st = _game(seed=3)
    while st.phase is Phase.SETUP:
        st = apply(st, rng.choice(legal_actions(st)))
    act = next(a for a in legal_actions(st) if a.kind == "choose_action_card")
    assert simultaneous_match(st, act) is None


def test_the_engines_own_statistics_add_up_and_a_taken_back_move_leaves_none():
    """`GameState.stats` (engine/gamestats.py): the points of the sources are the score; undo and restart take the numbers back with the state; a concession ends the game."""
    from ark_nova.engine import gamestats
    rng = random.Random(11)
    st = _game(seed=11)
    for _ in range(1500):
        acts = legal_actions(st)
        if st.phase is Phase.OVER or not acts:
            break
        plain = [a for a in acts if a.kind not in REWIND]
        rewind = [a for a in acts if a.kind in REWIND]
        if rewind and rng.random() < 0.1:
            st = apply(st, rewind[0])                                  # (the checkpoint state holds its own stats: a move taken back leaves none)
            assert [sum(s["points"].values()) for s in st.stats] == [x - s["start"] for x, s in zip(gamestats.scores(st), st.stats)]
            continue
        st = apply(st, rng.choice(plain or acts))
        assert [sum(s["points"].values()) for s in st.stats] == [x - s["start"] for x, s in zip(gamestats.scores(st), st.stats)]
    assert sum(s["turns"] for s in st.stats) > 5 and sum(sum(s["actions"].values()) for s in st.stats) > 5
    over = apply(st, Action(st.active_player, "concede", {})) if st.phase is not Phase.OVER else st
    assert over.phase is Phase.OVER and over.prompt is None
    if st.phase is not Phase.OVER:
        assert over.result.conceded == st.active_player and over.result.winner == 1 - st.active_player and over.result.scores == gamestats.scores(st)
    try:
        apply(over, Action(0, "concede", {}))
    except IllegalAction:
        pass
    else:
        raise AssertionError("a finished game cannot be conceded")


def test_the_player_who_concedes_loses_even_with_the_higher_score():
    import copy
    rng = random.Random(2)
    st = _game(seed=2)
    while st.phase is Phase.SETUP:
        st = apply(st, rng.choice(legal_actions(st)))
    st = copy.deepcopy(st)
    st.players[0].appeal, st.players[1].appeal = 40, 5
    over = apply(st, Action(0, "concede", {}))                       # seat 0 leads by far and gives up
    assert over.result.scores[0] > over.result.scores[1]
    assert over.result.winner == 1 and over.result.conceded == 0
    st.players[0].appeal = st.players[1].appeal = 7                    # equal scores: still no tie
    assert apply(st, Action(1, "concede", {})).result.winner == 0


def test_a_reveal_effect_is_activated_first_and_the_choice_can_be_taken_back():
    import copy
    from ark_nova.engine import game, turns
    from ark_nova.engine.actions import Action
    from ark_nova.engine.state import Prompt
    s = game.new_game({"confirm_turns": True}, ["a", "b"], 3)
    e = {"kind": "reveal", "x": 3, "filter": "sponsor", "optional": False, "source": "A000"}
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [e], "resume": {"kind": "end", "seat": 0}})
    from ark_nova.engine import effects
    from ark_nova.engine.state import Phase
    s.phase = Phase.TURN
    acts = [a for a in effects.legal(s, s.players[0]) if a.kind == "choose_effect"]
    assert acts == [Action(0, "choose_effect", {"index": 0, "reveal": True})]          # (no choice before the cards are shown)
    after = game.apply(s, acts[0])
    assert after.prompt.args["pending"][0].get("revealed") and len(after.main_deck) == len(s.main_deck)
    assert turns.irreversible(s, acts[0], after)                                       # (the player learns the cards)
    keeps = [a for a in effects.legal(after, after.players[0]) if a.kind == "choose_effect"]
    assert keeps and all("keep" in a.args for a in keeps)
    gone = copy.deepcopy(after)
    del gone.main_deck[:3]
    assert turns.irreversible(after, keeps[0], gone) == ""                              # (the choice among them is not)


def test_the_animals_action_cannot_be_chosen_in_live_play_without_an_animal_to_play():
    from ark_nova.engine import game
    s = game.new_game({"confirm_turns": True}, ["a", "b"], 4)
    while s.prompt.kind != "choose_action_card":
        s = game.apply(s, game.legal_actions(s)[0])
    s.players[s.prompt.player].hand = [c for c in s.players[s.prompt.player].hand if not c.startswith("A")]
    types = {a.args["type"] for a in game.legal_actions(s) if a.kind == "choose_action_card"}
    assert "animals" not in types and "cards" in types


def test_the_turns_player_never_takes_back_the_other_players_choice_or_a_peek_at_hidden_cards():
    """Live play audit (4 December 2026): a Restart took back the other player's scoring card discard, and opening Adapt / Horse Whisperer listed the scoring cards to draw /
    the animals in the discard pile while the move could still be taken back. Now: everything a turn can take back is the turn player's own, the other seat's decisions
    and the effects that show hidden cards end the undo."""
    from ark_nova.engine import turns
    from ark_nova.engine.state import GameState
    seen = {"other": 0, "showing": 0, "rewind": 0}
    for seed in (5, 8):
        rng = random.Random(seed)
        st = _game(seed=seed, mw=True)
        for _ in range(2500):
            if st.phase is Phase.OVER:
                break
            acts = legal_actions(st)
            if not acts:
                break
            rew = [a for a in acts if a.kind in REWIND]
            a = rng.choice(rew) if rew and rng.random() < 0.15 else rng.choice([x for x in acts if x.kind not in REWIND + ("concede",)] or acts)
            try:
                nxt = apply(st, a)
            except NotImplementedError:
                break
            if a.kind in REWIND:
                seen["rewind"] += 1
                other = st.players[1 - st.checkpoint.get("seat", st.active_player)]          # (the player who takes back is the checkpoint's: in a break the one whose income it is)
                assert sorted(nxt.players[other.seat].endgame_hand) == sorted(other.endgame_hand) and sorted(nxt.players[other.seat].hand) == sorted(other.hand)
            st = nxt
            cp = st.checkpoint
            if cp is None or st.phase not in turns.PLAYING:
                continue
            owner = cp.get("seat", st.active_player)                                                     # (the turn's player; in a break the one whose income it is)
            assert all(int(x["player"]) == owner for x in cp["actions"]), cp["actions"]                    # nothing of the other seat can be taken back
            if cp["actions"]:
                born = turns._new_effects(GameState.from_dict(cp["state"]), st)
                before_cp = [e for e in (GameState.from_dict(cp["state"]).prompt.args.get("pending") or []) if e.get("revealed")] if GameState.from_dict(cp["state"]).prompt is not None and GameState.from_dict(cp["state"]).prompt.kind == "effects" else []
                shown_now = [e for e in ((st.prompt.args.get("pending") or []) if st.prompt is not None and st.prompt.kind == "effects" else []) if e.get("kind") in turns.SHOWING_EFFECTS and e.get("revealed")]
                assert len(shown_now) <= len([e for e in before_cp if e.get("kind") in turns.SHOWING_EFFECTS]), shown_now          # an Adapt / search whose cards are shown: the reveal is not behind the take-back point
                assert not [e for e in born if e.get("player") is not None and e.get("player") != owner
                            and not (e.get("kind") == "pilfer" and not e.get("started"))], born          # (a Pilfering not started yet is the turn player's move to make: owner 2026-12-21)
            pend = (st.prompt.args.get("pending") or []) if st.prompt is not None and st.prompt.kind == "effects" else []
            seen["other"] += any(e.get("player") not in (None, st.active_player) for e in pend)
            seen["showing"] += any(e.get("kind") in turns.SHOWING_EFFECTS for e in pend)
    assert seen["rewind"] > 20 and seen["other"] > 0, seen


def test_while_revealed_cards_wait_for_the_choice_nothing_else_reads_the_draw_pile():
    """Live audit (4 December 2026): an animal with two Hunters; the second could be revealed while the first waited for its choice, both showed the same top card, and once
    the first had kept it the second listed the next card, never revealed (a peek the player could take back). Now the open choice comes first."""
    from ark_nova.engine import game
    from ark_nova.engine.state import Prompt
    s = game.new_game({"confirm_turns": True}, ["a", "b"], 3)
    s.phase = Phase.TURN
    h2 = {"kind": "reveal", "x": 2, "filter": "any", "optional": False, "source": "A000", "player": 0}
    h1 = {"kind": "reveal", "x": 1, "filter": "any", "optional": False, "source": "A000", "player": 0}
    s.prompt = Prompt(kind="effects", player=0, args={"pending": [h2, h1, {"kind": "take", "source": "bonus", "optional": False, "player": 0}], "resume": {"kind": "end", "seat": 0}})
    first = [a for a in legal_actions(s) if a.player == 0]
    assert Action(0, "choose_effect", {"index": 0, "reveal": True}) in first and Action(0, "choose_effect", {"index": 1, "reveal": True}) in first
    after = apply(s, Action(0, "choose_effect", {"index": 0, "reveal": True}))
    left = [a for a in legal_actions(after) if a.player == 0]
    assert left and all(a.kind in REWIND or (a.kind == "choose_effect" and a.args.get("index") == 0 and "keep" in a.args) for a in left), left
    assert {a.args["keep"] for a in left if a.kind == "choose_effect"} <= set(after.main_deck[:2])           # (only the two cards that were shown)
    kept = apply(after, next(a for a in left if a.kind == "choose_effect"))
    assert Action(0, "choose_effect", {"index": 0, "reveal": True}) in legal_actions(kept)                   # (then the other Hunter reveals the next cards)


def test_a_players_break_income_can_be_taken_back_but_not_a_draw():
    """Owner, 5 December 2026 (fork, sandbox and live play): each player's break income has its own checkpoint. Undo / Restart are that player's (not only the
    turn's player's), Restart goes back to the income as it was laid out, a draw from the deck stays (it cannot be taken back), and the break's checkpoint ends with it."""
    from ark_nova.engine import turns
    seen = {"income": 0, "undone": 0, "deck": 0}
    for seed in (5, 8, 13):
        rng = random.Random(seed)
        st = _game(seed=seed, mw=True)
        for _ in range(3000):
            if st.phase is Phase.OVER:
                break
            acts = legal_actions(st)
            if not acts:
                break
            seat = turns._income_seat(st)
            if seat is not None and st.checkpoint is not None and st.checkpoint.get("break"):
                seen["income"] += 1
                assert st.checkpoint["seat"] == seat
                inc = [a for a in acts if a.player == seat and a.kind == "choose_effect" and str(a.args.get("apply", "")).startswith("income_")]
                if inc and not turns.irreversible(st, inc[0], after := apply(st, inc[0])) and after.checkpoint is not None and after.checkpoint.get("break"):          # (the last income of the break ends it: nothing to take back then)
                    rew = [a for a in legal_actions(after) if a.kind in REWIND]
                    assert {a.player for a in rew} == {seat} and len(rew) == 2, rew                # Undo / Restart, the income player's
                    back = apply(after, next(a for a in rew if a.kind == "restart_turn"))
                    from ark_nova.engine.state import GameState
                    start = GameState.from_dict(st.checkpoint["state"])                         # (Restart: the income as it was laid out, every income taken since then back)
                    assert back.players[seat].money == start.players[seat].money and [e.get("kind") for e in back.prompt.args["pending"]] == [e.get("kind") for e in start.prompt.args["pending"]]
                    assert back.checkpoint.get("break") and back.checkpoint["seat"] == seat
                    seen["undone"] += 1
                deck = [a for a in acts if a.player == seat and a.kind == "take_cards" and a.args.get("mode") == "deck"]
                if deck:
                    after = apply(st, deck[0])
                    assert not [a for a in legal_actions(after) if a.kind in REWIND] or turns.rewind(after, next(a for a in legal_actions(after) if a.kind == "restart_turn")).rng == after.rng
                    seen["deck"] += 1
            if st.checkpoint is not None and st.checkpoint.get("break"):
                assert turns._in_break(st)                                                     # (dropped when the break is over)
            rew = [a for a in acts if a.kind in REWIND]
            a = rng.choice(rew) if rew and rng.random() < 0.1 else rng.choice([x for x in acts if x.kind not in REWIND + ("concede",)] or acts)
            try:
                st = apply(st, a)
            except NotImplementedError:
                break
    assert seen["income"] > 3 and seen["undone"] > 0, seen



def _effect_state(pending, confirm=True, seed=3):
    from ark_nova.engine import game
    from ark_nova.engine.state import Prompt
    s = game.new_game({"confirm_turns": confirm}, ["a", "b"], seed)
    s.phase = Phase.TURN
    s.prompt = Prompt(kind="effects", player=0, args={"pending": pending, "resume": {"kind": "end", "seat": 0}})
    return s


def _reveal(s):
    """The only legal move of an effect that shows its cards first: the reveal; it cannot be taken back. Returns the state after it."""
    from ark_nova.engine import turns
    acts = [a for a in legal_actions(s) if a.kind == "choose_effect"]
    assert acts == [Action(0, "choose_effect", {"index": 0, "reveal": True})], acts          # (no card is named before the reveal)
    after = apply(s, acts[0])
    assert after.prompt.args["pending"][0].get("revealed")
    return acts[0], after


def test_adapt_horse_whisperer_scavenging_show_their_cards_with_a_move_of_their_own_and_the_choice_can_be_taken_back():
    """Owner (7 December 2026): playing the animal (or the bonus) that brings Adapt, Resistance, Horse Whisperer or Scavenging can be taken back; the move that shows
    the cards cannot (as Perception / Hunter / Scuba Dive); the choice among them can. Games played in the page only: a replay keeps BGA's order (no reveal move)."""
    from ark_nova.engine import effects, turns
    for confirm in (True, False):
        if not confirm:
            s = _effect_state([{"kind": "adapt", "source": "map12", "player": 0, "optional": False, "draw": 2, "n": 2}], confirm)
            assert not any(a.args.get("reveal") for a in legal_actions(s))                     # (a replay: no reveal move, the discard at once)
            continue
        s = _effect_state([{"kind": "adapt", "source": "map12", "player": 0, "optional": False, "draw": 2, "n": 2}], confirm)
        rv, after = _reveal(s)
        assert turns.irreversible(s, rv, after)
        acts = [a for a in legal_actions(after) if a.kind == "choose_effect" and a.args.get("discard")]
        assert acts and turns.irreversible(after, acts[0], apply(after, acts[0])) == ""            # the discard
        res = _effect_state([{"kind": "adapt", "source": "A000", "player": 0, "optional": False, "draw": 2, "n": 1, "keep_hand": True}], confirm)
        rv, after = _reveal(res)
        acts = [a for a in legal_actions(after) if a.kind == "choose_effect" and a.args.get("discard")]
        assert acts and turns.irreversible(after, acts[0], apply(after, acts[0])) == ""            # Resistance
        sc = _effect_state([{"kind": "scavenge", "source": "A000", "x": 2, "optional": False}], confirm)
        sc.main_discard = list(sc.main_deck[:5]); del sc.main_deck[:5]
        rv, after = _reveal(sc)
        assert len(after.prompt.args["pending"][0]["cards"]) == 2 and len(after.main_discard) == 3 and turns.irreversible(sc, rv, after)
        keep = [a for a in legal_actions(after) if a.kind == "choose_effect"]
        assert keep and turns.irreversible(after, keep[0], apply(after, keep[0])) == ""          # Scavenging: the keep
        hw = _effect_state([{"kind": "search_discard", "source": "S000", "optional": False}], confirm)
        hw.main_discard = [c for c in hw.main_deck if effects._is_pet(c)][:2]
        rv, after = _reveal(hw)
        assert turns.irreversible(hw, rv, after)
        take = [a for a in legal_actions(after) if a.kind == "choose_effect"]
        assert take and turns.irreversible(after, take[0], apply(after, take[0])) == ""        # Horse Whisperer: the take
        none = _effect_state([{"kind": "search_discard", "source": "S000", "optional": False}], confirm)
        none.main_discard = [c for c in none.main_deck if not effects._is_pet(c)][:3]
        assert [a.kind for a in legal_actions(none) if a.kind in ("choose_effect", "skip_effect")] == ["choose_effect"]          # (no pet: the skip only after the reveal, it would tell)
        # the effect appearing (the animal played) does not end the undo
        base = _effect_state([{"kind": "gain", "res": "money", "n": 1, "optional": False, "source": "A000"}], confirm)
        for kind in ("adapt", "scavenge", "search_discard", "assertion"):
            opened = copy.deepcopy(base)
            opened.prompt.args["pending"].append({"kind": kind, "source": "A000", "player": 0, "optional": False})
            assert turns.irreversible(base, Action(0, "choose_effect", {"index": 0}), opened) == "", kind


def test_assertion_shows_its_projects_with_a_move_of_its_own_which_ends_the_undo_only_when_the_opponent_holds_a_base_project():
    from ark_nova.engine import turns
    s = _effect_state([{"kind": "assertion", "source": "A000", "optional": False}])
    held = s.base_projects_unused.pop(0); s.players[1].hand.append(held)
    rv, after = _reveal(s)
    assert "Assertion" in turns.irreversible(s, rv, after)
    take = [a for a in legal_actions(after) if a.kind == "choose_effect"]
    assert take and turns.irreversible(after, take[0], apply(after, take[0])) == ""
    s2 = _effect_state([{"kind": "assertion", "source": "A000", "optional": False}])
    rv, after = _reveal(s2)
    assert turns.irreversible(s2, rv, after) == ""                                     # (the opponent holds no base project: nothing to give away)


def test_a_notepad_token_can_be_used_while_the_turn_waits_for_its_confirm():
    """BGA lets a token be used up to the Confirm (937181556 turn 215): the effect comes back to the Confirm and the turn has not passed (a fork's Confirm gate, 9 December 2026)."""
    from ark_nova.engine.state import Token
    rng = random.Random(3)
    st = _game()
    for _ in range(900):
        r = _step(st, rng)
        if r is None:
            break
        st = r[1]
        if st.prompt is not None and st.prompt.kind == "confirm_turn":
            break
    assert st.prompt.kind == "confirm_turn"
    seat, turn = st.prompt.player, st.turn
    p = st.players[seat]
    assert not [a for a in legal_actions(st) if a.kind == "use_token"]
    w = next(t for t in p.tokens if t.type == "worker" and t.location.startswith("supply_"))
    w.location = "association_1"
    p.tokens.append(Token(id=99999, type="bonus-extra-shift", location="notepad"))
    use = [a for a in legal_actions(st) if a.kind == "use_token" and a.player == seat]
    assert [a.args for a in use] == [{"token": "bonus-extra-shift"}]
    assert not [a for a in legal_actions(st) if a.kind == "use_token" and a.player != seat]            # (the other player has no token at all, and never at someone else's Confirm)
    st = apply(st, use[0])
    for _ in range(6):                                                                  # (the worker comes back: one choice, then the Confirm is there again)
        if st.prompt.kind == "confirm_turn":
            break
        st = apply(st, [a for a in legal_actions(st) if a.player == seat and a.kind not in REWIND][0])
    assert st.prompt.kind == "confirm_turn" and st.prompt.player == seat and st.turn == turn and st.active_player == seat
    assert next(t for t in st.players[seat].tokens if t.id == w.id).location != "association_1" and not any(t.type == "bonus-extra-shift" for t in st.players[seat].tokens)
    assert apply(st, next(a for a in legal_actions(st) if a.kind == "confirm_turn")).turn == turn + 1


def test_in_a_fork_or_the_sandbox_the_other_seats_decision_does_not_end_the_undo():
    """Forks and the sandbox (`GameConfig.one_player`, owner 2026-12-09): one person plays both seats, so the move that opens the other seat's scoring card discard and the
    other seat's own discard are no irreversible moves (no warning, Undo / Restart stay); live play keeps them irreversible (the test above)."""
    from ark_nova.engine import turns
    seen = {"other_in_cp": 0, "opened": 0}
    for seed in (5, 8, 11, 13):                                                  # (random games: the seeds only need to reach both cases; more seeds since the play changed, 2026-12-10)
        rng = random.Random(seed)
        st = _game(seed=seed, mw=True)
        st.config.one_player = True
        for _ in range(2500):
            if st.phase is Phase.OVER:
                break
            step = _step(st, rng, avoid=REWIND + ("concede",))
            if step is None:
                break
            a, nxt = step
            reason = turns.irreversible(st, a, nxt)
            assert reason not in ("it is the other player's choice", "the other player has to decide now"), reason
            if st.checkpoint is not None and any(e.get("player") not in (None, st.checkpoint.get("seat")) for e in turns._new_effects(st, nxt)):
                seen["opened"] += 1
            st = nxt
            cp = st.checkpoint
            if cp is not None and st.phase in turns.PLAYING and any(int(x["player"]) != cp.get("seat", st.active_player) for x in cp["actions"]):
                seen["other_in_cp"] += 1
    assert seen["opened"] > 0 and seen["other_in_cp"] > 0, seen
