"""Series played on BGA (docs/tournament_bga_play.md): a tournament, stage, round or series with the setting `venue: "bga"` has its games played on Board Game Arena; a
player of the game (or an admin) reports each game here by its BGA table, the other player confirms it, and the series, the standings and the brackets go on as with
the games played on the site.

- `report_bga`: the table (its link or its number) and who won. When the table index knows the table (`bga_lookup`, the same index the replays read) and both players
  were at it and the index says who won, the result counts at once (`verified`); else it waits for the other player (`answer_bga`: confirm, or dispute: the admins
  settle it), and a report nobody answered counts after CONFIRM_HOURS (`tick`). An admin's report counts at once and may correct a game that has a result.
- A table counts once in a tournament. A game on BGA changes no rating here (BGA rates it).
- Players without an account (the archive, `archive.py`) are BGA player ids: their names come from the tournament's `players`, and a player who later signs up with that
  BGA id gets the history (the account id is the BGA id).
"""
import re
import time
from typing import Optional

VENUES = ("site", "bga")
CONFIRM_HOURS = 48
NAMES_TTL = 120.0                         # seconds the names of the players without an account are kept (they change only by an import)


def _err(status, code, message):
    from ark_nova.tournaments.service import TournamentError
    return TournamentError(status, code, message)


def parse_table(raw) -> str:
    """A BGA table from a link (boardgamearena.com/table?table=123, /gamereview?table=123, /10/arknova?table=123) or a number."""
    s = str(raw or "").strip()
    m = re.search(r"[?&]table=(\d{4,12})\b", s) or re.fullmatch(r"#?(\d{4,12})", s)
    if not m:
        raise _err(422, "bad_table", "Give the BGA table: its link (boardgamearena.com/table?table=123456789) or its number.")
    return m.group(1)


def bga_url(table: str) -> str:
    return f"https://boardgamearena.com/table?table={table}"


def lookup_from_index(index):
    """`bga_lookup` from the table index (`storage/index.py`): {players: [BGA ids], maps: {id: map}, winner: id | None}, or None when the table is not indexed.
    The winner is the one player whose Elo went up (None for an unrated table or a tie: then the other player confirms)."""
    def look(table: str) -> Optional[dict]:
        rec = index.find(int(table))
        if rec is None or not rec.player_maps:
            return None
        ups = [p for p, d in (rec.elo_changes or {}).items() if d and d > 0]
        return {"players": [str(p) for p in rec.player_maps], "maps": {str(k): v for k, v in rec.player_maps.items()}, "winner": str(ups[0]) if len(ups) == 1 else None}
    return look


def logged_from(index, contributions=None):
    """`logged_tables` from the table index and the kept uploads: (table ids) -> the set of them that have a log (one batch query each, see
    `BigQueryIndex.logged_among`; an index without the batch is asked table by table, as the dev server's sample logs)."""
    def logged(ids) -> set:
        ids = {int(t) for t in ids}
        if hasattr(index, "logged_among"):
            found = set(index.logged_among(ids))
        else:
            found = {t for t in ids if (rec := index.find(t)) is not None and rec.logged}
        rest = ids - found
        if rest and contributions is not None and getattr(contributions, "enabled", False):
            found |= contributions.kept_among(rest)
        return found
    return logged


def _results(obj, out: list) -> None:
    """Every game result in a view (a dict with `replay_url` and `game_id`), wherever it sits."""
    if isinstance(obj, dict):
        if "replay_url" in obj and "game_id" in obj:
            out.append(obj)
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _results(v, out)
    elif isinstance(obj, list):
        for v in obj:
            if isinstance(v, (dict, list)):
                _results(v, out)


def _relink(obj, fix: dict):
    """`obj` with the results of `fix` (id -> new dict) put in; containers on the way are copied, the rest is shared (the views hold the stored documents)."""
    if isinstance(obj, dict):
        if id(obj) in fix:
            return fix[id(obj)]
        new = None
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                w = _relink(v, fix)
                if w is not v:
                    new = new if new is not None else dict(obj)
                    new[k] = w
        return obj if new is None else new
    if isinstance(obj, list):
        new = None
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                w = _relink(v, fix)
                if w is not v:
                    new = new if new is not None else list(obj)
                    new[i] = w
        return obj if new is None else new
    return obj


class BgaPlay:
    """Mixed into `MatchService` (with `Circuits`, below)."""
    bga_lookup = None                     # (table) -> dict | None, see `lookup_from_index`
    logged_tables = None                  # (table ids) -> the set of them whose log is collected, see `logged_from`; None = not known (the links stay)

    def _game_links(self, view):
        """The links of the game results of a view: a game played here (E12) gets `result_url` (the result page: scores, statistics, rating changes; it links the
        replay), a BGA table keeps `replay_url` only when its log is collected (one batch lookup for the whole view). The stored documents are not changed."""
        found: list = []
        _results(view, found)
        if not found:
            return view
        bga = {str(r["game_id"]) for r in found if r.get("replay_url") and str(r.get("game_id") or "").isdigit()}
        logged = None
        if bga and self.logged_tables is not None:
            try:
                logged = {str(t) for t in self.logged_tables(bga)}
            except Exception:                                              # noqa: BLE001 (the index is down: the links stay)
                logged = None
        fix = {}
        for r in found:
            gid = str(r.get("game_id") or "")
            if (gid.startswith("E") or gid.startswith("p")) and r.get("replay_url") and not r.get("result_url"):
                fix[id(r)] = {**r, "result_url": f"/end?game={gid}"}
            elif gid in bga and logged is not None and gid not in logged:
                fix[id(r)] = {**r, "replay_url": None}
        return _relink(view, fix) if fix else view

    # ---- names of the players without an account ----------------------------------------------------------------------------------------
    def _guest_names(self) -> dict:
        now = time.monotonic()
        hit = getattr(self, "_guests", None)
        if hit and now - hit[0] < NAMES_TTL:
            return hit[1]
        names = {}
        for t in self.tournaments():
            names.update(t.get("players") or {})
        self._guests = (now, names)
        return names

    def venue_of(self, m: dict) -> str:
        return self._settings_of(m).get("venue") or "site"

    def _bga_find(self, table: str) -> Optional[dict]:
        if self.bga_lookup is None:
            return None
        try:
            return self.bga_lookup(table)
        except Exception:                                                  # noqa: BLE001 (the index is down: the other player confirms)
            return None

    # ---- reporting ---------------------------------------------------------------------------------------------------------------------
    def report_bga(self, acc, match_id, table, winner=None, scores=None, reason=None) -> dict:
        """A player of the game or an admin reports a game played on BGA: {table, winner: a | b | draw (may be left out when the index knows it), scores: {a, b}}."""
        if acc is None:
            raise _err(401, "login_needed", "Log in first.")
        m, _ = self._get("match", match_id)
        side = self._side(m, acc)
        admin = side is None and self.roles.has(acc, "admin")
        if side is None and not admin:
            raise _err(403, "forbidden", "Only the two players and the admins report a game.")
        if self.venue_of(m) != "bga":
            raise _err(409, "not_bga", "This game is played here, not on BGA.")
        if m["status"] not in ("open",) and not (admin and m["status"] == "finished"):
            raise _err(409, "not_open", "This game cannot be reported now" + (" (the game before it is not over)." if m["status"] == "waiting" else "."))
        if not admin:
            self._needs_ids(m)
        tid = parse_table(table)
        for d, _ in self.docs.list("match", tournament_id=m["tournament_id"], limit=10000):
            if d["id"] != m["id"] and d["status"] != "cancelled" and tid in ((d.get("result") or {}).get("game_id"), (d.get("report") or {}).get("table") if d["status"] == "open" else None):
                raise _err(409, "table_used", f"BGA table {tid} is already the result of another game of this tournament.")
        if winner not in (None, "a", "b", "draw"):
            raise _err(422, "bad_winner", "winner is a, b or draw.")
        sc = None
        if scores not in (None, {}):
            if not isinstance(scores, dict) or set(scores) != {"a", "b"} or not all(isinstance(v, int) and not isinstance(v, bool) and -100 <= v <= 400 for v in scores.values()):
                raise _err(422, "bad_scores", "scores is {a: points, b: points}.")
            sc = {"a": scores["a"], "b": scores["b"]}
        found = self._bga_find(tid)
        at_table = None
        derived = None
        if found:
            ids = set(found.get("players") or [])
            known = {x: m["account_" + x] for x in ("a", "b") if str(m["account_" + x]).isdigit()}         # (an account with a BGA id has it as its id)
            missing = [x for x, v in known.items() if v not in ids]
            if missing:
                names = self._names([m["account_" + x] for x in missing])
                raise _err(422, "wrong_table", f"BGA table {tid} was not played by {', '.join(names.get(m['account_' + x], m['account_' + x]) for x in missing)}.")
            at_table = len(known) == 2
            w = found.get("winner")
            if w is not None:
                derived = "a" if w == m["account_a"] else "b" if w == m["account_b"] else None
        if winner is None:
            winner = derived
        elif derived is not None and winner != derived:
            raise _err(422, "winner_mismatch", f"BGA says the other player won table {tid}.")
        if winner is None:
            raise _err(422, "bad_winner", "Say who won.")
        verified = bool(at_table and derived is not None)
        report = {"table": tid, "winner": winner, "scores": sc, "by": acc.id, "by_side": side, "by_admin": admin, "at": self._now_iso(), "verified": verified,
                  "maps": {x: (found.get("maps") or {}).get(m["account_" + x]) for x in ("a", "b")} if found else None, "status": "pending"}
        if verified or admin:
            return self._accept_bga(m["id"], report, acc, why=self._why(reason) if admin and reason else "")
        self._update("match", m["id"], lambda x: {**x, "report": report} if x["status"] == "open" else None)
        other = "b" if side == "a" else "a"
        names = self._names([m["account_a"], m["account_b"]])
        won = "a draw" if winner == "draw" else f"won by {names.get(m['account_' + winner], m['account_' + winner])}"
        self._tell([m["account_" + other]], {"type": "bga_report", "match": m["id"], "message": f"{names.get(acc.id, acc.id)} reported {self._game_label(m)} (BGA table {tid}): {won}. "
                                                                                                   f"Confirm or dispute it on /match?id={m['id']}"})
        self._audit(acc, m["tournament_id"], "bga_reported", m["id"], {"table": tid, "winner": winner, "verified": False})
        return self.view(m["id"], acc)

    def answer_bga(self, acc, match_id, accept, reason=None) -> dict:
        """The other player confirms (`accept: true`) or disputes the report; the reporter may take it back (`accept: false`); an admin may confirm a disputed one."""
        if acc is None:
            raise _err(401, "login_needed", "Log in first.")
        m, _ = self._get("match", match_id)
        r = m.get("report")
        if m["status"] != "open" or not r or r.get("status") not in ("pending", "disputed"):
            raise _err(409, "no_report", "This game has no report waiting.")
        side = self._side(m, acc)
        admin = side is None and self.roles.has(acc, "admin")
        if side is None and not admin:
            raise _err(403, "forbidden", "Only the two players and the admins answer a report.")
        names = self._names([m["account_a"], m["account_b"]])
        if side == r.get("by_side") or (side is None and not admin):
            if accept:
                raise _err(409, "own_report", "The other player confirms your report.")
            self._update("match", m["id"], lambda x: {k: v for k, v in x.items() if k != "report"} if x.get("report") == r else None)
            self._audit(acc, m["tournament_id"], "bga_withdrawn", m["id"], {"table": r["table"]})
            return self.view(m["id"], acc)
        if accept:
            return self._accept_bga(m["id"], r, acc, confirmed_by=acc.id)
        if admin:
            raise _err(409, "admin_dispute", "An admin settles a report: confirm it, or report the right table, or set the result.")
        why = self._why(reason) if reason else ""
        self._update("match", m["id"], lambda x: {**x, "report": {**r, "status": "disputed", "disputed_by": acc.id, "dispute": why, "disputed_at": self._now_iso()}} if x.get("report") == r else None)
        self._audit(acc, m["tournament_id"], "bga_disputed", m["id"], {"table": r["table"]}, why)
        self._tell([r["by"]], {"type": "bga_dispute", "match": m["id"], "message": f"{names.get(acc.id, acc.id)} disputes your report of {self._game_label(m)}" + (f": {why}" if why else "") + ". An admin settles it."})
        return self.view(m["id"], acc)

    def _game_label(self, m: dict) -> str:
        return f"game {m['game_no']} of {m['series_id']}" if m.get("series_id") else m["id"]

    def _accept_bga(self, mid: str, report: dict, acc, confirmed_by=None, why: str = "", auto: bool = False) -> dict:
        m, _ = self._get("match", mid)
        t = (self.docs.get("tournament", m["tournament_id"]) or ({}, 0))[0]
        names = self._names([m["account_a"], m["account_b"]])
        at = self._now_iso()
        w = report["winner"]
        sc = report.get("scores") or {}
        maps = report.get("maps") or {}
        result = {"match_id": m["id"], "series_id": m.get("series_id"), "game_no": m.get("game_no"), "tournament_id": m["tournament_id"], "tournament_name": t.get("name"),
                  "game_id": report["table"], "venue": "bga", "bga_url": bga_url(report["table"]), "replay_url": f"/observation-tower?table={report['table']}",
                  "players": [{"account_id": m["account_" + x], "username": names.get(m["account_" + x], m["account_" + x]), "score": sc.get(x), "map": maps.get(x), "turns": None} for x in ("a", "b")],
                  "winner": None if w == "draw" else (0 if w == "a" else 1), "winner_side": w if w in ("a", "b") else None, "outcome": "bga",
                  "reported": {"by": report["by"], "at": report["at"], "verified": report.get("verified", False), "confirmed_by": confirmed_by, "auto": auto, "by_admin": report.get("by_admin", False)},
                  "ended_at": report["at"], "recorded_at": at}
        before = {}

        def change(x):
            if x["status"] == "finished" and not report.get("by_admin"):
                return None
            if x["status"] not in ("open", "finished"):
                return None
            before["result"] = x.get("result")
            return {**x, "status": "finished", "result": result, "report": {**report, "status": "accepted", "accepted_at": at}}
        m = self._update("match", mid, change)
        if m.get("result") is not result:
            raise _err(409, "changed", "The game changed meanwhile: look again.")
        from types import SimpleNamespace
        self._audit(acc or SimpleNamespace(id="system"), m["tournament_id"], "bga_result", m["id"], {"table": report["table"], "winner": w, "verified": report.get("verified"), "confirmed_by": confirmed_by, "auto": auto,
                                                                     "before": (before.get("result") or {}).get("game_id")}, why)
        self._tell([m["account_a"], m["account_b"], *self.casters_of(m)], {"type": "match_finished", "match": mid, "message": f"{self._game_label(m)} counts: BGA table {report['table']}."})
        if m.get("series_id"):
            self._recompute_series(m["series_id"])
        return self.view(mid, acc)

    def _bga_tick(self, now: str) -> int:
        """Accepts the reports nobody answered for CONFIRM_HOURS (`tick`)."""
        from ark_nova.tournaments.service import _hours_between
        n = 0
        for t in self.tournaments():
            if t.get("archived"):
                continue
            for d, _ in self.docs.list("match", tournament_id=t["id"], status="open", limit=10000):
                r = d.get("report")
                if r and r.get("status") == "pending" and _hours_between(r["at"], now) >= CONFIRM_HOURS:
                    try:
                        self._accept_bga(d["id"], r, None, auto=True)
                        n += 1
                    except Exception:                                      # noqa: BLE001 (changed meanwhile: the next tick)
                        pass
        return n


FINISH_ORDER = ["Winner", "Final", "Semi-finals", "Quarter-finals"]
CIRCUIT_TTL = 300.0


def finish_rank(f: Optional[str]) -> int:
    """For sorting: Winner, Final, Semi-finals, Quarter-finals, then R16 / Ro16 / Round of 16 before R32 ..., then the rest (a group stage, a league)."""
    if f in FINISH_ORDER:
        return FINISH_ORDER.index(f)
    m = re.match(r"^R(?:o|ound of )?\s*(\d+)$", f or "")
    if m and int(m.group(1)) >= 8:
        return 2 + int(m.group(1)).bit_length()
    return 50 if f else 99


DIGEST_VERSION = 1
RECORD_KEYS = ("series_won", "series_lost", "series_drawn", "games_won", "games_lost")


class Circuits:
    """The tournaments of a circuit (Emu Cup, Ostrich Owlympics, Snark Nova: `circuit` on the tournament) and Ostrich Owlympics' yearly summary. Mixed into `MatchService`."""

    def circuits(self, tours: Optional[list] = None) -> list[dict]:
        from ark_nova.tournaments.archive import CIRCUITS
        out = {}
        for t in (self.tournaments() if tours is None else tours):
            c = t.get("circuit") or {}
            if not c.get("name"):
                continue
            x = out.setdefault(c["name"], {"name": c["name"], "kind": CIRCUITS.get(c["name"], "season"), "editions": 0, "years": set()})
            x["editions"] += 1
            if c.get("year"):
                x["years"].add(c["year"])
        return [{**x, "years": sorted(x["years"])} for x in out.values()]

    def edition_digest(self, t: dict) -> dict:
        """What the list card and the circuit pages need of one tournament: phase, stage briefs, sign-up counts, games, each player's finish and record
        (series won / lost / drawn, games won / lost). An archived tournament never changes, so its digest is stored on it (`archived.digest`) the first time
        it is made: a new process (Cloud Run starts from zero) reads one document instead of every stage and series of 37 editions."""
        from ark_nova.tournaments import archive
        a = t.get("archived")
        if a and a.get("digest") and a["digest"].get("v") == DIGEST_VERSION:
            return a["digest"]
        stages = [d for d in ((self.docs.get("stage", sid) or (None, 0))[0] for sid in t.get("stage_ids") or []) if d]
        every = [d for d, _ in self.docs.list("series", tournament_id=t["id"], limit=5000)]
        series = [d for d in every if d["status"] != "cancelled"]
        ids = sorted({x for d in series for x in (d.get("account_a"), d.get("account_b")) if x})
        record = {pid: [0, 0, 0, 0, 0] for pid in ids}
        for d in series:
            if d["status"] != "finished" or d.get("bye"):
                continue
            for side, pid in (("a", d.get("account_a")), ("b", d.get("account_b"))):
                if pid not in record:
                    continue
                r, w, sc = record[pid], d.get("winner"), d.get("score") or {}
                r[0 if w == side else 2 if w == "draw" else 1] += 1
                r[3] += sc.get(side, 0)
                r[4] += sc.get("b" if side == "a" else "a", 0)
        reg = self.registration_view(t, None)
        dg = {"v": DIGEST_VERSION, "phase": self._phase(stages, every), "stages": self._brief_stages(stages), "games": sum(len(d.get("match_ids") or []) for d in series),
              "registration": {**reg, "you": None}, "finish": {pid: archive.finish_of(t, stages, series, pid) for pid in ids}, "record": record}
        if a:
            def put(doc):
                if ((doc.get("archived") or {}).get("digest") or {}).get("v") == DIGEST_VERSION:
                    return None
                return {**doc, "archived": {**doc["archived"], "digest": dg}}
            try:
                self._update("tournament", t["id"], put)
            except Exception:                                             # noqa: BLE001 (not stored: made again next time)
                pass
        return dg

    def circuit_cards(self, tours: Optional[list] = None) -> list[dict]:
        """The circuits with their edition cards (winner, runner-up, players, games), newest first: the Circuits part of the list page (`MatchService.list_page`)."""
        return [{"name": c["name"], "kind": c["kind"], "years": c["years"], "editions": self.circuit_view(c["name"], tours=tours)["editions"]} for c in self.circuits(tours)]

    def circuit_view(self, name, year=None, tours: Optional[list] = None) -> dict:
        """Every edition of a circuit (winner, runner-up, players, games), newest first; with `year` (a circuit by months) only that year's, and the summary: per player
        how far they went each month, the best, series and games won and lost."""
        from ark_nova.tournaments import archive
        key = (name, year)
        cache = getattr(self, "_circuit_cache", None)
        if cache is None:
            cache = self._circuit_cache = {}
        hit = cache.get(key)
        now = time.monotonic()
        if hit and now - hit[0] < CIRCUIT_TTL:
            return hit[1]
        with self.docs.reading():
            tours = [t for t in (self.tournaments() if tours is None else tours) if (t.get("circuit") or {}).get("name") == name and (year is None or (t.get("circuit") or {}).get("year") == year)]
            if not tours:
                raise _err(404, "no_circuit", f"No tournaments of {name}" + (f" in {year}." if year else "."))
            kind = archive.CIRCUITS.get(name, "season")
            editions, players = [], {}
            digests = [(t, self.edition_digest(t)) for t in tours]
            names = self._names({pid for _, dg in digests for pid in dg["finish"]})
            for t, dg in digests:
                c = t["circuit"]
                fin = dg["finish"]
                win = next((p for p, f in fin.items() if f == "Winner"), None)
                second = next((p for p, f in fin.items() if f == "Final"), None)
                editions.append({"id": t["id"], "name": t["name"], "edition": c.get("edition"), "season": c.get("season"), "year": c.get("year"), "month": c.get("month"),
                                 "archived": bool(t.get("archived")), "phase": dg["phase"], "players": len(fin), "games": dg["games"],
                                 "winner": {"id": win, "username": names.get(win, win)} if win else None, "runner_up": {"id": second, "username": names.get(second, second)} if second else None})
                if year is None:
                    continue
                for pid, f in fin.items():
                    row = players.setdefault(pid, {"id": pid, "username": names.get(pid, pid), "months": {}, "series_won": 0, "series_lost": 0, "series_drawn": 0, "games_won": 0, "games_lost": 0})
                    row["months"][str(c.get("month"))] = f
                    for k, v in zip(RECORD_KEYS, dg["record"].get(pid) or ()):
                        row[k] += v
            order = (lambda e: (e["season"] or 0)) if kind == "season" else (lambda e: (e["year"] or 0, e["month"] or 0))
            editions.sort(key=order, reverse=True)
            out = {"name": name, "kind": kind, "year": year, "editions": editions}
            if year is not None:
                rows = list(players.values())
                for r in rows:
                    r["best"] = min(r["months"].values(), key=finish_rank) if r["months"] else None
                    r["titles"] = sum(1 for f in r["months"].values() if f == "Winner")
                    r["played"] = len(r["months"])
                rows.sort(key=lambda r: (-r["titles"], finish_rank(r["best"]), -r["series_won"], r["series_lost"], r["username"].lower()))
                out["summary"] = rows
                out["months"] = sorted({e["month"] for e in editions if e["month"]})
        cache[key] = (now, out)
        return out
