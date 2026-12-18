"""Where a new account's starting Elo comes from: the BGA players of the BigQuery index (docs/accounts_plan.md, "Signup and the BGA Elo copy").

`by_id(bga_player_id)` returns the BGA player of that id (the name of its latest game and its latest `post_match_elo`), or None: the player types their BGA player id at
signup (owner 2026-12-18; before, signup matched the username against BGA's names). The production index reads the small table `bga_player_elo` (one row per name and id,
`scripts/setup_bga_player_elo.py`); scanning the view on every signup would read about 370 MB.
"""
from dataclasses import dataclass
from typing import Iterable, Optional, Protocol


@dataclass(frozen=True)
class BgaPlayer:
    bga_player_id: str
    name: str
    elo: float                        # post_match_elo of that player's latest game
    arena: Optional[int] = None
    games: int = 0
    last_game_at: str = ""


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
        rows = list(self._client.query(f"SELECT bga_player_id, player, elo, arena_rating, games, last_game_at FROM `{self._table}` WHERE bga_player_id = @id ORDER BY last_game_at DESC LIMIT 1", job_config=config).result())
        if not rows:
            return None
        r = rows[0]
        return BgaPlayer(str(r["bga_player_id"]), r["player"], float(r["elo"]), r["arena_rating"], int(r["games"] or 0), r["last_game_at"].isoformat() if r["last_game_at"] else "")
