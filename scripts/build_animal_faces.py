"""The animals a player can choose as their profile picture (web/animal_faces/): one round-cropped face per animal card, `A514.webp` (256 x 256), and `animals.json` for the picker
(web/js/animal-picker.js): the name as the log writes it and the tags. The same for the people of ten sponsor cards (`S202.webp`, `people.json`) and the Farm Cat (S267, a row of animals.json
with `"sponsor": true`: the picker shows it among the featured ones and finds it, but does not list it under All animals); the server knows them as SPONSOR_FACES (accounts/avatars.py).

The faces are cut from the raw photos of the card generator (scripts/cardgen/site/img/animals), never from the finished cards (their icons cover parts of the faces). Where each face lies is in
data_manual/animal_faces.json: {"A514": [x, y, size]}, the square in pixels of the photo; it was set by eye for every animal (owner 2026-12-22). A square may reach over the edge of the photo
(the muskox: its horns are wider than the photo is high); the edge is mirrored there. The photos of the sponsors are whole cards with their icons (scripts/cardgen/site/img/sponsors): the circle
has to stay clear of the icons, and the upper 565 pixels are the photo. The Primatologist's icons are painted over beside his hair, in assets_src/card_faces. A new animal card needs an entry there, then:

    python scripts/build_animal_faces.py [--only A514 A437] [--data]        (needs Pillow; --data writes only the two JSON files and does not need it)
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
IMG, PAINTED, OUT = ROOT / "scripts" / "cardgen" / "site" / "img", ROOT / "assets_src" / "card_faces", ROOT / "web" / "animal_faces"
SIZE = 256
CAT = "S267"
SPONSOR_PHOTO = (0, 0, 739, 565)          # (the part of a sponsor card that is photo, without the card's own edge on the right)
LOG_NAMES = {"A559": "Coquerel's Sifaka"}                      # (our card data has it without the apostrophe, BGA's log with it)


def build_faces(circles: dict, only=None) -> None:
    from PIL import Image, ImageOps
    photos = {p.name.split("_")[0]: p for p in [*(IMG / "animals").glob("A*_*"), *(IMG / "sponsors").glob("S*_*"), *PAINTED.glob("S*_*")] if "placeholder" not in p.name}
    for key, (x, y, size) in circles.items():
        if only and key not in only:
            continue
        im = Image.open(photos[key]).convert("RGB")
        if key[0] == "S":
            im = im.crop(SPONSOR_PHOTO)
        pad = max(0, -x, -y, x + size - im.width, y + size - im.height)
        if pad:                                                # mirror the edges outwards
            wide = Image.new("RGB", (im.width + 2 * pad, im.height + 2 * pad))
            for i in (-1, 1, 0):
                for j in (-1, 1, 0):
                    part = ImageOps.mirror(im) if i else im
                    wide.paste(ImageOps.flip(part) if j else part, (pad + i * im.width, pad + j * im.height))
            im = wide
        im.crop((x + pad, y + pad, x + pad + size, y + pad + size)).resize((SIZE, SIZE), Image.LANCZOS).save(OUT / f"{key}.webp", quality=84, method=6)


def build_data(circles: dict) -> None:
    from ark_nova.names import nice_name
    animals = json.loads((ROOT / "src" / "ark_nova" / "data" / "animals.json").read_text("utf-8"))
    animals = {a["key"]: a for a in (animals if isinstance(animals, list) else animals.values())}
    missing = sorted(set(animals) - set(circles))
    if missing:
        raise SystemExit(f"no face in data_manual/animal_faces.json for {missing}")
    rows = [{"key": k, "name": LOG_NAMES.get(k) or nice_name(a["name"]), "tags": list(dict.fromkeys(a["tags"]))} for k, a in animals.items()]
    sponsors = {s["key"]: s for s in json.loads((ROOT / "src" / "ark_nova" / "data" / "sponsors.json").read_text("utf-8"))}
    rows.append({"key": CAT, "name": nice_name(sponsors[CAT]["name"]), "tags": sponsors[CAT]["tags"], "sponsor": True})
    people = [{"key": k, "name": nice_name(sponsors[k]["name"])} for k in circles if k[0] == "S" and k != CAT]
    for name, faces in (("animals", rows), ("people", people)):
        faces.sort(key=lambda r: r["name"].replace("(", "").lower())      # ("(Domestic) Goat" is under D)
        (OUT / f"{name}.json").write_text("[\n" + ",\n".join(json.dumps(r) for r in faces) + "\n]\n", "utf-8", newline="\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--data", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    c = json.loads((ROOT / "data_manual" / "animal_faces.json").read_text("utf-8"))
    if not a.data:
        build_faces(c, a.only)
    build_data(c)
