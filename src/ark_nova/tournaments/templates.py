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


# One template per distinct format (owner 2026-12-17: the past configs that differ only in what the wizard's later steps set, such as Marine Worlds, the clock or one
# map, are one template). `based_on` = the past tournaments of tournament_configs/ it covers; the note says how they differed.
# `players`: how many play; with `open_signup` (Ostrich Owlympics: nobody knows in advance how many sign up) it is only an example for the checks and the wizard
# leaves "Players expected" empty.
TEMPLATES = {
    "knockout": {
        "name": "Knockout", "players": 16, "open_signup": True, "based_on": ["Ostrich Owlympics Feb, Aug, Sep, Oct, Dec 2025", "Ostrich Owlympics Feb 2026"],
        "settings": {"marine_worlds": False, "map_options": ALT},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {"format": "Bo3", "maps": _mirror()}}],
        "note": "Single elimination, Bo3, the same random map for both. The past ones changed only the maps (one fixed map: 7a in Aug 2025, Lagoon in Feb 2026; "
                "Sydney without bans on Map Pack 2 in Dec 2025), Marine Worlds and the clock (fast in Oct 2025, untimed in Dec 2025). Set a deadline per round on the stage.",
    },
    "knockout_seeded_bans": {
        "name": "Seeded knockout with bans", "players": 16, "open_signup": True, "based_on": ["Ostrich Owlympics Mar 2025"],
        "settings": {"marine_worlds": True, "map_options": {**ALT, "pack1": True}},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {
            "format": "Bo3", "formats": {"final": "Bo5"},
            "maps": {"default": _sydney(player_bans=2, ban_order="1-2-1", first_banner="black", white="higher_seed", exclude=["10"]),
                     "final": _sydney(player_bans=1, first_banner="black", white="higher_seed", exclude=["10"])}}}],
        "note": "Seeded; the higher seed is White and the lower seed bans first (2 bans each, 1-2-1; 1 each in the Bo5 final). The pool is 1a-8a and 9.",
    },
    "knockout_mw_by_game": {
        "name": "Knockout, Marine Worlds by game", "players": 16, "open_signup": True, "based_on": ["Ostrich Owlympics Nov 2025", "Ostrich Owlympics Jan 2026"],
        "settings": {"map_options": {**ALT, "pack1": True}, "time_control": {"speed": "fast"}},
        "stages": [{"name": "Knockout", "type": "single_elim", "config": {
            "format": "Bo3", "maps": _sydney(exclude=["10"]), "games": {"1": {"marine_worlds": False}, "2": {"marine_worlds": True}, "3": {"marine_worlds": "coin"}}}}],
        "note": "Game 1 without Marine Worlds, game 2 with it, game 3 by a coin flip shown when game 2 ends. Jan 2026 used Sydney on 1a-8a and 9 (as here), Nov 2025 a mirrored random map.",
    },
    "groups_playoff": {
        "name": "Groups, then a playoff", "players": 16, "based_on": ["Emu Cup Season 1", "Emu Cup Season 2"],
        "settings": {"marine_worlds": False, "map_options": {"pack1": True}},
        "stages": [{"name": "Groups", "type": "round_robin", "config": {"format": "Bo1", "group_size": 8, "maps": _mirror(exclude=["10"])}},
                   {"name": "Playoff", "type": "playoff", "config": {"from": 0, "top": 4, "format": "Bo5", "maps": _mirror(exclude=["10"])}}],
        "note": "Bo1 round robin groups, then the top 4 play Bo5. Season 1 had groups of 8 and 4 bans in the knockout (use Sydney for bans); Season 2 groups of 16 and a Bo3 playoff.",
    },
    "groups_determination_double_elim": {
        "name": "Groups, determination, double elimination", "players": 64, "based_on": ["Emu Cup Season 3"],
        "settings": {"marine_worlds": False, "map_options": {"pack1": True, "alt": "include"}, "policies": {"time_out": "claim_or_replay"}},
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
        "note": "8 groups of 8; the group winners and the winners of the #2 vs #3 determination matches (#2 starts 1-0) make the 16-player double elimination; the upper bracket's "
                "winner starts the Grand Final 1-0. A player whose opponent runs out of time may ask for a replay.",
    },
    "groups_double_elim": {
        "name": "Groups, then double elimination", "players": 36, "based_on": ["Emu Cup Season 4"],
        "settings": {"marine_worlds": True, "map_options": {"pack1": True, "pack2": True, "alt": "include"}, "first_player": "white"},
        "stages": [
            {"name": "Groups", "type": "round_robin", "config": {"format": "Bo3", "groups": 6, "maps": _sydney(random_bans=4, player_bans=2, ban_order="1-2-1")}},
            {"name": "Double elimination", "type": "double_elim", "config": {
                "sources": [{"stage": 0, "ranks": [1, 2, 3, 4]}], "format": "Bo5", "names": {"upper": "Perception", "lower": "Scavenging"},
                "formats": {"upper": "Bo5", "lower": "Bo3", "grand_final": {"games": 7, "head_start": {"slot": "a", "wins": 1}}},
                "maps": {"default": _sydney(player_bans=3, ban_order="1-2-2-1"), "lower": _sydney(random_bans=4, player_bans=2, ban_order="1-2-1")}}}],
        "note": "The top 4 of 6 groups make the 24-player double elimination; the best group winners get the byes. Bo3: 4 random bans + 2 each (1-2-1); Bo5 and the Grand Final: "
                "3 bans each (1-2-2-1); White bans first and has the first turn of game 1.",
    },
    "league_bo3_top4": {
        "name": "League (Bo3), then a Final Four", "players": 12, "open_signup": True, "based_on": ["Ostrich Owlympics Jul 2026", "Ostrich Owlympics Aug 2026"],
        "settings": {"marine_worlds": True, "map_options": {"pack1": True, "pack2": True, "alt": "include"}},
        "stages": _league_to_top4("Bo3", "Bo3", {"type": "darwin", "white": "balanced"}, {"points": "auto", "tiebreakers": TIEBREAKERS}, top_maps={"type": "darwin"}),
        "note": "4 opponents each, every player White in half of their series, Darwin without bans. Aug 2026 used Sydney without 9 and 10 and the house rule \"upgrade Build first\".",
    },
    "league_bo2_top4": {
        "name": "League (Bo2, a point per game), then a Final Four", "players": 12, "open_signup": True, "based_on": ["Ostrich Owlympics Sep 2026", "Ostrich Owlympics Oct 2026", "Ostrich Owlympics Nov 2026"],
        "settings": {"marine_worlds": True},
        "stages": _league_to_top4("Bo2", "Bo3", _sydney(random_bans=2, player_bans=2, pool=["1a", "2a", "3a", "4a", "5a", "6a", "7a", "8a", "11", "12", "13", "14", "T1"]),
                                  {"points": "games", "tiebreakers": TIEBREAKERS}),
        "note": "4 opponents each, a point per game won. Nov 2026: 2 random bans + 2 each on 1a-8a, 11-14 and T1 (as here); Sep 2026 every game on T1 without Marine Worlds; "
                "Oct 2026 a mirrored random map, the higher seed White, Sonneborn-Berger per game.",
    },
}


def listing() -> list:
    return [{"key": k, "name": v["name"], "players": v["players"], "open_signup": v.get("open_signup", False), "stages": [{"name": s["name"], "type": s["type"]} for s in v["stages"]], "note": v.get("note", ""),
             "based_on": v.get("based_on", [])}
            for k, v in TEMPLATES.items()]


def get(key: str) -> dict:
    return copy.deepcopy(TEMPLATES[key])
