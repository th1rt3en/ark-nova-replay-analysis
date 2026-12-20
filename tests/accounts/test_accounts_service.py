"""Accounts: names, passwords, emails, the BGA id and Elo seed, sessions, password reset by email, Google, and the attempt limits, on both stores."""
import hashlib
from datetime import datetime, timedelta, timezone

import pytest

from ark_nova.accounts.seeds import BgaPlayer, ListSeedIndex
from ark_nova.accounts.service import AccountError, AccountService, Argon2Hasher, GoogleUser, normalise_email, normalise_username
from ark_nova.accounts.store import MemoryStore, SqliteStore

from account_helpers import GOOD, email_of, make_account, token_of


class FastHasher:
    """Stands in for argon2 so the tests are quick."""

    def hash(self, password):
        return "h:" + hashlib.sha256(password.encode()).hexdigest()

    def verify(self, hashed, password):
        return hashed == self.hash(password)

    def needs_rehash(self, hashed):
        return False


class Clock:
    def __init__(self):
        self.now = datetime(2026, 10, 10, 12, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


SEEDS = ListSeedIndex([
    BgaPlayer("89107474", "Xiao93", 447.53, 1683, 410, "2026-10-08T17:54:00+00:00"),
    BgaPlayer("111", "Eagles Gaming", 300.2, 1500, 20, "2025-01-01T00:00:00+00:00"),
    BgaPlayer("222", "Eagles Gaming", 512.9, 1600, 90, "2026-09-01T00:00:00+00:00"),
    BgaPlayer("333", "Eagles Gaming", 150.0, 1400, 3, "2024-01-01T00:00:00+00:00"),
])


@pytest.fixture(params=["memory", "sqlite"])
def svc(request):
    store = MemoryStore() if request.param == "memory" else SqliteStore(":memory:")
    return AccountService(store, SEEDS, FastHasher(), Clock())


def reg(svc, name, password=GOOD, bga=None, email=None):
    return svc.register(name, password, bga, email=email or email_of(name))


def test_usernames_are_cleaned_and_limited():
    assert normalise_username("  Xiao  93 ") == ("Xiao 93", "xiao 93")
    assert normalise_username("Ｘiao93")[0] == "Xiao93"                                      # NFKC: full-width letters become plain ones
    for bad in ("ab", "x" * 25, "_abc", "abc_", "a<b>c", "", None, 5):
        with pytest.raises(AccountError):
            normalise_username(bad)
    with pytest.raises(AccountError) as e:
        normalise_username("Admin")
    assert e.value.code == "reserved_username"


def test_new_names_get_the_next_p_id(svc):
    a = reg(svc, "Alice", GOOD)
    b = reg(svc, "Bob", GOOD)
    assert (a.account.id, b.account.id) == ("P1", "P2")
    assert a.account.id_source == "new" and a.account.rating == 100 and a.account.bga_elo_seed is None
    with pytest.raises(AccountError) as e:
        reg(svc, "alice", GOOD)                                                       # the same name, any case
    assert e.value.code == "username_taken"
    assert reg(svc, "Carol", GOOD).account.id == "P3"                                  # a refused signup did not use a number


def test_the_player_gives_their_bga_id_and_it_seeds_the_elo_whatever_the_username(svc):
    assert svc.check("xiao93") == {"username": "xiao93", "available": True, "reason": ""}
    p = svc.bga_player("89107474")
    assert p == {"bga_player_id": "89107474", "name": "Xiao93", "elo": 448, "peak_elo": None, "start_elo": 448, "games": 410, "last_game_at": "2026-10-08T17:54:00+00:00",
                 "as_of": "", "available": True}
    r = reg(svc, "Little Dragon", GOOD, "89107474")                                     # (the username no longer has to be the BGA name)
    assert r.account.id == "89107474" and r.account.id_source == "bga" and r.account.rating == 447.53 and r.account.bga_elo_seed == 447.53
    assert svc.public(r.account)["seeded_from_bga"] is True
    assert svc.bga_player("89107474")["available"] is False
    again = svc.check("Little dragon")
    assert again["available"] is False and again["reason"] == "taken"


def test_a_bga_id_can_be_typed_or_pasted_as_the_profile_address(svc):
    for raw in ("222", " 222 ", 222, "https://boardgamearena.com/player?id=222", "boardgamearena.com/player?section=prefs&id=222", "0222"):
        assert svc.bga_player(raw)["name"] == "Eagles Gaming", raw
    for bad in ("abc", "12a", "https://boardgamearena.com/player", True, [1], "1" * 13):
        with pytest.raises(AccountError) as e:
            svc.bga_player(bad)
        assert e.value.code == "bad_bga_id", bad


def test_the_server_checks_the_bga_id_itself(svc):
    with pytest.raises(AccountError) as e:
        reg(svc, "Xiao93", GOOD, "999")                                               # not in the index
    assert e.value.code == "bga_id_unknown"
    with pytest.raises(AccountError) as e:
        reg(svc, "Xiao93", GOOD, "x99")
    assert e.value.code == "bad_bga_id"
    assert reg(svc, "Nobody", GOOD, "").account.id == "P1"                              # empty: a new player


def test_an_id_that_already_has_an_account_is_not_available_again():
    store = MemoryStore()
    seeds = ListSeedIndex([BgaPlayer("500", "New Name", 260, None, 9, "2021"), BgaPlayer("500", "Old Name", 200, None, 5, "2020")])      # one player, renamed
    svc = AccountService(store, seeds, FastHasher(), Clock())
    assert svc.bga_player("500")["name"] == "New Name" and svc.bga_player("500")["elo"] == 260        # the latest name and Elo
    reg(svc, "Someone", GOOD, "500")
    assert svc.bga_player("500")["available"] is False
    with pytest.raises(AccountError) as e:
        reg(svc, "New Name", GOOD, "500")
    assert e.value.code == "bga_id_taken"
    assert reg(svc, "New Name", GOOD).account.id == "P1"                               # a new player instead: no seed
    assert store.by_username("new name").rating == 100                                   # (a new player starts at 100, owner 2026-12-18)


def test_passwords_must_be_long_and_not_trivial(svc):
    for bad in ("short", "a" * 129, "aaaaaaaaaaaa", "password123", None):
        with pytest.raises(AccountError):
            reg(svc, "Alice", bad)
    with pytest.raises(AccountError):
        reg(svc, "Alice Wonder", "alice wonder")                                       # the name itself
    assert svc.store.by_username("alice") is None


def test_login_logout_and_the_cookie_token(svc):
    _, token = make_account(svc, "Alice")
    assert svc.account_for(token).id == "P1"
    svc.logout(token)
    assert svc.account_for(token) is None
    acc, token = svc.login("ALICE", GOOD)
    assert acc.id == "P1" and svc.account_for(token).username == "Alice"
    assert svc.login(" Alice@Example.TEST ", GOOD)[0].id == "P1"                             # by email too, any case
    for name, pw in (("alice", "wrong password!"), ("nobody", GOOD)):
        with pytest.raises(AccountError) as e:
            svc.login(name, pw)
        assert e.value.status == 401 and e.value.code == "bad_login"                       # one message for a wrong name and a wrong password
    assert svc.account_for(None) is None and svc.account_for("garbage") is None


def test_a_session_expires_after_30_days_and_slides_when_used(svc):
    _, token = make_account(svc, "Alice")
    clock = svc.clock
    clock.now += timedelta(days=20)
    assert svc.account_for(token)                                                          # used: pushed forward
    clock.now += timedelta(days=20)
    assert svc.account_for(token)                                                          # 40 days after login, but used 20 days ago
    clock.now += timedelta(days=31)
    assert svc.account_for(token) is None


def test_too_many_failed_logins_lock_the_name_for_a_while(svc):
    make_account(svc, "Alice")
    for _ in range(8):
        with pytest.raises(AccountError):
            svc.login("alice", "wrong password!", ip="1.2.3.4")
    with pytest.raises(AccountError) as e:
        svc.login("alice", GOOD, ip="1.2.3.4")                                             # even the right password is refused now
    assert e.value.status == 429
    svc.clock.now += timedelta(minutes=16)
    assert svc.login("alice", GOOD, ip="1.2.3.4")[0].id == "P1"


def test_public_view_has_no_hash(svc):
    pub = svc.public(reg(svc, "Alice", GOOD).account)
    assert "hash" not in str(pub) and pub["id"] == "P1" and pub["rating"] == 100


def test_the_real_argon2_hasher_round_trips_and_rejects():
    h = Argon2Hasher()
    hashed = h.hash(GOOD)
    assert hashed.startswith("$argon2id$") and h.verify(hashed, GOOD) and not h.verify(hashed, "nope nope nope") and not h.verify("garbage", GOOD)


# ---- email accounts (docs/email_sso_plan.md)

def test_emails_are_checked_and_unique(svc):
    assert normalise_email("  Ann@Example.COM ") == ("Ann@Example.COM", "ann@example.com")
    for bad in ("", None, "ann", "ann@", "@x.com", "a b@x.com", "ann@x", "ann@-x.com", "a" * 250 + "@x.com"):
        with pytest.raises(AccountError):
            normalise_email(bad)
    with pytest.raises(AccountError) as e:
        svc.register("Ann", GOOD)                                                           # D3: an email is needed
    assert e.value.code == "bad_email"
    reg(svc, "Ann", email="ann@x.com")
    with pytest.raises(AccountError) as e:
        reg(svc, "Bob", email="ANN@x.com")
    assert e.value.code == "email_taken"
    assert reg(svc, "Bob", email="bob@x.com").account.id == "P2"                             # the refused one used no number


def test_an_unconfirmed_account_cannot_log_in_until_the_link_is_opened(svc):
    r = reg(svc, "Alice")
    assert r.email_sent and not r.account.email_confirmed_at
    mail = svc.mailer.last("alice@example.test")
    assert "Confirm" in mail.subject and "/account-confirm#token=" in mail.link and mail.link in mail.text
    with pytest.raises(AccountError) as e:
        svc.login("alice", GOOD)
    assert e.value.status == 403 and e.value.code == "email_unconfirmed"
    with pytest.raises(AccountError):
        svc.login("alice", "wrong password!")                                               # a wrong password says nothing about the email
    acc, token = svc.confirm_email(token_of(mail.link))
    assert acc.email_confirmed_at and svc.account_for(token).id == acc.id                    # the link logs in
    with pytest.raises(AccountError) as e:
        svc.confirm_email(token_of(mail.link))                                              # once only
    assert e.value.code == "bad_link"
    assert svc.login("alice", GOOD)[0].id == acc.id


def test_the_confirmation_link_expires_and_can_be_sent_again(svc):
    reg(svc, "Alice")
    first = svc.mailer.last().link
    svc.clock.now += timedelta(hours=25)
    with pytest.raises(AccountError):
        svc.confirm_email(token_of(first))
    svc.resend_confirmation("Alice")
    second = svc.mailer.last().link
    assert second != first and svc.confirm_email(token_of(second))[0].email_confirmed_at
    n = len(svc.mailer.outbox)
    svc.resend_confirmation("alice")                                                         # confirmed: nothing is sent, and the answer is the same
    svc.resend_confirmation("nobody at all")
    assert len(svc.mailer.outbox) == n


def test_resending_is_limited(svc):
    reg(svc, "Alice")
    for _ in range(5):
        svc.resend_confirmation("alice@example.test", ip="9.9.9.9")
    assert len(svc.mailer.outbox) == 3                                                       # three links an hour, the signup's included
    links = [token_of(m.link) for m in svc.mailer.outbox]
    with pytest.raises(AccountError):
        svc.confirm_email(links[0])                                                         # a newer link ends the older ones
    assert svc.confirm_email(links[-1])


def test_unconfirmed_accounts_are_deleted_after_a_week(svc):
    reg(svc, "Alice", bga=None)
    svc.clock.now += timedelta(days=8)
    assert svc.check("alice")["available"] is True                                            # the name is free again
    assert reg(svc, "Alice").account.id == "P2"
    with pytest.raises(AccountError):
        svc.login("alice", GOOD)


def test_forgot_and_reset_password(svc):
    acc, first = make_account(svc, "Alice")
    _, second = svc.login("alice", GOOD)
    svc.forgot("ALICE")
    mail = svc.mailer.last()
    assert "Reset" in mail.subject and "/account-reset#token=" in mail.link
    with pytest.raises(AccountError) as e:
        svc.reset(token_of(mail.link), "short")                                              # a bad password does not use up the link
    assert e.value.code == "bad_password"
    _, token = svc.reset(token_of(mail.link), "another long password")
    assert svc.account_for(first) is None and svc.account_for(second) is None and svc.account_for(token).id == acc.id
    assert "changed" in svc.mailer.last().subject
    with pytest.raises(AccountError):
        svc.reset(token_of(mail.link), "yet another password")                               # once only
    with pytest.raises(AccountError):
        svc.login("alice", GOOD)
    assert svc.login("alice@example.test", "another long password")[0].id == acc.id


def test_forgot_says_nothing_and_sends_nothing_without_a_confirmed_email(svc):
    reg(svc, "Ann")                                                                          # not confirmed
    svc.forgot("ann")
    svc.forgot("nobody")
    svc.forgot("nobody@example.test")
    assert [m.subject for m in svc.mailer.outbox] == ["Confirm your Park Nova account"]


def test_a_reset_link_lives_30_minutes(svc):
    make_account(svc, "Alice")
    svc.forgot("alice")
    link = svc.mailer.last().link
    svc.clock.now += timedelta(minutes=31)
    with pytest.raises(AccountError):
        svc.reset(token_of(link), "another long password")


def test_changing_the_password_ends_the_other_sessions(svc):
    acc, first = make_account(svc, "Alice")
    _, second = svc.login("alice", GOOD)
    with pytest.raises(AccountError) as e:
        svc.change_password(acc, "wrong password!", "another long password")
    assert e.value.code == "bad_password"
    _, token = svc.change_password(acc, GOOD, "another long password")
    assert svc.account_for(first) is None and svc.account_for(second) is None and svc.account_for(token)
    assert "changed" in svc.mailer.last().subject


def test_changing_the_email_needs_the_new_address_confirmed(svc):
    acc, _ = make_account(svc, "Alice")
    make_account(svc, "Bob")
    with pytest.raises(AccountError) as e:
        svc.change_email(acc, GOOD, "bob@example.test")
    assert e.value.code == "email_taken"
    with pytest.raises(AccountError):
        svc.change_email(acc, "wrong password!", "new@example.test")
    svc.change_email(acc, GOOD, "New@Example.test")
    mail = svc.mailer.last()
    assert mail.to == "New@Example.test" and svc.store.by_id(acc.id).email == "alice@example.test"          # not changed yet
    svc.confirm_email(token_of(mail.link))
    now = svc.store.by_id(acc.id)
    assert now.email == "New@Example.test" and now.email_confirmed_at
    told = svc.mailer.last("alice@example.test")
    assert "changed" in told.subject and "N***@Example.test" in told.text                   # the old address is told, masked
    assert svc.login("new@example.test", GOOD)[0].id == acc.id


def test_deleting_frees_the_email(svc):
    acc, _ = make_account(svc, "Alice")
    svc.delete(acc, GOOD)
    assert svc.store.by_email("alice@example.test") is None
    assert make_account(svc, "Alice Again", email="alice@example.test")[0].id != acc.id


# ---- Google (docs/email_sso_plan.md 3.3)

def g(sub="g-1", email="alice@example.test", verified=True):
    return GoogleUser(sub, email, verified, "Alice A.")


def test_a_new_google_player_chooses_a_name_and_has_no_password(svc):
    assert svc.google_login(g()) == (None, None)
    acc, token = svc.google_signup(g(), "Alice", None)
    assert acc.email_confirmed_at and acc.password_hash == "" and svc.account_for(token).id == acc.id
    with pytest.raises(AccountError):
        svc.login("alice", "")                                                               # no password: only Google
    acc2, _ = svc.google_login(g())
    assert acc2.id == acc.id
    with pytest.raises(AccountError) as e:
        svc.google_signup(g(), "Alice Two")
    assert e.value.code == "google_in_use"
    assert svc.settings(acc) == {"email": "alice@example.test", "email_confirmed": True, "has_password": False, "google": {"email": "alice@example.test"}}


def test_google_links_itself_to_a_confirmed_account_with_its_email(svc):
    acc, _ = make_account(svc, "Alice")
    got, token = svc.google_login(g(email="ALICE@example.test"))
    assert got.id == acc.id and token
    assert svc.store.identity("google", "g-1")["account_id"] == acc.id
    with pytest.raises(AccountError):
        svc.google_login(g(sub="g-2", verified=False))                                       # an unverified Google email is never trusted


def test_google_replaces_an_unconfirmed_account_with_its_email(svc):
    squatter = reg(svc, "Mallory", email="alice@example.test").account                        # made with Alice's address, never confirmed
    assert svc.google_login(g()) == (None, None)                                              # Alice is not let into it...
    assert svc.store.by_id(squatter.id) is None                                               # ...and it is gone, with its password
    acc, _ = svc.google_signup(g(), "Alice")
    assert acc.email == "alice@example.test"


def test_unlinking_google_needs_a_password(svc):
    acc, _ = svc.google_signup(g(), "Alice")
    with pytest.raises(AccountError) as e:
        svc.unlink_google(acc)
    assert e.value.code == "last_login_way"
    acc, _ = svc.change_password(acc, None, "another long password")                         # a Google-only account sets a password without a current one
    svc.unlink_google(acc)
    assert svc.store.identities_of(acc.id) == [] and svc.login("alice", "another long password")[0].id == acc.id


def test_linking_google_to_a_second_account_is_refused(svc):
    a, _ = make_account(svc, "Alice")
    b, _ = make_account(svc, "Bob")
    svc.link_google(a, g(sub="g-a"))
    svc.link_google(a, g(sub="g-a"))                                                          # again: nothing changes
    with pytest.raises(AccountError) as e:
        svc.link_google(b, g(sub="g-a"))
    assert e.value.code == "google_in_use"
    with pytest.raises(AccountError) as e:
        svc.link_google(a, g(sub="g-other"))
    assert e.value.code == "google_linked"


def test_a_google_only_account_is_deleted_by_typing_its_name(svc):
    acc, _ = svc.google_signup(g(), "Alice")
    with pytest.raises(AccountError):
        svc.delete(acc, None, "Bob")
    svc.delete(acc, None, " alice ")
    assert svc.store.identity("google", "g-1") is None and svc.store.by_email("alice@example.test") is None


def test_the_starting_elo_is_the_current_bga_elo_or_the_peak_minus_100_whichever_is_higher():
    """The colleague's rule (the signup form: "your current BGA Elo or your peak Elo minus 100, whichever is higher")."""
    high_peak = BgaPlayer("601", "Peaked", 500.0, None, 80, "", peak_elo=750.0, as_of="2026-12-21T04:00:00+00:00")
    low_peak = BgaPlayer("602", "Steady", 500.0, None, 80, "", peak_elo=560.0)
    assert (high_peak.start_elo, low_peak.start_elo, BgaPlayer("603", "Old row", 420.0).start_elo) == (650.0, 500.0, 420.0)
    svc = AccountService(MemoryStore(), ListSeedIndex([high_peak, low_peak]), FastHasher(), Clock())
    p = svc.bga_player("601")
    assert (p["elo"], p["peak_elo"], p["start_elo"], p["as_of"]) == (500, 750, 650, "2026-12-21T04:00:00+00:00")
    a, b = reg(svc, "Peaked here", GOOD, "601"), reg(svc, "Steady here", GOOD, "602")
    assert (a.account.rating, a.account.bga_elo_seed) == (650.0, 650.0)
    assert (b.account.rating, b.account.bga_elo_seed) == (500.0, 500.0)
