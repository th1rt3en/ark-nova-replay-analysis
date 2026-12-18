"""The Winter theme's cards (owner 2026-12-18, changelog 192): the cards whose photo BGA's winter art replaces, drawn like every card by
scripts/build_cards.py, into web/cards/winter/<key>.webp (360 x 503) and web/cards_large/winter/<key>.webp (745 x 1040).

BGA's winter folder (bga_ui_screenshots/winter/img/) has a photo for every card, but only these differ from the regular ones by more than the export
(checked by eye): 16 animals (snow photos), 20 sponsors (new photos), and 2 cells of the project sheet (P128 Aquatic: an iceberg, P129 Geological: a
snowy mountain; the winter sheet has an extra 7th row that our 6 x 6 sheet layout does not use, so it is cut to the regular 2262 x 1596). The Marine
Worlds animals of the winter folder differ only in colour and are left out; S274_VC (Victory Column) shows the Emu Cup photo and does not change.

The script puts the winter photos into scripts/cardgen/site/img for the run, keeps the regular web/cards/<key>.webp aside, draws the cards, moves the
new ones into the winter folders and puts everything regular back. Needs what build_cards.py needs.  python scripts/build_winter_cards.py
The list of keys must match WINTER_CARDS in web/js/winter.js.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
IMG = ROOT / "scripts" / "cardgen" / "site" / "img"
WIN = ROOT / "bga_ui_screenshots" / "winter" / "img"
WEB = ROOT / "web"
ANIMALS = ("A406_SiberianTiger A411_GrizzlyBear A413_Cougar A415_Raccoon A417_Wolf A418_EurasianLynx A433_GiantPanda A434_RedPanda A437_Muskox "
           "A438_Reindeer A442_Moose A443_RedDeer A444_AlpineIbex A458_JapaneseMacaque A503_SnowyOwl A521_Horse").split()
SPONSORS = ("S204_ScienceMuseum S209_TechnologyInstitute S216_TalentedCommunicator S223_ScienceInstitute S226_ForeignInstitute S240_ExpertInHerbivores "
            "S245_Aquarium S246_CableCar S255_AdventurePlayground S256_WaterPlayground S257_SideEntrance S258_NativeSeabirds S260_NativeFarmAnimals "
            "S262_Explorer S265_FranchiseBusiness S269_ConferenceOnAustralia S270_MarineResearchExpedition S272_ExpansionArea S274_MascotStatue "
            "S277_FieldResearchTypeDOrcas").split()
PROJECTS = ["P128", "P129"]
KEYS = [n.split("_")[0] for n in ANIMALS + SPONSORS] + PROJECTS


def main() -> None:
    swaps = [(IMG / "animals" / f"{n}.jpg", WIN / "animals" / "winter" / f"{n}.jpg") for n in ANIMALS]
    swaps += [(IMG / "sponsors" / f"{n}.jpg", WIN / "sponsors" / "winter" / f"{n}.jpg") for n in SPONSORS]
    keep = Path(tempfile.mkdtemp())
    saved = [IMG / "projects.jpg"] + [dst for dst, _ in swaps]
    saved += [WEB / d / f"{k}.webp" for d in ("cards", "cards_large") for k in KEYS]
    saved += [WEB / "project_strips" / f"{k}.webp" for k in PROJECTS] + [WEB / "project_strips" / "cubes.json"]          # (build_cards.py redraws the strips of P### too)
    for i, p in enumerate(saved):
        if p.exists():
            shutil.copy2(p, keep / str(i))
    try:
        for dst, src in swaps:
            shutil.copy(src, dst)
        Image.open(WIN / "winter-projects.jpg").convert("RGB").crop((0, 0, 2262, 1596)).save(IMG / "projects.jpg", quality=95)
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_cards.py"), "--only", ",".join(KEYS)], check=False)
        for d in ("cards", "cards_large"):
            (WEB / d / "winter").mkdir(parents=True, exist_ok=True)
            for k in KEYS:
                shutil.copy(WEB / d / f"{k}.webp", WEB / d / "winter" / f"{k}.webp")
    finally:
        for i, p in enumerate(saved):
            if (keep / str(i)).exists():
                shutil.copy2(keep / str(i), p)
        shutil.rmtree(keep, ignore_errors=True)
    print(f"{len(KEYS)} winter cards written to web/cards/winter and web/cards_large/winter")


if __name__ == "__main__":
    main()
