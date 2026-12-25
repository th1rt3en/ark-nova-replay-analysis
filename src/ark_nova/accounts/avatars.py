"""The profile pictures of the players: one per account, either an uploaded one (a JPEG of SIZE x SIZE pixels) or a face from the cards, an animal or a person (`accounts.avatar` = the card's key;
the pictures are files of the site, web/animal_faces).

The browser crops and shrinks the photo (web/js/account-picture.js); the server trusts none of that: `clean_jpeg` accepts only a JPEG of that size, at most MAX_BYTES, and keeps only the
parts that draw the picture (no EXIF, so no place or camera; no comments, nothing after the end). The store keeps the bytes as base64 text (`account_avatars`) and the picture's hash on the
account (`accounts.avatar`, "" = none), so every page that has the account has the address of its picture, and a new picture has a new address.

Before a picture is kept, Google's SafeSearch may look at it (`accounts/imagecheck.py`), at most `checks_per_month` times a month (AVATAR_CHECKS_PER_MONTH): the first 1,000 a month are free
and the check must never cost anything (owner 2026-12-22). When the month's checks are used up, or Google does not answer, the picture is kept without the check; an admin can remove it.
"""
import base64
import binascii
import datetime
import functools
import hashlib
import json
import logging
import threading
import time
from pathlib import Path
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from ark_nova.accounts.service import AccountError, avatar_url, lookup_name

log = logging.getLogger(__name__)
SIZE = 256
MAX_BYTES = 60_000
MAX_BODY = MAX_BYTES * 4 // 3 + 200                    # the JSON of the upload: {"image": "<base64>"}
CHANGES_PER_DAY = 5                                    # uploads one account may send per day (UTC), the refused ones too
NAMES_TTL = 60.0                                       # seconds the pictures of a list of names are remembered (the lobby list is asked for every few seconds)

NOT_A_PICTURE = AccountError(422, "bad_picture", "This file could not be used. Choose a JPG, PNG or WebP picture.")


def clean_jpeg(raw: bytes) -> bytes:
    """The same picture with only the segments that draw it. Raises NOT_A_PICTURE for anything that is not a whole JPEG of SIZE x SIZE pixels."""
    if len(raw) > MAX_BYTES:
        raise AccountError(413, "too_large", "That picture is too large.")
    if raw[:2] != b"\xff\xd8":
        raise NOT_A_PICTURE
    out, i, sized, scanned = bytearray(b"\xff\xd8"), 2, False, False
    while True:
        if i + 2 > len(raw) or raw[i] != 0xFF:
            raise NOT_A_PICTURE
        mark = raw[i + 1]
        if mark == 0xFF:                               # (a fill byte)
            i += 1
            continue
        if mark == 0xD9:                               # the end; whatever follows is dropped
            if not (sized and scanned):
                raise NOT_A_PICTURE
            return bytes(out + b"\xff\xd9")
        if i + 4 > len(raw):
            raise NOT_A_PICTURE
        end = i + 2 + int.from_bytes(raw[i + 2:i + 4], "big")
        if end < i + 4 or end > len(raw):
            raise NOT_A_PICTURE
        if mark in (0xC0, 0xC1, 0xC2):                 # the frame header: precision, height, width
            if sized or end < i + 10 or (int.from_bytes(raw[i + 5:i + 7], "big"), int.from_bytes(raw[i + 7:i + 9], "big")) != (SIZE, SIZE):
                raise NOT_A_PICTURE
            sized = True
        elif mark == 0xDA:
            if not sized:
                raise NOT_A_PICTURE
            scanned = True
            while end + 1 < len(raw) and not (raw[end] == 0xFF and raw[end + 1] != 0 and not 0xD0 <= raw[end + 1] <= 0xD7):
                end += 1                               # the picture data runs to the next real marker
        elif 0xE0 <= mark <= 0xEF or mark == 0xFE:     # application data (EXIF, colour profiles ...) and comments
            i = end
            continue
        elif mark not in (0xDB, 0xC4, 0xDD):           # quantization and Huffman tables, the restart interval; nothing else belongs in such a picture
            raise NOT_A_PICTURE
        out += raw[i:end]
        i = end


# the sponsor cards whose face can be a picture (owner 2026-12-25): ten people and the Farm Cat; the crops are in data_manual/animal_faces.json, the names in web/animal_faces (scripts/build_animal_faces.py)
SPONSOR_FACES = frozenset("S202 S210 S211 S212 S213 S214 S216 S236 S237 S239 S267".split())


@functools.lru_cache(maxsize=1)
def animal_keys() -> frozenset:
    """The keys of the animal cards ("A514")."""
    rows = json.loads((Path(__file__).resolve().parent.parent / "data" / "animals.json").read_text("utf-8"))
    return frozenset(a["key"] for a in (rows if isinstance(rows, list) else rows.values()))


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class AvatarService:
    def __init__(self, store, check: Optional[Callable[[bytes], Optional[bool]]] = None, checks_per_month: int = 0, now: Callable[[], datetime.datetime] = _now):
        """`check`: the picture's bytes -> True (fine), False (refused) or None (no answer); None = no check."""
        self.store, self.check, self.checks_per_month, self.now = store, check, checks_per_month, now
        self._names: dict[str, tuple[float, Optional[str]]] = {}
        self._lock = threading.Lock()

    def _allowed(self, data: bytes) -> bool:
        if self.check is None or self.checks_per_month <= 0:
            return True
        month = self.now().astimezone(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m")          # (Google counts its free checks by the month in Pacific time)
        try:
            if not self.store.take_counter("avatar_checks:" + month, self.checks_per_month):       # (counted before the call: a call that fails has used one too)
                return True
            return self.check(data) is not False
        except Exception:                              # noqa: BLE001 (owner 2026-12-22: a check that is not available does not stop the uploads)
            log.exception("the check of a profile picture failed")
            return True

    def upload(self, acc, image) -> str:
        """Keeps the picture (base64 text) as the account's; returns its hash."""
        try:
            raw = base64.b64decode(image, validate=True) if isinstance(image, str) else b""
        except (binascii.Error, ValueError):
            raise NOT_A_PICTURE
        data, now = clean_jpeg(raw), self.now()
        said = self.store.reserve_avatar(acc.id, now.strftime("%Y-%m-%d"), CHANGES_PER_DAY)
        if said == "blocked":
            raise AccountError(403, "pictures_blocked", "You can't upload pictures.")
        if said == "limit":
            raise AccountError(429, "too_many_pictures", "You have changed your picture often today. Try again tomorrow.")
        if not self._allowed(data):
            raise AccountError(422, "picture_refused", "This picture can't be used. Choose another one.")
        name = hashlib.sha256(data).hexdigest()[:20]
        if not self.store.save_avatar(acc.id, name, base64.b64encode(data).decode(), now.strftime("%Y-%m-%dT%H:%M:%SZ")):
            raise AccountError(403, "pictures_blocked", "You can't upload pictures.")               # (blocked or deleted while it was checked)
        self._forget()
        return name

    def choose_animal(self, acc, key) -> None:
        """Takes an animal or a person of the cards as the picture; an uploaded one is forgotten. No limit and no check: nothing is uploaded."""
        if not isinstance(key, str) or (key not in animal_keys() and key not in SPONSOR_FACES):
            raise AccountError(422, "no_animal", "No such picture.")
        self.store.remove_avatar(acc.id, key)
        self._forget()

    def remove(self, account_id: str) -> None:
        self.store.remove_avatar(account_id)
        self._forget()

    def block(self, account_id: str, blocked: bool) -> None:
        """A blocked account loses its picture and cannot upload one (it may choose a face from the cards)."""
        self.store.block_avatar(account_id, blocked)
        if blocked:
            self.remove(account_id)

    def picture(self, account_id: str, name: str) -> Optional[bytes]:
        row = self.store.avatar_data(account_id)
        return base64.b64decode(row["data"]) if row and row["avatar"] and row["avatar"] == name and row["data"] else None

    def _forget(self) -> None:
        with self._lock:
            self._names.clear()

    def urls(self, usernames) -> dict[str, str]:
        """{username: the address of the picture} of the players that have one."""
        now, keys = time.monotonic(), {u: lookup_name(u) for u in usernames if u}
        with self._lock:
            known = {k: self._names[k][1] for k in keys.values() if k in self._names and self._names[k][0] > now}
        ask = sorted(set(keys.values()) - set(known))
        if ask:
            got = {k: avatar_url(i, a) for k, (i, a) in self.store.avatars_named(ask).items()}
            with self._lock:
                if len(self._names) > 5000:
                    self._names.clear()
                for k in ask:
                    known[k] = got.get(k)
                    self._names[k] = (now + NAMES_TTL, known[k])
        return {u: known[k] for u, k in keys.items() if known.get(k)}
