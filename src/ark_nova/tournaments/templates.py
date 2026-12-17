"""The template library (docs/tournament_revamp_plan.md T9): one template per past tournament (tournament_configs/), to start a new tournament from and then edit.

A template is the tournament's settings and its stages, in order. A stage names a stage before it by its place in the list (`from: 0`, `sources: [{stage: 0, ...}]`),
as the admin's preview does; `MatchService.create_from_template` turns the places into the stage ids. `players` is the field the template was made for (the test
simulates a full run with that many players). Deadlines and the sign-up dates are not part of a template: they change with every edition.

Where a past tournament did something this platform does differently, the `note` says so (the hand-run checkpoints and contact persons are replaced by the
reminders and the players' own scheduling, plan section 8).
"""
import copy

ALT = {"alt": "replace"}                                                    # (the alternative maps 1a-8a in place of 1-8)
TIEBREAKERS = ["series_wins", "game_diff", "h2h", "sb_series"]


def _mirror(**kw):
    return {"type": "random_mirror", **kw}


def _sydney(random_bans=0, player_bans=0, ban_order=None, **kw):
    return {"type": "sydney", "random_bans": random_bans, "player_bans": player_bans, **({"ban_order": ban_order} if ban_order else {}), **kw}


def _league_to_top4(league_fmt, top_fmt, maps, standings, top_maps=None):
    return [{"name": "League", "type": "league", "config": {"format": league_fmt, "opponents": 4, "maps": maps, "standings": standings}},
            {"name": "Final Four", "type": "playoff", "config": {"from": 0, "top": 4, "format": top_fmt, "maps": top_maps or maps}}]


TEMPLATES = {
    "emu_s1": {
        "name": "Emu Friends Season 1", "players": 16,
        "settings": {"marine_worlds": False, "map_options": {"pack1": True}, "time_control": {"speed": "normal"}},
        "stages": [{"name": "Groups", "type": "round_robin", "config": {"format": "Bo1", "group_size": 8, "maps": _mirror(exclude=["10"])}},
                   {"name": "Knockout", "type": "playoff", "config": {"from": 0, "top": 4, "format": "Bo5", "maps": _mirror(exclude=["10"])}}],
        "note": "Rescue Station (10) is left out of the pool. The 4 map bans of the knockout have no equivalent with a mirrored random map: use a Sydney procedure for bans. The group size and the number going on were not in the rules: set them.",
    },
    "emu_s2": {
        "name": "Emu Friends Season 2", "players": 32,
        "settings": {"marine_worlds": False},
        "stages": [{"name": "Initial Stage", "type": "round_robin", "config": {"format": "Bo1", "group_size": 16, "maps": _mirror()}},
                   {"name": "Playoff", "type": "playoff", "config": {"from": 0, "top": 4, "format": "Bo3", "maps": _mirror()}}],
        "note": "Groups of 16, 15 games each. The three phases with deadlines and the contact person per group were for scheduling by hand: the reminders and the players' own times replace them. The later stages were not in the rules: a top-4 playoff stands in.",
    },
    "emu_s3": {
        "name": "Emu Friends Season 3", "players": 64,
        "settings": {"marine_worlds": False, "map_options": {"pack1": True, "alt": "include"}},
        "stages": [
            {"name": "Groups", "type": "round_robin", "config": {"format": "Bo3", "groups": 8,
                                                                  "maps": _sydney(player_bans=2, ban_order="1-2-1", first_banner="black", exclude=["10"]),
                                                                  "standings": {"points": "auto", "tiebreakers": ["game_diff", "h2h", "sb_series", "tiebreak_match", "coin"]}}},
            {"name": "Tiebreaks", "type": "tiebreak", "config": {"from": 0, "maps": _mirror(exclude=["10"])}},
            {"name": "Determination", "type": "determination", "config": {"from": 0, "ranks": [2, 3], "format": {"games": 5, "head_start": {"slot": "a", "wins": 1}},
                                                                            "maps": _sydney(player_bans=2, ban_order="1-2-1", first_banner="black", exclude=["10"])}},
            {"name": "Double elimination", "type": "double_elim", "config": {
                "sources": [{"stage": 0, "ranks": [1]}, {"stage": 2, "take": "winners"}], "format": "Bo5", "names": {"upper": "Upper", "lower": "Lower"},
                "formats": {"upper": "Bo5", "lower": "Bo3", "grand_final": {"games": 7, "head_start": {"slot": "a", "wins": 1}}},
                "maps": _sydney(player_bans=2, ban_order="1-2-1", first_banner="black", exclude=["10"])}}],
        "note": "8 groups of 8; the group winners and the winners of the #2 vs #3 determination matches (#2 starts 1-0) make the 16-player double elimination; the upper bracket's winner starts the Grand Final 1-0. The 3-of-7 checkpoint is replaced by the reminders. A time violation (replay on request) is an admin decision: void the game.",
    },
    "emu_s4": {
        "name": "Emu Friends Season 4", "players": 36,
        "settings": {"marine_worlds": True, "map_options": {"pack1": True, "pack2": True, "alt": "include"}, "first_player": "white"},
        "stages": [
            {"name": "Groups", "type": "round_robin", "config": {"format": "Bo3", "groups": 6, "maps": _sydney(random_bans=4, player_bans=2, ban_order="1-2-1")}},
            {"name": "Double elimination", "type": "double_elim", "config": {
                "sources": [{"stage": 0, "ranks": [1, 2, 3, 4]}], "format": "Bo5", "names": {"upper": "Perception", "lower": "Scavenging"},
                "formats": {"upper": "Bo5", "lower": "Bo3", "grand_final": {"games": 7, "head_start": {"slot": "a", "wins": 1}}},
                "maps": {"default": _sydney(player_bans=3, ban_order="1-2-2-1"), "lower": _sydney(random_bans=4, player_bans=2, ban_order="1-2-1")}}}],
        "note": "The top 4 of 6 groups make the 24-player double elimination; the best group winners get the byes. Bo3: 4 random bans + 2 each (1-2-1); Bo5 and the Grand Final: 3 bans each (1-2-2-1); White bans first and has the first turn of game 1. A time-out is a loss unless the admins see a server issue (void the game).",
    },
    "ostrich_feb_25": {
        "name": "Ostrich Cup (February 2025)", "players": 32,
        "settings": {"marine_worlds": False, "map_options": ALT},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {"format": "Bo3", "maps": _mirror()}}],
        "note": "A deadline per round (weekly): set them on the stage's rounds.",
    },
    "ostrich_mar_25": {
        "name": "Ostrich Cup (March 2025)", "players": 16,
        "settings": {"marine_worlds": True, "map_options": {**ALT, "pack1": True}},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {
            "format": "Bo3", "formats": {"final": "Bo5"},
            "maps": {"default": _sydney(player_bans=2, ban_order="1-2-1", first_banner="black", white="higher_seed", exclude=["10"]),
                     "final": _sydney(player_bans=1, first_banner="black", white="higher_seed", exclude=["10"])}}}],
        "note": "Seeded; the lower seed bans first (the higher seed is White). The pool is 1a-8a and 9.",
    },
    "ostrich_aug_25": {
        "name": "Ostrich Cup (August 2025)", "players": 16,
        "settings": {"marine_worlds": False, "map_options": ALT},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {"format": "Bo3", "maps": {"type": "fixed", "map": "7a"}}}],
    },
    "ostrich_sep_25": {
        "name": "Ostrich Cup (September 2025)", "players": 16,
        "settings": {"marine_worlds": False, "map_options": ALT},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {"format": "Bo3", "maps": _mirror()}}],
    },
    "ostrich_oct_25": {
        "name": "Ostrich Cup (October 2025)", "players": 16,
        "settings": {"marine_worlds": True, "map_options": ALT, "time_control": {"speed": "fast"}},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {"format": "Bo3", "maps": _mirror()}}],
    },
    "ostrich_nov_25": {
        "name": "Ostrich Cup (November 2025)", "players": 16,
        "settings": {"map_options": ALT, "time_control": {"speed": "fast"}},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {
            "format": "Bo3", "maps": _mirror(), "games": {"1": {"marine_worlds": False}, "2": {"marine_worlds": True}, "3": {"marine_worlds": "coin"}}}}],
        "note": "Game 1 base, game 2 Marine Worlds, game 3 by a coin flip that is shown when game 2 ends.",
    },
    "ostrich_dec_25": {
        "name": "Ostrich Cup (December 2025)", "players": 16,
        "settings": {"marine_worlds": True, "time_control": "none"},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {"format": "Bo3", "maps": _sydney(pool=["11", "12", "13", "14", "T1"])}}],
        "note": "Untimed. The final had a longer deadline: set it on the last round. (Friendly on BGA; every game here is rated.)",
    },
    "ostrich_jan_26": {
        "name": "Ostrich Cup (January 2026)", "players": 16,
        "settings": {"map_options": {**ALT, "pack1": True}, "time_control": {"speed": "fast"}},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {
            "format": "Bo3", "maps": _sydney(exclude=["10"]), "games": {"1": {"marine_worlds": False}, "2": {"marine_worlds": True}, "3": {"marine_worlds": "coin"}}}}],
        "note": "\"Sydney 2.0\" (tournament_configs/sydney_2.0.md): check its bans against the procedure. The pool is 1a-8a and 9.",
    },
    "ostrich_feb_26": {
        "name": "Ostrich Cup (February 2026)", "players": 16,
        "settings": {"marine_worlds": True},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {"format": "Bo3", "maps": {"type": "fixed", "map": "14"}}}],
        "note": "Every game on Lagoon (14).",
    },
    "ostrich_jul_26": {
        "name": "Ostrich League (July 2026)", "players": 12,
        "settings": {"marine_worlds": True, "map_options": {"pack1": True, "pack2": True, "alt": "include"}},
        "stages": _league_to_top4("Bo3", "Bo3", {"type": "darwin", "white": "balanced"}, {"points": "auto", "tiebreakers": TIEBREAKERS}, top_maps={"type": "darwin"}),
        "note": "Darwin without bans; the picks are made before the table, off the clock.",
    },
    "ostrich_aug_26": {
        "name": "Ostrich League (August 2026)", "players": 12,
        "settings": {"marine_worlds": True, "map_options": {"pack1": True, "pack2": True, "alt": "include"}, "rules": {"upgrade_order": ["build"]}},
        "stages": _league_to_top4("Bo3", "Bo3", _sydney(exclude=["9", "10"], white="balanced"), {"points": "auto", "tiebreakers": TIEBREAKERS}, top_maps=_sydney(exclude=["9", "10"])),
        "note": "The first upgrade must be Build (an engine rule: nothing else can be upgraded first). 9 and 10 are out of the pool.",
    },
    "ostrich_sep_26": {
        "name": "Ostrich League (September 2026)", "players": 12,
        "settings": {"marine_worlds": False, "map_options": {"pack2": True}},
        "stages": [{"name": "League", "type": "league", "config": {"format": "Bo2", "opponents": 4, "maps": {"type": "fixed", "map": "T1"},
                                                                      "standings": {"points": "games", "tiebreakers": ["series_wins", "h2h", "sb_series"]}}},
                   {"name": "Final Four", "type": "playoff", "config": {"from": 0, "top": 4, "format": "Bo3", "maps": {"type": "fixed", "map": "T1"}}, "settings": {"first_player": "white"}}],
        "note": "Bo2, one point per game; the first player of game 1 is drawn, then they alternate. In the Bo3 White goes first in game 1.",
    },
    "ostrich_oct_26": {
        "name": "Ostrich League (October 2026)", "players": 12,
        "settings": {"marine_worlds": True, "first_player": "white"},
        "stages": [{"name": "League", "type": "league", "config": {"format": "Bo2", "opponents": 4, "maps": _mirror(white="higher_seed"),
                                                                      "standings": {"points": "games", "tiebreakers": ["series_wins", "sb_game", "h2h"]}}},
                   {"name": "Final Four", "type": "playoff", "config": {"from": 0, "top": 4, "format": "Bo3", "maps": _mirror(white="higher_seed")}}],
        "note": "Sonneborn-Berger per game (a 1-1 counts once, a 2-0 twice); the higher seed is White.",
    },
    "ostrich_nov_26": {
        "name": "Ostrich League (November 2026)", "players": 12,
        "settings": {"marine_worlds": True},
        "stages": _league_to_top4("Bo2", "Bo3", _sydney(random_bans=2, player_bans=2, pool=["1a", "2a", "3a", "4a", "5a", "6a", "7a", "8a", "11", "12", "13", "14", "T1"]),
                                  {"points": "games", "tiebreakers": TIEBREAKERS}),
        "note": "2 random bans + 2 each (6 in all); the pool is 1a-8a, 11-14 and T1.",
    },
}


def listing() -> list:
    return [{"key": k, "name": v["name"], "players": v["players"], "stages": [{"name": s["name"], "type": s["type"]} for s in v["stages"]], "note": v.get("note", "")}
            for k, v in TEMPLATES.items()]


def get(key: str) -> dict:
    return copy.deepcopy(TEMPLATES[key])
