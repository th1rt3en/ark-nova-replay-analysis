"""The profile pictures (accounts/avatars.py, api/avatars.py): the JPEG is checked and cleaned, the stores alike, five uploads a day, the monthly limit of Google's check, the admin's tools."""
import base64
import datetime
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ark_nova.accounts import imagecheck
from ark_nova.accounts.avatars import MAX_BYTES, SPONSOR_FACES, AvatarService, animal_keys, clean_jpeg
from ark_nova.accounts.seeds import NoSeeds
from ark_nova.accounts.service import AccountError, AccountService
from ark_nova.accounts.store import MemoryStore, SqliteStore
from ark_nova.api.main import create_app
from ark_nova.config import Settings

from account_helpers import GOOD, make_account, signup
from test_accounts_service import FastHasher

# grey squares with an EXIF block ("SecretCam") and a comment ("secret note"): 256 px, 256 px progressive, 128 px
OK = "/9j/4AAQSkZJRgABAQAAAQABAAD/4QAsRXhpZgAATU0AKgAAAAgAAQEPAAIAAAAKAAAAGgAAAABTZWNyZXRDYW0A//4ADXNlY3JldCBub3Rl/9sAQwAbEhQXFBEbFxYXHhwbIChCKyglJShROj0wQmBVZWRfVV1baniZgWpxkHNbXYW1hpCeo6utq2eAvMm6pseZqKuk/8AACwgBAAEAAQERAP/EABUAAQEAAAAAAAAAAAAAAAAAAAAE/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQAAPwCQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH//Z"
PROGRESSIVE = "/9j/4AAQSkZJRgABAQAAAQABAAD/4QAsRXhpZgAATU0AKgAAAAgAAQEPAAIAAAAKAAAAGgAAAABTZWNyZXRDYW0A//4ADXNlY3JldCBub3Rl/9sAQwAbEhQXFBEbFxYXHhwbIChCKyglJShROj0wQmBVZWRfVV1baniZgWpxkHNbXYW1hpCeo6utq2eAvMm6pseZqKuk/8IACwgBAAEAAQERAP/EABUAAQEAAAAAAAAAAAAAAAAAAAAE/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQAAPwCQAAAAAAAAAAAAAAAAAAAAAAAAAAD/xAAVAAEBAAAAAAAAAAAAAAAAAAAABP/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AkAAAAAAAAAAAAAAAAAAAAAAAAAAA/9k="
SMALL = "/9j/4AAQSkZJRgABAQAAAQABAAD/4QAsRXhpZgAATU0AKgAAAAgAAQEPAAIAAAAKAAAAGgAAAABTZWNyZXRDYW0A//4ADXNlY3JldCBub3Rl/9sAQwAbEhQXFBEbFxYXHhwbIChCKyglJShROj0wQmBVZWRfVV1baniZgWpxkHNbXYW1hpCeo6utq2eAvMm6pseZqKuk/8AACwgAgACAAQERAP/EABUAAQEAAAAAAAAAAAAAAAAAAAAE/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQAAPwCQAAAAAAAAAAAAAAAAAAAAAAAAAAAf/9k="
RAW = base64.b64decode(OK)
NOW = datetime.datetime(2026, 12, 22, 12, tzinfo=datetime.timezone.utc)


@pytest.fixture(params=[MemoryStore, SqliteStore])
def svc(request):
    return AccountService(request.param(), NoSeeds(), FastHasher())


def code(fn, *args):
    with pytest.raises(AccountError) as e:
        fn(*args)
    return e.value.code


def test_only_a_jpeg_of_the_right_size_is_taken_and_only_the_picture_is_kept():
    for raw in (RAW, base64.b64decode(PROGRESSIVE)):
        out = clean_jpeg(raw + b"<script>")
        assert out[:2] == b"\xff\xd8" and out[-2:] == b"\xff\xd9" and b"secret" not in out.lower() and b"<script>" not in out
        assert clean_jpeg(out) == out
    for bad in (b"", b"\xff\xd8", b"\x89PNG....", b"<svg/>", RAW[:-2], RAW[:200], base64.b64decode(SMALL), b"\xff\xd8\xff\xd9"):
        assert code(clean_jpeg, bad) == "bad_picture"
    for cut in range(2, len(RAW)):                                       # (a broken file never raises anything else)
        assert code(clean_jpeg, RAW[:cut]) == "bad_picture"
    assert code(clean_jpeg, RAW + b"x" * MAX_BYTES) == "too_large"


def test_upload_replace_remove_and_the_limit_of_a_day(svc):
    acc, _ = make_account(svc, "Panda")
    now = [NOW]
    av = AvatarService(svc.store, now=lambda: now[0])
    assert svc.public(acc)["avatar_url"] is None and av.urls(["Panda", None, "nobody"]) == {}
    name = av.upload(acc, OK)
    url = f"/api/avatars/{acc.id}/{name}.jpg"
    assert svc.public(svc.store.by_id(acc.id))["avatar_url"] == url and av.urls(["PANDA", "nobody"]) == {"PANDA": url}
    assert av.picture(acc.id, name) == clean_jpeg(RAW) and av.picture(acc.id, "other") is None and av.picture("P99", name) is None
    second = av.upload(acc, PROGRESSIVE)
    assert second != name and av.picture(acc.id, name) is None and av.picture(acc.id, second)
    av.remove(acc.id)
    assert av.picture(acc.id, second) is None and av.picture(acc.id, "") is None and av.urls(["Panda"]) == {}
    for _ in range(3):
        av.upload(acc, OK)
    assert code(av.upload, acc, OK) == "too_many_pictures"
    now[0] += datetime.timedelta(days=1)
    av.upload(acc, OK)
    for bad in (None, 5, "not base64!", ""):
        assert code(av.upload, acc, bad) == "bad_picture"


def test_an_animal_of_the_cards_is_a_picture_without_an_upload(svc):
    acc, _ = make_account(svc, "Panda")
    av = AvatarService(svc.store, now=lambda: NOW)
    name = av.upload(acc, OK)
    av.choose_animal(acc, "A514")
    assert svc.public(svc.store.by_id(acc.id))["avatar_url"] == "/animal_faces/A514.webp" and av.urls(["Panda"]) == {"Panda": "/animal_faces/A514.webp"}
    assert av.picture(acc.id, name) is None and av.picture(acc.id, "A514") is None                 # (the upload is gone)
    for bad in (None, 5, "", "A999", "S201", "../A514", ["A514"]):
        assert code(av.choose_animal, acc, bad) == "no_animal"
    av.block(acc.id, True)
    av.choose_animal(acc, "A434")                                         # (a blocked player may still take an animal)
    assert svc.store.by_id(acc.id).avatar == "A434"
    av.remove(acc.id)
    assert svc.store.by_id(acc.id).avatar == ""
    svc.delete(svc.store.by_id(acc.id), GOOD)
    av.choose_animal(acc, "A514")
    assert svc.store.by_id(acc.id).avatar == ""


def test_a_person_of_the_sponsor_cards_is_a_picture_too(svc):
    acc, _ = make_account(svc, "Panda")
    av = AvatarService(svc.store)
    for key in sorted(SPONSOR_FACES):
        av.choose_animal(acc, key)
        assert svc.public(svc.store.by_id(acc.id))["avatar_url"] == f"/animal_faces/{key}.webp"
    assert code(av.choose_animal, acc, "S201") == "no_animal"          # (a sponsor card without a face)


def test_every_animal_has_a_face_and_a_name_as_in_the_log():
    web = Path(__file__).resolve().parents[2] / "web"
    rows = json.loads((web / "animal_faces" / "animals.json").read_text("utf-8"))
    names = {r["key"]: r["name"] for r in rows}
    people = json.loads((web / "animal_faces" / "people.json").read_text("utf-8"))
    assert {p["key"] for p in people} == SPONSOR_FACES - {"S267"} and [p["name"] for p in people] == sorted(p["name"] for p in people) and all((web / "animal_faces" / f"{k}.webp").exists() for k in SPONSOR_FACES)
    assert [r["key"] for r in rows if r.get("sponsor")] == ["S267"] and names["S267"] == "Farm Cat"
    assert set(names) == animal_keys() | {"S267"} and all((web / "animal_faces" / f"{k}.webp").stat().st_size > 2000 for k in names)
    assert [names[k] for k in ("A559", "A519", "A518", "A410")] == ["Coquerel's Sifaka", "(Domestic) Goat", "Lesser Bird-of-paradise", "Yellow-Throated Marten"]
    assert all((web / "badges" / f"{t[0].upper()}{t[1:]}.webp").exists() for r in rows for t in r["tags"])
    featured = re.findall(r"'([AS]\d{3})'", (web / "js" / "animal-picker.js").read_text("utf-8").split("const FEATURED = [")[1].split("]")[0])
    assert names[featured[0]] == "Emu" and len(set(featured)) == len(featured) and [r["key"] for r in rows if r["key"] in featured[1:]] == featured[1:]          # (by name)


def test_a_blocked_account_loses_its_picture_until_it_is_allowed_again(svc):
    acc, _ = make_account(svc, "Panda")
    av = AvatarService(svc.store, now=lambda: NOW)
    name = av.upload(acc, OK)
    av.block(acc.id, True)
    assert av.picture(acc.id, name) is None and code(av.upload, acc, OK) == "pictures_blocked" and not svc.store.save_avatar(acc.id, "x", OK, "")
    row = svc.store.directory_page("panda", "", "name", False, 0, 20)["accounts"][0]
    assert row["avatar_blocked"] == 1 and row["avatar"] == ""
    av.block(acc.id, False)
    assert av.upload(acc, OK) == name


def test_a_deleted_account_has_no_picture(svc):
    acc, _ = make_account(svc, "Panda")
    av = AvatarService(svc.store, now=lambda: NOW)
    name = av.upload(acc, OK)
    svc.delete(svc.store.by_id(acc.id), GOOD)
    assert svc.store.by_id(acc.id).avatar == "" and av.picture(acc.id, name) is None and not svc.store.save_avatar(acc.id, name, OK, "")


def test_googles_check_refuses_and_is_never_asked_more_often_than_allowed(svc):
    acc, _ = make_account(svc, "Panda")
    asked, answer, now = [], [False], [NOW]

    def check(data):
        asked.append(data)
        if answer[0] == "down":
            raise OSError("no answer")
        return answer[0]
    av = AvatarService(svc.store, check, 3, now=lambda: now[0])
    assert code(av.upload, acc, OK) == "picture_refused" and svc.store.by_id(acc.id).avatar == ""
    answer[0] = "down"
    assert av.upload(acc, OK)                                             # (no answer: the picture is kept)
    answer[0] = None
    assert av.upload(acc, OK) and len(asked) == 3
    answer[0] = False
    assert av.upload(acc, OK) and len(asked) == 3                         # the month's checks are used up: not asked, kept
    now[0] = datetime.datetime(2027, 1, 1, 3, tzinfo=datetime.timezone.utc)          # (still December in Pacific time, where Google counts)
    assert av.upload(acc, OK) and len(asked) == 3
    now[0] = datetime.datetime(2027, 1, 1, 9, tzinfo=datetime.timezone.utc)
    assert code(av.upload, acc, OK) == "picture_refused" and len(asked) == 4
    assert AvatarService(svc.store, check, 0, now=lambda: now[0]).upload(acc, OK) and len(asked) == 4


def test_what_the_ratings_of_google_mean():
    said = lambda **k: imagecheck.verdict({"responses": [{"safeSearchAnnotation": {"adult": "UNLIKELY", "violence": "POSSIBLE", "racy": "LIKELY", **k}}]})          # noqa: E731
    assert said() is True and said(adult="LIKELY") is False and said(violence="VERY_LIKELY") is False and said(racy="VERY_LIKELY") is False
    assert imagecheck.verdict({"responses": [{"error": {"code": 14}}]}) is None and imagecheck.verdict({}) is None


def test_the_routes():
    svc = AccountService(MemoryStore(), NoSeeds(), FastHasher())
    app = create_app(Settings(), accounts=svc)
    c, admin, visitor = TestClient(app), TestClient(app), TestClient(app)
    assert visitor.post("/api/avatars", json={"image": OK}).status_code == 401
    me = signup(c, "Panda").json()["account"]
    assert c.post("/api/avatars", json={"image": OK}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/avatars", json={"image": "A" * 100_000}).status_code == 413
    url = c.post("/api/avatars", json={"image": OK}).json()["account"]["avatar_url"]
    assert c.get("/api/auth/me").json()["account"]["avatar_url"] == url
    r = visitor.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.headers["x-content-type-options"] == "nosniff" and r.content == clean_jpeg(RAW)
    boss = signup(admin, "Boss").json()["account"]
    ask = lambda client, action, who=me["id"]: client.post("/api/admin/avatars", json={"account": who, "action": action})          # noqa: E731
    assert ask(visitor, "remove").status_code == 401 and ask(c, "remove").status_code == 403 and ask(admin, "remove").status_code == 403
    svc.store.grant_role(boss["id"], "admin", "script", "2026-12-22T00:00:00")
    assert admin.get("/api/admin/accounts/directory?q=panda").json()["accounts"][0]["avatar_url"] == url
    assert ask(admin, "explode").status_code == 422 and ask(admin, "remove", "P99").status_code == 404
    assert ask(admin, "remove").status_code == 200 and visitor.get(url).status_code == 404
    assert ask(admin, "block").status_code == 200 and c.post("/api/avatars", json={"image": OK}).json()["status"] == "pictures_blocked"
    assert ask(admin, "allow").status_code == 200 and c.post("/api/avatars", json={"image": OK}).status_code == 200
    assert [r["action"] for r in svc.store.audit_log()] == ["picture_allow", "picture_block", "picture_remove"]
    assert c.post("/api/avatars/animal", json={"animal": "A514"}).json()["account"]["avatar_url"] == "/animal_faces/A514.webp" and c.get("/api/auth/me").json()["account"]["avatar_url"] == "/animal_faces/A514.webp"
    assert c.post("/api/avatars/animal", json={"animal": "A000"}).status_code == 422 and visitor.post("/api/avatars/animal", json={"animal": "A514"}).status_code == 401
    out = c.post("/api/avatars/remove", json={}).json()["account"]
    assert out["avatar_url"] is None and out["roles"] == []
