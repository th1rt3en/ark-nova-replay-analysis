"""Runs of draws of one player, for the player who is not the point of view (the viewer, `web/js/pov.js` `mergedAway`).

BGA logs the draws of an upgraded Cards action one per move. The opponent's hand is hidden, so for a viewer who follows the other player such a run is one step: the replay skips the
steps of the run but the last, the Log shows one line (`label_pov[viewer]` of the last step: "X draws 4 cards from the deck") under the number of the first move. The point of view of
the acting player keeps every step (the cards he drew are his to see one by one).

Only draws are merged. Digs, snaps and the takes in the reputation range never are: each of them changes the display, which is replenished step by step, and the money a mark pays is a step
of its own. A run is not merged either when the same action also takes a card in the reputation range (the steps around the run, draws, takes and replenishments of
the display, hold "X takes ... in reputation range from the display": 953650099 moves 200-203): the order of the deck draws and the take is part of what the player did, so every BGA
move stays a step (BGA logs a draw of several cards at once as one move, so its steps follow the player's own grouping). A draw that is the second half of a dig from the hand (the same move: "digs 1 card from their hand", then "draws 1 card from the deck", the Digging Cards action) does not
belong to a run of draws; the draws after it do.

Every step of a run gets `merge = {seat, kind, id, last, from}` (`from`: the first BGA move of the run); the last one also has `label`, the same text as its `label_pov[viewer]`.
Nothing is removed from the step list: forks, indices and the engine states stay as they are."""
from __future__ import annotations

import re

_DRAW_N = re.compile(r"draws (\d+) cards? from the deck$")


def _draws(step: dict, name: str, other_label: str | None) -> int | None:
    """How many cards the step "X draws ... from the deck" of the player `name` draws (the count is in the hidden text of the other point of view), None for any other step."""
    text = str(step.get("label") or "").strip()
    if "·" in text or not text.startswith(name + " ") or not text.endswith(" from the deck") or " draws " not in text:
        return None
    for t in (other_label, text):
        m = _DRAW_N.search(t or "")
        if m:
            return int(m.group(1))
    return None


def _after_dig(steps: list, i: int) -> bool:
    """The step is the second half of a dig in the same BGA move (Digging Cards: "X digs 1 card from their hand", then "X draws 1 card from the deck")."""
    return i > 0 and steps[i - 1].get("move_id") == steps[i].get("move_id") and " digs " in str(steps[i - 1].get("label") or "")


# A take within the reputation range: BGA words it "X takes A in reputation range from the display"; the viewer, the fork and the live log say "X takes A from reputation range"
# (owner 2026-12-11: every mode). `reword_take` turns BGA's line into ours; the checks here accept both.
_TAKE_RANGE = re.compile(r"\b(takes .+?) in reputation range from the display\b")


def reword_take(text):
    """BGA's "X takes A in reputation range from the display" in our words: "X takes A from reputation range" (any other text unchanged)."""
    return _TAKE_RANGE.sub(r"\1 from reputation range", text) if isinstance(text, str) else text


def _takes(step: dict, name: str) -> bool:
    """The step "X takes ... from reputation range" (BGA: "X takes ... in reputation range from the display") of the player `name`."""
    text = str(step.get("label") or "")
    return text.startswith(name + " takes ") and (" in reputation range" in text or " from reputation range" in text)


def _replenish(step: dict) -> bool:
    return str(step.get("label") or "").startswith("The display is replenished")


def _with_take(steps: list, group: list, name: str, hidden) -> bool:
    """The block of draws / takes / replenishments around the run (same turn) holds a take in the reputation range."""
    ctx = _ctx(steps[group[0]])
    for start, step in ((group[0] - 1, -1), (group[-1] + 1, 1)):
        x = start
        while 0 <= x < len(steps) and _ctx(steps[x]) == ctx:
            if _takes(steps[x], name):
                return True
            if not (_replenish(steps[x]) or _draws(steps[x], name, hidden(x)) is not None):
                break
            x += step
    return False


def _ctx(step: dict):
    return step["state"].get("turn_context")


def mark_merges(steps: list, names: list) -> int:
    """Marks the runs (see the module text); returns how many there are."""
    runs = 0
    i, n = 0, len(steps)
    hidden = lambda x, seat: (steps[x].get("label_pov") or [None, None])[1 - seat]          # (the text of the other player's point of view)
    while i < n:
        st = steps[i]
        seat = next((s for s, nm in enumerate(names) if nm and str(st.get("label") or "").startswith(nm + " ")), None)
        if seat is None or len(names) != 2 or st["state"].get("phase") == "setup" or _after_dig(steps, i):
            i += 1
            continue
        count = _draws(st, names[seat], hidden(i, seat))
        if count is None:
            i += 1
            continue
        group, total = [i], count
        j = i + 1
        while j < n and _ctx(steps[j]) == _ctx(steps[i]) and not _after_dig(steps, j):
            c = _draws(steps[j], names[seat], hidden(j, seat))
            if c is None:
                break
            group.append(j)
            total += c
            j += 1
        if len(group) < 2:
            i += 1
            continue
        if _with_take(steps, group, names[seat], lambda x: hidden(x, seat)):
            i = group[-1] + 1
            continue
        label = f"{names[seat]} draws {total} card{'' if total == 1 else 's'} from the deck"
        first = min(int(steps[x].get("move_from", steps[x]["move_id"])) for x in group)
        runs += 1
        for x in group:
            steps[x]["merge"] = {"seat": seat, "kind": "draw", "id": runs, "last": x == group[-1], "from": first}
        last = steps[group[-1]]
        last["merge"]["label"] = label
        pov = list(last.get("label_pov") or [None, None])
        pov[1 - seat] = label
        last["label_pov"] = pov
        i = group[-1] + 1
    return runs
