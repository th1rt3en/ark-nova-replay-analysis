"""The account store in Cloudflare D1, through the Worker (`cloudflare/src/store.ts`, operations `acct.*`). Same interface as `MemoryStore` / `SqliteStore`."""
from dataclasses import asdict
from typing import Optional

from ark_nova.accounts.rating import RatingChange
from ark_nova.accounts.store import Account, EmailTaken, IdTaken, Session, UsernameTaken
from ark_nova.storeclient import StoreClient, StoreConflict

FIELDS = ("id", "id_source", "username", "username_lower", "password_hash", "recovery_hash", "created_at", "last_login_at", "bga_elo_seed", "rating", "rated_games", "rated_wins", "deleted_at",
          "email", "email_lower", "email_confirmed_at", "avatar")


def _account(row: Optional[dict]) -> Optional[Account]:
    return Account(**{f: row.get(f, "") if f.startswith(("email", "avatar")) else row[f] for f in FIELDS}) if row else None


class D1AccountStore:
    def __init__(self, client: StoreClient):
        self.c = client

    def create_account(self, account, bga_id):
        try:
            return _account(self.c.call("acct.create", {"account": asdict(account), "bga_id": bga_id}))
        except StoreConflict as e:
            if e.code == "email_taken":
                raise EmailTaken(account.email)
            raise UsernameTaken(account.username) if e.code == "username_taken" else IdTaken(bga_id)

    def by_id(self, account_id):
        return _account(self.c.call("acct.by_id", {"id": account_id}, retry=True))

    def by_username(self, username_lower):
        return _account(self.c.call("acct.by_username", {"username_lower": username_lower}, retry=True))

    def held_ids(self, ids):
        return set(self.c.call("acct.held_ids", {"ids": list(ids)}, retry=True)) if ids else set()

    def usernames(self, ids):
        return {r["id"]: r["username"] for r in self.c.call("acct.usernames", {"ids": list(ids)}, retry=True)} if ids else {}

    def set_passwords(self, account_id, password_hash, recovery_hash):
        self.c.call("acct.set_passwords", {"id": account_id, "password_hash": password_hash, "recovery_hash": recovery_hash}, retry=True)

    def touch_login(self, account_id, at):
        self.c.call("acct.touch_login", {"id": account_id, "at": at}, retry=True)

    def add_session(self, session):
        self.c.call("acct.add_session", {"session": asdict(session)}, retry=True)             # (INSERT OR REPLACE: safe to repeat)

    def get_session(self, token_hash):
        r = self.c.call("acct.get_session", {"token_hash": token_hash}, retry=True)
        return Session(r["token_hash"], r["account_id"], r["created_at"], r["expires_at"], r["user_agent"]) if r else None

    def extend_session(self, token_hash, expires_at):
        self.c.call("acct.extend_session", {"token_hash": token_hash, "expires_at": expires_at}, retry=True)

    def delete_session(self, token_hash):
        self.c.call("acct.delete_session", {"token_hash": token_hash}, retry=True)

    def delete_sessions_of(self, account_id):
        self.c.call("acct.delete_sessions_of", {"account_id": account_id}, retry=True)

    def ratings_of(self, ids):
        return {r["id"]: (r["rating"], r["rated_games"], r["rated_wins"]) for r in self.c.call("rating.of", {"ids": list(ids)}, retry=True)} if ids else {}

    def commit_ratings(self, game_id, changes):
        payload = [{"account_id": c.account_id, "seat": c.seat, "opponent_id": c.opponent_id, "result": c.result, "before": c.before, "after": c.after, "at": c.at, "k": c.k} for c in changes]
        return self.c.call("rating.commit", {"game_id": game_id, "changes": payload})

    @staticmethod
    def _change(r) -> RatingChange:
        return RatingChange(r["game_id"], r["account_id"], r["seat"], r["opponent_id"], r["result"], r["rating_before"], r["rating_after"], r["at"], r["k"])

    def rating_changes(self, game_id):
        return [self._change(r) for r in self.c.call("rating.changes", {"game_id": game_id}, retry=True)]

    def rating_history(self, account_id, limit=20):
        return [self._change(r) for r in self.c.call("rating.history", {"account_id": account_id, "limit": limit}, retry=True)]

    def add_table(self, account_id, game_id, seat, opponent_id, rated, created_at):
        self.c.call("tables.add", {"account_id": account_id, "game_id": game_id, "seat": seat, "opponent_id": opponent_id or "", "rated": 1 if rated else 0, "created_at": created_at}, retry=True)

    def finish_table(self, game_id, status, ended_at, results):
        self.c.call("tables.finish", {"game_id": game_id, "status": status, "ended_at": ended_at, "results": results}, retry=True)

    def tables_of(self, account_id, limit=50):
        return list(self.c.call("tables.list", {"account_id": account_id, "limit": limit}, retry=True))

    def ratings_board(self, min_games, limit=100):
        return list(self.c.call("rating.board", {"min_games": min_games, "limit": limit}, retry=True))

    def delete_account(self, account_id, at):
        self.c.call("acct.delete", {"id": account_id, "at": at}, retry=True)

    # ---- email and other ways to log in (cloudflare/migrations/0009_email_identities.sql)
    def by_email(self, email_lower):
        return _account(self.c.call("acct.by_email", {"email_lower": email_lower}, retry=True)) if email_lower else None

    def directory_page(self, q, role, sort, descending, page, size):
        return self.c.call("acct.directory", dict(q=q, role=role, sort=sort, descending=descending,
                                                 page=page, size=size), retry=True)

    def search_accounts(self, q, limit):
        return [_account(r) for r in self.c.call("acct.search", {"q": q, "limit": int(limit)}, retry=True)] if q else []

    def set_email(self, account_id, email, email_lower, confirmed_at):
        try:
            self.c.call("acct.set_email", {"id": account_id, "email": email, "email_lower": email_lower, "confirmed_at": confirmed_at}, retry=True)
        except StoreConflict:
            raise EmailTaken(email)

    def confirm_email(self, account_id, email_lower, at):
        return bool(self.c.call("acct.confirm_email", {"id": account_id, "email_lower": email_lower, "at": at}, retry=True))

    def identity(self, provider, subject):
        return self.c.call("ident.get", {"provider": provider, "subject": subject}, retry=True)

    def identities_of(self, account_id):
        return list(self.c.call("ident.of", {"account_id": account_id}, retry=True))

    def add_identity(self, provider, subject, account_id, email, at):
        return bool(self.c.call("ident.add", {"provider": provider, "subject": subject, "account_id": account_id, "email": email, "at": at}))        # (not retried: a repeat answers False)

    def delete_identity(self, account_id, provider):
        return bool(self.c.call("ident.delete", {"account_id": account_id, "provider": provider}, retry=True))

    def add_email_token(self, token_hash, account_id, purpose, email, created_at, expires_at):
        self.c.call("etoken.add", {"token_hash": token_hash, "account_id": account_id, "purpose": purpose, "email": email, "created_at": created_at, "expires_at": expires_at})

    def use_email_token(self, token_hash, purpose, at):
        return self.c.call("etoken.use", {"token_hash": token_hash, "purpose": purpose, "at": at})          # (not retried: a repeat would find it used)

    def count_email_tokens(self, account_id, purpose, since):
        return int(self.c.call("etoken.count", {"account_id": account_id, "purpose": purpose, "since": since}, retry=True))

    def purge_unconfirmed(self, before, account_id=None):
        return int(self.c.call("acct.purge_unconfirmed", {"before": before, "account_id": account_id}, retry=True))

    # ---- saved maps (cloudflare/migrations/0004_custom_maps.sql)
    def maps_of(self, account_id):
        return list(self.c.call("cmap.of", {"account_id": account_id}, retry=True))

    def map_by_id(self, map_id):
        return self.c.call("cmap.get", {"id": map_id}, retry=True)

    def create_map(self, account_id, name, data, at, limit):
        return self.c.call("cmap.create", {"account_id": account_id, "name": name, "data": data, "at": at, "limit": limit})          # (not retried: a repeated insert would make a second map)

    def update_map(self, account_id, map_id, name, data, at):
        return self.c.call("cmap.update", {"account_id": account_id, "id": map_id, "name": name, "data": data, "at": at}, retry=True)

    def delete_map(self, account_id, map_id):
        return bool(self.c.call("cmap.delete", {"account_id": account_id, "id": map_id}, retry=True))

    # ---- profile pictures (cloudflare/migrations/0010_avatars.sql)
    def reserve_avatar(self, account_id, day, limit):
        return self.c.call("avatar.reserve", {"account_id": account_id, "day": day, "limit": limit})                         # (not retried: a repeat would count twice)

    def save_avatar(self, account_id, avatar, data, at):
        return bool(self.c.call("avatar.save", {"account_id": account_id, "avatar": avatar, "data": data, "at": at}, retry=True))

    def remove_avatar(self, account_id, avatar=""):
        self.c.call("avatar.remove", {"account_id": account_id, "avatar": avatar}, retry=True)

    def block_avatar(self, account_id, blocked):
        self.c.call("avatar.block", {"account_id": account_id, "blocked": 1 if blocked else 0}, retry=True)

    def avatar_data(self, account_id):
        return self.c.call("avatar.get", {"account_id": account_id}, retry=True)

    def avatars_named(self, names_lower):
        return {r["username_lower"]: (r["id"], r["avatar"]) for r in self.c.call("avatar.named", {"names": list(names_lower)}, retry=True)} if names_lower else {}

    def take_counter(self, name, limit):
        return bool(self.c.call("counter.take", {"name": name, "limit": limit}))                                             # (not retried)

    # ---- roles and the admins' audit log (cloudflare/migrations/0006_roles.sql)
    def roles_of(self, account_id):
        return list(self.c.call("role.of", {"account_id": account_id}, retry=True))

    def role_holders(self):
        return list(self.c.call("role.holders", {}, retry=True))

    def grant_role(self, account_id, role, by, at):
        return bool(self.c.call("role.grant", {"account_id": account_id, "role": role, "by": by, "at": at}, retry=True))      # (a repeat finds the role held: False, nothing changes)

    def revoke_role(self, account_id, role, by, at):
        return self.c.call("role.revoke", {"account_id": account_id, "role": role, "by": by, "at": at}, retry=True)

    def add_audit(self, at, actor_id, action, target_id, detail):
        self.c.call("audit.add", {"at": at, "actor_id": actor_id, "action": action, "target_id": target_id, "detail": detail})     # (not retried: a repeat would write the line twice)

    def audit_log(self, limit=100):
        return list(self.c.call("audit.list", {"limit": limit}, retry=True))
