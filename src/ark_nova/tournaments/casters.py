"""Caster registrations (docs/casting_plan.md, section 5): a caster asks to cast a tournament match or a whole series, an admin approves or rejects the request.

A registration is a document of the kind `registration` (CR{n}): `ref_id` = the match or series it is for, `account_a` = the caster, `status` pending / approved / rejected /
withdrawn / revoked. The approved casters are also listed in ONE "cap document", so the limit of 4 per match is checked and written in a single compare-and-set: the series
document for a series and for every match of a series, the match document for a match on its own. Its `casters` list holds {reg, account, scope}: scope "series" counts in every
match of the series, a match id only in that match.

The rules (security review S1): an account that plays the match or series cannot register; an admin who plays it cannot approve, reject or revoke its casters, nor approve their own
registration; every decision goes to the admins' audit log; changing a player of a match revokes the registration of a caster who is now one of its players.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from ark_nova.tournaments.service import MatchService, TournamentError

MAX_CASTERS = 4
ACTIVE = ("pending", "approved")
NEW_ACCOUNT_DAYS = 30                                                    # a caster account younger than this is shown to the approving admin with a warning
OPEN_MATCH = ("open", "waiting", "starting", "started")


class CasterService:
    def __init__(self, matches: MatchService):
        self.m = matches
        self.docs, self.accounts, self.roles = matches.docs, matches.accounts, matches.roles
        self.revoke_hooks: list[Callable[[dict], None]] = []              # called with a registration that stopped being approved (C5 closes its caster sockets)
        matches.casters = self

    # ---- helpers --------------------------------------------------------------------------------------------------------------------------
    def _caster(self, acc):
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        if not self.roles.has(acc, "caster"):
            raise TournamentError(403, "not_caster", "Only an account with the caster role can register to cast.")
        return acc

    def _target(self, kind, target_id) -> dict:
        if kind not in ("match", "series"):
            raise TournamentError(422, "bad_target", "A registration is for a match or a series.")
        return self.m._get(kind, target_id)[0]

    @staticmethod
    def _cap_ref(kind: str, target: dict) -> tuple[str, str]:
        if kind == "series":
            return "series", target["id"]
        return ("series", target["series_id"]) if target.get("series_id") else ("match", target["id"])

    def _matches_of(self, kind: str, target: dict) -> list[dict]:
        """The matches a registration counts in (those of a series that are not over)."""
        if kind == "match":
            return [target]
        out = []
        for mid in target["match_ids"]:
            hit = self.docs.get("match", mid)
            if hit and hit[0]["status"] in ("open", "waiting", "starting", "started"):
                out.append(hit[0])
        return out

    @staticmethod
    def _count(cap: dict, match_id: str) -> int:
        return sum(1 for e in cap.get("casters", []) if e["scope"] in ("series", match_id))

    def _reg(self, reg_id) -> dict:
        hit = self.docs.get("registration", reg_id) if isinstance(reg_id, str) else None
        if hit is None:
            raise TournamentError(404, "no_registration", "No such registration.")
        return hit[0]

    def _set_status(self, reg_id: str, allowed: tuple, status: str, by: Optional[str]) -> dict:
        def change(r):
            if r["status"] not in allowed:
                raise TournamentError(409, "status", f"The registration is {r['status']}.")
            return {**r, "status": status, "decided_by": by, "decided_at": self.m._now_iso()}
        return self.m._update("registration", reg_id, change)

    def _drop_from_cap(self, reg: dict) -> None:
        target = self.docs.get(reg["target_kind"], reg["ref_id"])
        if target is None:
            return
        kind, cid = self._cap_ref(reg["target_kind"], target[0])
        self.m._update(kind, cid, lambda d: {**d, "casters": [e for e in d.get("casters", []) if e["reg"] != reg["id"]]}
                       if any(e["reg"] == reg["id"] for e in d.get("casters", [])) else None)

    def _audit(self, actor_id: str, action: str, reg: dict, at: str) -> None:
        try:
            self.accounts.add_audit(at, actor_id, action, reg["account_a"], json.dumps({"registration": reg["id"], "for": reg["ref_id"]}, separators=(",", ":")))
        except Exception:                                                  # noqa: BLE001 (an audit row that cannot be written does not undo the decision)
            pass

    def _admins(self, except_ids=()) -> list[str]:
        return [h["account_id"] for h in self.accounts.role_holders() if h["role"] == "admin" and h["account_id"] not in except_ids]

    def _players(self, reg: dict) -> tuple:
        t = self.docs.get(reg["target_kind"], reg["ref_id"])
        return (t[0]["account_a"], t[0]["account_b"]) if t else ()

    def _admin_for(self, acc, reg: dict):
        """An admin with rights over the match or series of the registration (not one of its players, not the caster)."""
        self.m._admin(acc)
        if acc.id in self._players(reg):
            raise TournamentError(403, "own_match", "An admin who plays in a match or series has no admin rights over it: ask another admin.")
        if acc.id == reg["account_a"]:
            raise TournamentError(403, "own_registration", "Another admin decides on your own registration.")
        return acc

    # ---- what the match service asks -------------------------------------------------------------------------------------------------------
    def approved_of(self, match: dict) -> list[str]:
        """The accounts of the approved casters of a match (theirs and those of its series)."""
        cap = match
        if match.get("series_id"):
            hit = self.docs.get("series", match["series_id"])
            cap = hit[0] if hit else {}
        return [e["account"] for e in cap.get("casters", []) if e["scope"] in ("series", match["id"])]

    def signed_up(self, match: dict, acc) -> Optional[list[dict]]:
        """Who signed up to cast a match, with their state (match.html): for its players, the admins and the casters; None for anybody else (spectators see no list)."""
        if acc is None or not (acc.id in (match["account_a"], match["account_b"]) or self.roles.has(acc, "admin") or self.roles.has(acc, "caster")):
            return None
        regs = [d for d, _ in self.docs.list("registration", ref_id=match["id"]) if d["status"] in ACTIVE]
        if match.get("series_id"):
            regs += [d for d, _ in self.docs.list("registration", ref_id=match["series_id"]) if d["status"] in ACTIVE]
        names = self.m._names([r["account_a"] for r in regs])
        return [{"username": names.get(r["account_a"], r["account_a"]), "status": r["status"], "series": r["target_kind"] == "series"} for r in regs]

    def players_changed(self, match: dict, by: str) -> None:
        """The players of a match changed: a caster who is now one of them loses the registration (and is told)."""
        for r, _ in self.docs.list("registration", ref_id=match["id"]):
            if r["status"] in ACTIVE and r["account_a"] in (match["account_a"], match["account_b"]):
                try:
                    reg = self._set_status(r["id"], ACTIVE, "revoked", by)
                except TournamentError:
                    continue
                self._drop_from_cap(reg)
                self._audit(by, "cast_revoke", reg, reg["decided_at"])
                self.m._tell([reg["account_a"]], {"type": "cast_revoked", "match": match["id"], "message": f"You play in {match['id']} now, so your registration to cast it is withdrawn."})
                for hook in self.revoke_hooks:
                    hook(reg)

    # ---- the caster ------------------------------------------------------------------------------------------------------------------------
    def board(self, acc) -> dict:
        """casting.html: the series, and the matches on their own, whose players have set a time (owner 2026-12-25), with the caster's own registration: the games being played, then the next
        time first, then the times that have passed (a time binds nobody: such a series stays until it is over). One without a time is only there for a caster who has asked for it already."""
        self._caster(acc)
        with self.docs.reading():
            return self._board(acc)

    def _board(self, acc) -> dict:
        mine = {}
        for r, _ in self.docs.list("registration", account=acc.id, limit=1000):
            if r["status"] in ACTIVE or r["ref_id"] not in mine:
                mine[r["ref_id"]] = {"id": r["id"], "status": r["status"], "shown_at": r.get("pass_shown_at")}
        tnames = {t["id"]: t["name"] for t, _ in self.docs.list("tournament")}
        now, rows = self.m._now_iso()[:16], []
        todo = {}                                                          # (the games still to play or being played, by series; a game on its own under its own id)
        for st in OPEN_MATCH:
            for d, _ in self.docs.list("match", status=st, limit=5000):
                todo.setdefault(d.get("series_id") or d["id"], []).append(d)
        wanted = {i for i, ms in todo.items() if any(x.get("match_time") for x in ms) or mine.get(i, {}).get("status") in ACTIVE}
        series = {d["id"]: d for d, _ in self.docs.list("series", status="open", limit=5000)} if any(todo[i][0].get("series_id") for i in wanted) else {}
        for ref in wanted:                                                 # (only what has a time is looked at any further, and nothing more is read for it)
            matches = sorted(todo[ref], key=lambda x: x.get("game_no") or 0)
            kind = "series" if matches[0].get("series_id") else "match"
            d = series.get(ref) if kind == "series" else matches[0]
            if d is None:
                continue
            when = next((x["match_time"] for x in matches if x.get("match_time")), None)
            game = next((x["game_id"] for x in matches if x["status"] == "started" and x.get("game_id")), None)
            own = mine.get(ref)
            rows.append({"kind": kind, "id": d["id"], "name": d.get("code") or d["id"], "tournament": {"id": d["tournament_id"], "name": tnames.get(d["tournament_id"])}, "label": d.get("label"),
                         "format": d.get("format"), "status": d["status"], "players": [d["account_a"], d["account_b"]], "time": when, "passed": bool(when) and when[:16] < now,
                         "match": next((x["id"] for x in matches if x["status"] != "waiting"), matches[0]["id"] if matches else None),
                         "approved": max([self._count(d, x["id"]) for x in matches] or [0]),
                         "mine": own, "plays": acc.id in (d["account_a"], d["account_b"]),
                         "started": any(x["status"] == "started" or x.get("games") for x in matches) or (kind == "series" and len(matches) < len(d["match_ids"])),          # (a game of it is over)
                         "game_id": game})
        rows.sort(key=lambda r: (0 if r["game_id"] else 3 if not r["time"] else 2 if r["passed"] else 1, r["time"] or ""))
        names = self.m._names([p for r in rows for p in r["players"]])
        for r in rows:
            r["players"] = [names.get(p, p) for p in r["players"]]
        return {"max": MAX_CASTERS, "rows": rows}

    def register(self, acc, kind, target_id) -> dict:
        self._caster(acc)
        target = self._target(kind, target_id)
        if acc.id in (target["account_a"], target["account_b"]):
            raise TournamentError(403, "plays", "You play in this match: you cannot cast it.")
        if (kind == "match" and target["status"] not in OPEN_MATCH) or (kind == "series" and target["status"] != "open"):
            raise TournamentError(409, "over", "This match is over or cancelled.")
        related = {target["id"]}
        if kind == "match" and target.get("series_id"):
            related.add(target["series_id"])
        if kind == "series":
            related |= set(target["match_ids"])
        for r, _ in self.docs.list("registration", account=acc.id, limit=1000):
            if r["status"] in ACTIVE and r["ref_id"] in related:
                raise TournamentError(409, "registered", "You are already registered for this match or its series.")
        now = self.m._now_iso()
        reg = {"id": self.docs.next_id("registration"), "tournament_id": target["tournament_id"], "target_kind": kind, "ref_id": target["id"], "account_a": acc.id,
               "status": "pending", "requested_at": now, "decided_by": None, "decided_at": None, "pass_hash": None, "pass_shown_at": None}
        self.docs.put("registration", reg["id"], reg, 0, now)
        what = f"the series {target.get('code') or target['id']}" if kind == "series" else f"the match {target['id']}"
        self.m._tell(self._admins(except_ids=(target["account_a"], target["account_b"], acc.id)),
                     {"type": "cast_request", "registration": reg["id"], "message": f"{acc.username} asks to cast {what}: see /admin"})
        return reg

    def withdraw(self, acc, reg_id) -> dict:
        if acc is None:
            raise TournamentError(401, "login_needed", "Log in first.")
        reg = self._reg(reg_id)
        if reg["account_a"] != acc.id:
            raise TournamentError(404, "no_registration", "No such registration.")
        was = reg["status"]
        reg = self._set_status(reg_id, ACTIVE, "withdrawn", acc.id)
        if was == "approved":
            self._drop_from_cap(reg)
            for hook in self.revoke_hooks:
                hook(reg)
        return reg

    # ---- the admins ------------------------------------------------------------------------------------------------------------------------
    def requests(self, acc) -> list[dict]:
        """admin.html: the pending and approved registrations, oldest first, with the second-account hints and whether this admin may decide."""
        self.m._admin(acc)
        regs = [d for s in ACTIVE for d, _ in self.docs.list("registration", status=s, limit=1000)]
        regs.sort(key=lambda r: r["requested_at"])
        out = []
        ids = set()
        for r in regs:
            ids |= {r["account_a"], *self._players(r)}
        names = self.m._names(ids)
        now = datetime.fromtimestamp(self.m.clock(), timezone.utc)
        for r in regs:
            players = self._players(r)
            target = self.docs.get(r["target_kind"], r["ref_id"])
            games = self._matches_of(r["target_kind"], target[0]) if target else []
            caster = self.accounts.by_id(r["account_a"])
            warnings = []
            try:
                if caster and now - datetime.fromisoformat(caster.created_at) < timedelta(days=NEW_ACCOUNT_DAYS):
                    warnings.append(f"The caster's account is new (created {caster.created_at[:10]}).")
            except (TypeError, ValueError):
                pass
            if caster is None or not self.roles.has(caster, "caster"):
                warnings.append("The account no longer has the caster role.")
            out.append({"id": r["id"], "status": r["status"], "kind": r["target_kind"], "for": r["ref_id"], "match_id": games[0]["id"] if games else None, "tournament_id": r["tournament_id"], "requested_at": r["requested_at"],
                        "caster": names.get(r["account_a"], r["account_a"]), "players": [names.get(p, p) for p in players], "warnings": warnings,
                        "can_decide": acc.id not in players and acc.id != r["account_a"]})
        return out

    def approve(self, acc, reg_id) -> dict:
        reg = self._reg(reg_id)
        self._admin_for(acc, reg)
        if reg["status"] != "pending":
            raise TournamentError(409, "status", f"The registration is {reg['status']}.")
        target = self._target(reg["target_kind"], reg["ref_id"])
        matches = self._matches_of(reg["target_kind"], target)
        if not matches:
            raise TournamentError(409, "over", "This match is over or cancelled.")
        caster = self.accounts.by_id(reg["account_a"])
        if caster is None or not self.roles.has(caster, "caster"):
            raise TournamentError(409, "not_caster", "The account no longer has the caster role.")
        kind, cid = self._cap_ref(reg["target_kind"], target)
        scope = "series" if reg["target_kind"] == "series" else target["id"]

        def add(d):
            if any(e["reg"] == reg["id"] for e in d.get("casters", [])):
                return None
            if acc.id in (d["account_a"], d["account_b"]):
                raise TournamentError(403, "own_match", "An admin who plays in a match or series has no admin rights over it: ask another admin.")
            for x in matches:
                if self._count(d, x["id"]) >= MAX_CASTERS:
                    raise TournamentError(409, "full", f"{x['id']} already has {MAX_CASTERS} approved casters.")
            return {**d, "casters": [*d.get("casters", []), {"reg": reg["id"], "account": reg["account_a"], "scope": scope}]}
        self.m._update(kind, cid, add)
        try:
            reg = self._set_status(reg_id, ("pending",), "approved", acc.id)
        except TournamentError:
            self._drop_from_cap(reg)                                         # (withdrawn meanwhile: take the place back)
            raise
        self._audit(acc.id, "cast_approve", reg, reg["decided_at"])
        what = f"the series {reg['ref_id']}" if reg["target_kind"] == "series" else f"the match {reg['ref_id']}"
        self.m._tell([reg["account_a"]], {"type": "cast_approved", "registration": reg["id"], "message": f"You may cast {what}: see /casting"})
        return reg

    def reject(self, acc, reg_id) -> dict:
        reg = self._reg(reg_id)
        self._admin_for(acc, reg)
        reg = self._set_status(reg_id, ("pending",), "rejected", acc.id)
        self._audit(acc.id, "cast_reject", reg, reg["decided_at"])
        self.m._tell([reg["account_a"]], {"type": "cast_rejected", "registration": reg["id"], "message": f"Your request to cast {reg['ref_id']} was not accepted."})
        return reg

    def revoke(self, acc, reg_id) -> dict:
        reg = self._reg(reg_id)
        self._admin_for(acc, reg)
        reg = self._set_status(reg_id, ACTIVE, "revoked", acc.id)
        self._drop_from_cap(reg)
        self._audit(acc.id, "cast_revoke", reg, reg["decided_at"])
        self.m._tell([reg["account_a"]], {"type": "cast_revoked", "registration": reg["id"], "message": f"Your registration to cast {reg['ref_id']} was withdrawn by an admin."})
        for hook in self.revoke_hooks:
            hook(reg)
        return reg
