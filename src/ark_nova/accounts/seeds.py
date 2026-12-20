"""Where a new account's starting Elo comes from: the BGA players of the BigQuery index (docs/accounts_plan.md, "Signup and the BGA Elo copy").

`by_id(bga_player_id)` returns the BGA player of that id (the name of its latest game and its latest `post_match_elo`), or None: the player types their BGA player id at
signup (owner 2026-12-18; before, signup matched the username against BGA's names). The production index reads the small table `bga_player_elo` (one row per name and id,
`scripts/setup_bga_player_elo.py`, rebuilt every day by a BigQuery scheduled query); scanning the view on every signup would read about 340 MB.
The starting Elo is the current BGA Elo or the peak BGA Elo minus 100, whichever is higher (`BgaPlayer.start_elo`; the colleague's rule, written on the signup form).
"""
from dataclasses import dataclass
from typing import Iterable, Optional, Protocol


@dataclass(frozen=True)
class BgaPlayer:
    bga_player_id: str
    name: str
    elo: float                        # post_match_elo of that player's latest game
    arena: Optional[int] = None       # (no longer copied: the daily table reads only what the seed needs)
    games: int = 0
    last_game_at: str = ""            # (no longer copied, see `arena`)
    peak_elo: Optional[float] = None  # the highest post_match_elo of the player's games (None: not known, the current Elo counts alone)
    as_of: str = ""                   # when the table was built (the BGA games up to then)

    @property
    def start_elo(self) -> float:
        """The rating an account seeded from this player starts at: the current Elo or the peak minus PEAK_MARGIN, whichever is higher."""
        return max(self.elo, (self.peak_elo - PEAK_MARGIN) if self.peak_elo is not None else self.elo)


PEAK_MARGIN = 100.0


class BgaSeedIndex(Protocol):
    def by_id(self, bga_player_id: str) -> Optional[BgaPlayer]: ...


class NoSeeds:
    """No BGA data configured: every name is a new player."""

    def by_id(self, bga_player_id):
        return None


class ListSeedIndex:
    def __init__(self, players: Iterable[BgaPlayer]):
        self._by_id: dict[str, BgaPlayer] = {}
        for p in sorted(players, key=lambda p: p.last_game_at):               # (a renamed player has a row per name: the latest one wins)
            self._by_id[p.bga_player_id] = p

    def by_id(self, bga_player_id):
        return self._by_id.get(str(bga_player_id))


class BigQuerySeedIndex:
    def __init__(self, table: str):
        self._table = table
        self._client = None

    def by_id(self, bga_player_id):
        from google.cloud import bigquery                              # the `gcp` extra

        self._client = self._client or bigquery.Client()
        config = bigquery.QueryJobConfig(query_parameters=[bigquery.ScalarQueryParameter("id", "STRING", str(bga_player_id))])
        rows = list(self._client.query(f"SELECT * FROM `{self._table}` WHERE bga_player_id = @id", job_config=config).result())          # (*: the table of before 2026-12-21 has no peak_elo / as_of, one row per name)
        if not rows:
            return None
        r = dict(max(rows, key=lambda x: (dict(x).get("last_table_id") or 0, str(dict(x).get("last_game_at") or ""))))
        when = r.get("as_of") or r.get("last_game_at")
        return BgaPlayer(str(r["bga_player_id"]), r["player"], float(r["elo"]), None, int(r.get("games") or 0), "",
                         float(r["peak_elo"]) if r.get("peak_elo") is not None else None, when.isoformat() if hasattr(when, "isoformat") else str(when or ""))
