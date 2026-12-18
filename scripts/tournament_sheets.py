"""The organizers' sheets of the tournaments played on BGA before the site (Emu Cup S1-S4, Ostrich Owlympics 2024-2026, Snark Nova S1-S7) -> the parsed editions that
`ark_nova.tournaments.archive` writes (its docstring has the shape), with a list of what looked wrong. Read by `scripts/import_tournament_archive.py`.

The sheets are public (shared by link): `download` fetches each as xlsx. The players are linked to their BGA profiles in the sheets (Participants / statistics tabs or the
name cells); a name the links do not know is matched to a known one when it is a near typo (one or two letters, or a unique prefix), else it is kept by name only.
A series header ("A vs. B: 2-0") is the official result: when the games below it disagree (a walkover, a default loss, a game not listed) the header wins, and a tied
game takes the winner the header needs (BGA breaks the tie).
"""
import json
import os
import posixpath
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta

M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"


def rc(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref)
    n = 0
    for ch in m.group(1):
        n = n * 26 + ord(ch) - 64
    return int(m.group(2)) - 1, n - 1


def read(path):
    z = zipfile.ZipFile(path)
    names = set(z.namelist())
    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("{%s}si" % M):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % M)))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for sh in wb.find("{%s}sheets" % M):
        target = rels[sh.get("{%s}id" % R)].lstrip("/")
        target = target if target.startswith("xl/") else "xl/" + target
        root = ET.fromstring(z.read(target))
        grid = {}
        links = {}
        for c in root.iter("{%s}c" % M):
            r, k = rc(c.get("r"))
            v = c.find("{%s}v" % M)
            t = c.get("t")
            f = c.find("{%s}f" % M)
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % M))
            else:
                val = v.text if v is not None else ""
            if f is not None and f.text and "HYPERLINK" in f.text.upper():
                m = re.search(r'HYPERLINK\(\s*"([^"]+)"', f.text, re.I)
                if m:
                    links[(r, k)] = m.group(1)
            if val not in ("", None):
                grid[(r, k)] = val
        rel_path = posixpath.join(posixpath.dirname(target), "_rels", posixpath.basename(target) + ".rels")
        srels = {}
        if rel_path in names:
            srels = {x.get("Id"): x.get("Target") for x in ET.fromstring(z.read(rel_path))}
        hl = root.find("{%s}hyperlinks" % M)
        if hl is not None:
            for h in hl:
                url = srels.get(h.get("{%s}id" % R))
                if not url:
                    continue
                ref = h.get("ref")
                a = ref.split(":")
                r0, c0 = rc(a[0])
                r1, c1 = rc(a[-1])
                for r in range(r0, r1 + 1):
                    for k in range(c0, c1 + 1):
                        links.setdefault((r, k), url)
        n = max([r for r, _ in grid] + [-1]) + 1
        rows = [[] for _ in range(n)]
        for (r, k), v in grid.items():
            row = rows[r]
            while len(row) <= k:
                row.append("")
            row[k] = v
        out[sh.get("name")] = {"rows": rows, "links": links}
    return out


def pid(url):
    m = re.search(r"player\?id=(\d+)", url or "")
    return m.group(1) if m else None


def tid(url):
    m = re.search(r"table=(\d+)", url or "")
    return m.group(1) if m else None




SHEET_IDS = {"emu_s1": "1u8RibRMRSgMKkgpnq6o3ynrf3KpFddfaSMv4X-O5RtY", "emu_s2": "1zGgTAiwAPSxYTp6iplCasRzp4POD1AALpgnYcHmxu2E",
             "emu_s3": "1mwUdxF6k8QHLsuO6MCsFMF7O6BY74GzMeWGlS4y0oFw", "emu_s4": "1vAjJbF5t38F7plpXNATAXgxG4TePxRMeCmXYiTchLy4",
             "ostrich_2024": "1VGXnfLtzzVYBZxHJ99b3OBaUFEsX-0TM3kPyxzWYLgU", "ostrich_2025": "127QARTZMlkdu4qUWS9ejkkBphoyeSjIHdM30uEUmq1U",
             "ostrich_2026": "11iHcE9Ubu_jt2almAFvU1q-PlsYhZtf650JMx5NZ4fA", "snark_nova": "1moB_q3PMHRPW9ywAo_6c6sv3URCvFRAtCRMgS2ut-YU"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
VS = re.compile(r"^\s*(.+?)\s+vs\.?\s+(.+?)\s*(?::?\s+(\d+)\s*[-–]\s*(\d+)|:\s*(\d+)\s*[-–]\s*(\d+))?\s*(\(.*)?$", re.S)
NUM = re.compile(r"^-?\d+(\.\d+)?$")
problems = []


def prob(where, text):
    problems.append(f"{where}: {text}")


def num(v):
    v = str(v).strip()
    return float(v) if NUM.match(v) else None


def map_code(v):
    v = str(v).strip()
    if not v:
        return None
    m = re.search(r"\(([^()]+)\)\s*$", v)
    if m:
        return m.group(1).strip()
    if v.startswith("Artificial Intelligence"):
        return "12"
    if NUM.match(v):
        return str(int(float(v)))
    return v


def excel_date(v):
    x = num(v)
    if x is None or not 40000 < x < 50000:
        return None
    return date(1899, 12, 30) + timedelta(days=int(x))


def table_id(cell, link):
    t = tid(link)
    if t and int(t) > 100000:
        return t
    s = str(cell).strip()
    if re.match(r"^\d+(\.\d+)?(E\d+)?$", s, re.I):
        n = int(float(s))
        return str(n) if n > 100000 else None
    return None


class Tab:
    def __init__(self, wb, name, where):
        self.d = wb[name]
        self.rows, self.links, self.where = self.d["rows"], self.d["links"], where
        self.hdr_row = next((i for i, r in enumerate(self.rows[:6]) if any(str(x).strip() == "ID" for x in r)), None)
        if self.hdr_row is None:
            raise ValueError(f"{where}: no header row")
        h = [str(x).strip() for x in self.rows[self.hdr_row]]
        self.h = h
        self.id_col = h.index("ID")
        p1 = next(i for i, x in enumerate(h) if x in ("Player 1", "White"))
        p2 = next(i for i, x in enumerate(h) if x in ("Player 2", "Black"))
        self.layout = "B" if p2 - p1 == 3 else "A"
        i = p1
        self.mode_col = h.index("Mode") if "Mode" in h else None
        if self.layout == "B":
            self.cols = {"map_a": i, "a": i + 1, "sa": i + 2, "sb": i + 3, "b": i + 4, "map_b": i + 5, "turns": h.index("Turns")}
        else:
            self.cols = {"a": i, "sa": i + 1, "sb": i + 2, "b": i + 3, "turns": h.index("Turns"), "map": h.index("Map") if "Map" in h else None}
        self.title_date = None
        for r in self.rows[: self.hdr_row]:
            for x in r:
                self.title_date = self.title_date or excel_date(x)

    def cell(self, r, k):
        row = self.rows[r]
        return str(row[k]).strip() if k < len(row) else ""

    def parse(self):
        ctx = {}
        series = []
        cur = None
        has_headers = any(VS.match(self.cell(r, self.id_col)) or VS.match(self.cell(r, self.id_col + 1)) for r in range(self.hdr_row + 1, len(self.rows)))
        for r in range(self.hdr_row + 1, len(self.rows)):
            row = self.rows[r]
            if not row:
                continue
            new_ctx = {}
            for k in range(self.id_col):
                v = self.cell(r, k)
                if v:
                    new_ctx[self.h[k] or f"c{k}"] = v
            ctx.update(new_ctx)
            idc = self.cell(r, self.id_col)
            nxt = self.cell(r, self.id_col + 1)
            head = VS.match(idc) if VS.match(idc) and not table_id(idc, None) else (VS.match(nxt) if VS.match(nxt) and not NUM.match(nxt) else None)
            c = self.cols
            sa, sb = num(self.cell(r, c["sa"])), num(self.cell(r, c["sb"]))
            tid = table_id(idc, self.links.get((r, self.id_col)))
            is_game = (tid or idc in ("-", "") or re.match(r"^0+$", idc)) and sa is not None and sb is not None and not head
            if head:
                code = "" if VS.match(idc) else idc
                cur = {"code": code, "a": head.group(1).strip(), "b": head.group(2).strip(), "header_score": [int(head.group(3) or head.group(5)), int(head.group(4) or head.group(6))] if (head.group(3) or head.group(5)) else None,
                       "header_note": (head.group(7) or "").strip("() ") or None, "ctx": dict(ctx), "games": [], "notes": [], "row": r}
                series.append(cur)
                continue
            if is_game:
                a, b = self.cell(r, c["a"]), self.cell(r, c["b"])
                g = {"table": tid, "score": [sa, sb], "turns": self.cell(r, c["turns"]) or None, "row": r}
                if self.layout == "B":
                    g["maps"] = [map_code(self.cell(r, c["map_a"])), map_code(self.cell(r, c["map_b"]))]
                else:
                    g["map"] = map_code(self.cell(r, c["map"])) if c["map"] is not None else None
                if a and b:
                    g["names"] = [a, b]
                if not has_headers and a and b and not (cur and cur.get("label") and not cur["games"]):
                    cur = {"code": "", "a": a, "b": b, "header_score": None, "ctx": dict(ctx), "games": [], "notes": [], "row": r}
                    series.append(cur)
                if cur is None:
                    prob(self.where, f"row {r}: a game outside any series")
                    continue
                if cur.get("label") and not cur["a"] and a:
                    cur["a"], cur["b"] = a, b
                cur["games"].append(g)
                continue
            if not has_headers and new_ctx and not tid and not nxt:
                cur = {"code": idc, "label": list(new_ctx.values())[-1], "a": "", "b": "", "header_score": None, "ctx": dict(ctx), "games": [], "notes": [], "row": r}
                series.append(cur)
                continue
            text = " ".join(str(x).strip() for x in row[self.id_col:] if str(x).strip())
            if text and cur is not None:
                cur["notes"].append(text)
            elif text:
                prob(self.where, f"row {r}: a note outside any series: {text[:60]}")
        return series


def norm(n):
    return re.sub(r"[^a-z0-9]", "", n.lower())


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def players_of(wb):
    out = {}
    for name, d in wb.items():
        for (r, k), url in d["links"].items():
            p = pid(url)
            if not p:
                continue
            row = d["rows"][r] if r < len(d["rows"]) else []
            v = str(row[k]).strip() if k < len(row) else ""
            if v:
                out.setdefault(v, p)
    return out


def bans_of(notes):
    out = {}
    for n in notes:
        for kind in ("Random bans", "Player bans", "Bans"):
            m = re.match(rf"{kind}:\s*(.+)", n)
            if m:
                out[kind.split()[0].lower() if kind != "Bans" else "bans"] = m.group(1).strip().strip("|").strip()
    return out


def stage(name, tabs, wb, where, kind, group_key=None):
    series = []
    for t in tabs:
        g = None
        m = re.search(r"\(([^)]+)\)", t)
        if m and kind == "groups":
            g = m.group(1)
        for s in Tab(wb, t, f"{where} / {t}").parse():
            s["group"] = g or (s["ctx"].get(group_key) if group_key else None)
            s["tab"] = t
            series.append(s)
    return {"name": name, "kind": kind, "series": series}


def emu(key, wb, season):
    tabs = list(wb)
    if season == 1:
        stages = [stage("Group Stage", ["Phase 1", "Phase 2", "Phase 3"], wb, key, "league"),
                  stage("Final Stage", ["Final Stage"], wb, key, "knockout")]
    else:
        order = []
        for prefix, kind in (("Initial Stage (", "groups"), ("Elimination Gauntlet", "gauntlet"), ("Advanced Stage (", "groups"), ("Group Stage (", "groups"),
                             ("Final Stage (Perception)", "knockout"), ("Final Stage (Scavenging)", "knockout")):
            found = [t for t in tabs if t.startswith(prefix)]
            if found:
                nm = prefix.rstrip(" (") if prefix.endswith("(") else prefix
                order.append(stage(nm, found, wb, key, kind, "Flock" if kind == "gauntlet" else None))
        stages = order
    return {"key": key, "circuit": "Emu Cup", "edition": f"Season {season}", "season": season, "stages": stages}


def ostrich(key, wb, year):
    out = []
    for t in wb:
        m = re.match(r"^(\d\d)(\d\d)(?: \(Matches\))?$", t)
        if not m or m.group(1) == "00":
            continue
        mm, yy = int(m.group(1)), 2000 + int(m.group(2))
        st = stage("Knockout", [t], wb, f"{key} / {t}", "knockout")
        table_round = lambda s: re.fullmatch(r"MD\d+|R[1-9]|League", s["ctx"].get("Round", "")) is not None      # (2026: a Swiss or a league before the playoffs)
        if any(table_round(s) for s in st["series"]):
            sw = [s for s in st["series"] if table_round(s)]
            ko = [s for s in st["series"] if not table_round(s)]
            name = "League" if any(s["ctx"].get("Round") == "League" for s in sw) else "Swiss"
            stages = [{"name": name, "kind": "swiss", "series": sw}, {"name": "Playoffs", "kind": "knockout", "series": ko}]
        else:
            stages = [st]
        out.append({"key": f"{key}-{mm:02d}", "circuit": "Ostrich Owlympics", "edition": f"{MONTHS[mm - 1]} {yy}", "year": yy, "month": mm, "stages": [x for x in stages if x["series"]]})
    return sorted(out, key=lambda x: x["month"])


def snark(key, wb):
    out = []
    for t in wb:
        m = re.match(r"^S(\d+)$", t)
        if m:
            out.append({"key": f"{key}-s{m.group(1)}", "circuit": "Snark Nova", "edition": f"Season {m.group(1)}", "season": int(m.group(1)),
                        "stages": [stage("Knockout", [t], wb, f"{key} / {t}", "knockout")]})
    return sorted(out, key=lambda x: x["season"])


def finish(t, names, src):
    """Players by BGA id, series scores checked against the headers."""
    where = f"{t['circuit']} {t['edition']}"
    lower = {k.lower(): v for k, v in names.items()}
    unknown = set()
    aliases = {}

    def pid(n):
        if not n:
            return None
        p = names.get(n) or lower.get(n.lower())
        if not p:
            key = norm(n)
            best = sorted((lev(key, norm(k)), k) for k in names if abs(len(norm(k)) - len(key)) <= 2)
            pre = [k for k in names if len(n) >= 5 and k.lower().startswith(n.lower())]
            if len(pre) == 1:
                best = [(0, pre[0])]
            if best and best[0][0] <= max(1, min(2, len(key) // 5)) and (len(best) == 1 or best[1][0] > best[0][0]):
                p = names[best[0][1]]
                aliases.setdefault(n, best[0][1])
            else:
                unknown.add(n)
        return p
    players = {}
    n_games = 0
    for st in t["stages"]:
        for s in st["series"]:
            # the game rows name the players; a header with a typo loses to them
            first = next((g["names"] for g in s["games"] if g.get("names")), None)
            if first:
                if s["a"] and {s["a"].lower(), s["b"].lower()} != {first[0].lower(), first[1].lower()}:
                    if s["a"].lower() == first[1].lower() or s["b"].lower() == first[0].lower():
                        pass
                    else:
                        prob(where, f"{s['tab']} row {s['row']}: header '{s['a']} vs. {s['b']}' but the games say {first[0]} / {first[1]}")
                if not (s["a"] and {s["a"].lower(), s["b"].lower()} == {first[0].lower(), first[1].lower()}):
                    s["a"], s["b"] = first
            sides = [s["a"], s["b"]]
            s["ids"] = [pid(sides[0]), pid(sides[1])]
            for nm, p in zip(sides, s["ids"]):
                if p:
                    players.setdefault(p, nm)
            score = [0, 0]
            for g in s["games"]:
                gn = g.get("names") or sides
                flip = gn[0].lower() == sides[1].lower() and gn[1].lower() == sides[0].lower()
                if flip:
                    g["score"] = g["score"][::-1]
                    if "maps" in g:
                        g["maps"] = g["maps"][::-1]
                    g["first"] = 1
                elif gn[0].lower() != sides[0].lower():
                    prob(where, f"{s['tab']} row {g['row']}: game names {gn} differ from the series {sides}")
                a, b = g["score"]
                g["winner"] = 0 if a > b else 1 if b > a else None
                if g["winner"] is not None:
                    score[g["winner"]] += 1
                if g.get("table"):
                    n_games += 1
            hs = s.get("header_score")
            ties = [g for g in s["games"] if g["winner"] is None]
            if hs and hs != score and ties:                         # (BGA breaks a tie: the header says who won it)
                need = [hs[0] - score[0], hs[1] - score[1]]
                if min(need) >= 0 and sum(need) == len(ties) and 0 in need:
                    w = 0 if need[0] else 1
                    for g in ties:
                        g["winner"], g["tiebreak"] = w, True
                        score[w] += 1
            s["score"] = score
            if hs and hs != score:
                s["recorded_score"] = hs
                if s["games"]:
                    prob(where, f"{s['tab']} row {s['row']}: {s['a']} vs. {s['b']} header {hs[0]}-{hs[1]}, games {score[0]}-{score[1]}" + (f" ({'; '.join(s['notes'])[:80]})" if s["notes"] else ""))
            s["bans"] = bans_of(s["notes"])
            s["notes"] = [n for n in s["notes"] if not re.match(r"(Random bans|Player bans|Bans):", n)]
    t["players"] = players
    t["unknown_players"] = sorted(unknown)
    t["games"] = n_games
    t["source"] = f"https://docs.google.com/spreadsheets/d/{SHEET_IDS[src]}"
    for n in sorted(unknown):
        prob(where, f"no BGA id for {n}")
    for a, b in sorted(aliases.items()):
        prob(where, f"'{a}' read as {b} (a typo in the sheet)")
    t["aliases"] = aliases
    return t


def download(d: str) -> None:
    """Fetches the sheets as xlsx into `d` (public sheets: no login)."""
    os.makedirs(d, exist_ok=True)
    for key, sid in SHEET_IDS.items():
        req = urllib.request.Request(f"https://docs.google.com/spreadsheets/d/{sid}/export?format=xlsx", headers={"User-Agent": "park-nova-archive-import"})
        with urllib.request.urlopen(req, timeout=60) as r, open(os.path.join(d, key + ".xlsx"), "wb") as f:
            f.write(r.read())


def parse(d: str) -> dict:
    """{"editions": [...], "problems": [...]} from the xlsx files in `d`."""
    problems.clear()
    books = {k: read(os.path.join(d, k + ".xlsx")) for k in SHEET_IDS}
    names = {}
    for wb in books.values():
        for k, v in players_of(wb).items():
            names.setdefault(k, v)
    result = []
    for s in (1, 2, 3, 4):
        result.append(finish(emu(f"emu-s{s}", books[f"emu_s{s}"], s), names, f"emu_s{s}"))
    for y in (2024, 2025, 2026):
        for t in ostrich(f"ostrich-{y}", books[f"ostrich_{y}"], y):
            result.append(finish(t, names, f"ostrich_{y}"))
    for t in snark("snark", books["snark_nova"]):
        result.append(finish(t, names, "snark_nova"))
    return {"editions": result, "problems": list(problems)}


def summary(parsed: dict) -> str:
    lines = []
    for t in parsed["editions"]:
        n_series = sum(len(st["series"]) for st in t["stages"])
        lines.append(f"{t['circuit']:18s} {t['edition']:16s} stages {len(t['stages'])}  series {n_series:4d}  games {t['games']:4d}  players {len(t['players']):3d}  unknown {len(t['unknown_players'])}")
    lines.append(f"\n{len(parsed['problems'])} things to look at:")
    lines += ["   " + p for p in parsed["problems"]]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    got = parse(sys.argv[1])
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", encoding="utf8") as f:
            json.dump(got, f, indent=4, ensure_ascii=False)
    print(summary(got))
