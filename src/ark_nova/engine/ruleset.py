"""Rulesets: engine rule flags that change a game (docs/custom_rulesets_plan.md, foundation; docs/tournament_revamp_plan.md T8).

A ruleset is a small JSON block in `GameConfig.rules`, given by `new_game(options["rules"])` and normalized here; empty = the standard game, and an empty ruleset changes
nothing the engine does. It travels inside the state, so the stateless server, a reload and a replay of the record all play by it. Its id (`ruleset_id`) is a hash of the
normalized block, shown with the game and kept in the record.

The flags so far (both about upgrading the action cards, so `bonuses.upgradable` is the one place that reads them: every source of an upgrade (reputation 5, the
conservation 2 choice, the partner zoo / university bonuses of the association board, the upgrade placement bonuses, map 11's third worker, Ark960 bonuses) asks it):
- `upgrade_order`: a list of action cards whose upgrades must come first, in that order (`["build"]` = the first upgrade must be Build, `["build", "animals"]`: Build,
  then Animals). While the order is not done an upgrade can only go to the first card of the list that is not upgraded yet; nothing else is offered, and an action
  that names another card is refused. Then the upgrades are free as usual.
- `no_upgrade`: action cards that cannot be upgraded in this game. If nothing is left, an upgrade effect is skipped, as when every card is upgraded already. Cards
  in `no_upgrade` keep their printed rules: with Cards there, reputation stays capped at 9 for the whole game (`bonuses.reputation_cap`).
"""
import hashlib
import json

ACTION_CARDS = ("animals", "build", "cards", "sponsors", "association")
FLAGS = ("upgrade_order", "no_upgrade")
NAMES = {"animals": "Animals", "build": "Build", "cards": "Cards", "sponsors": "Sponsors", "association": "Association"}


class RulesetError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def _cards(raw, flag: str) -> list:
    if not isinstance(raw, list) or not raw:
        raise RulesetError("bad_rules", f"{flag} is a list of action cards: {', '.join(ACTION_CARDS)}.")
    out = []
    for c in raw:
        c = str(c).strip().lower() if isinstance(c, str) else c
        if c not in ACTION_CARDS:
            raise RulesetError("bad_rules", f"{flag}: {c!r} is not an action card ({', '.join(ACTION_CARDS)}).")
        if c in out:
            raise RulesetError("bad_rules", f"{flag} names {NAMES[c]} twice.")
        out.append(c)
    return out


def normalize(raw) -> dict:
    """The checked ruleset ({} = the standard game). Raises RulesetError (the linter: unknown flags, unknown cards, a card that is both forced and forbidden)."""
    if raw is None or raw == {}:
        return {}
    if not isinstance(raw, dict):
        raise RulesetError("bad_rules", "The rules are an object: {upgrade_order: [...], no_upgrade: [...]}.")
    unknown = set(raw) - set(FLAGS)
    if unknown:
        raise RulesetError("bad_rules", f"Unknown rule {sorted(unknown)[0]!r}: the rules are {', '.join(FLAGS)}.")
    out = {}
    for flag in FLAGS:
        if raw.get(flag) not in (None, []):
            out[flag] = _cards(raw[flag], flag)
    both = set(out.get("upgrade_order", [])) & set(out.get("no_upgrade", []))
    if both:
        raise RulesetError("bad_rules", f"{NAMES[sorted(both)[0]]} cannot be both a forced and a forbidden upgrade.")
    return out


def ruleset_id(rules: dict) -> str:
    """'' for the standard game, else R + 10 hex digits of the normalized block."""
    if not rules:
        return ""
    return "R" + hashlib.sha256(json.dumps(rules, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:10]


def allowed_upgrades(rules: dict, p, candidates: list) -> list:
    """Of the action cards the player could upgrade (`candidates`, level I cards), the ones the rules let them upgrade now."""
    if not rules:
        return candidates
    level = {c.type: c.level for c in p.action_cards}
    for t in rules.get("upgrade_order") or []:
        if level.get(t, 1) < 2:                                   # (the first card of the order that is not upgraded yet is the only choice)
            return [t] if t in candidates else []
    banned = set(rules.get("no_upgrade") or [])
    return [t for t in candidates if t not in banned]


def describe(rules: dict) -> list:
    """The rules in words, one line each (the setup banner, the tournament page)."""
    out = []
    order = rules.get("upgrade_order") or []
    if order:
        out.append("Upgrades: " + ", then ".join(NAMES[t] for t in order) + (" first" if len(order) == 1 else ", before any other") + ".")
    if rules.get("no_upgrade"):
        out.append("Cannot be upgraded: " + ", ".join(NAMES[t] for t in rules["no_upgrade"]) + ".")
    return out
