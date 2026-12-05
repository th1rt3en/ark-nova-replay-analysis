"""The end-of-game show (web/js/endshow.js) counts the sponsors with an endgame ability on its stacks: its list must be every sponsor the engine scores
at the end (engine/endgame.py `sponsor_points`, `HIDDEN_ICON_TIERS`, Mascot Statue and Arcade), the ones that score appeal included."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_endshow_lists_every_endgame_sponsor():
    src = (ROOT / "src/ark_nova/engine/endgame.py").read_text(encoding="utf8")
    a = src.index("def sponsor_points")
    b = src.index("\ndef ", a + 10)
    tiers = src[src.index("HIDDEN_ICON_TIERS ="):src.index("\n\n", src.index("HIDDEN_ICON_TIERS ="))]
    engine = set(re.findall(r"S\d{3}", src[a:b])) | set(re.findall(r'"(S\d{3})"', tiers)) | {"S274", "S281"}
    js = (ROOT / "web/js/endshow.js").read_text(encoding="utf8")
    block = js[js.index("const EG_SPONSORS"):js.index("const baseKey")]
    assert set(re.findall(r"'(S\d{3})'", block)) == engine
