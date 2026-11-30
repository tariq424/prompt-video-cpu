"""Futurepedia 3D Style Atlas styles as FILL-IN beats on the STAGE rung (owner, 2026-11-30).

stage_kit/atlas holds the 27 atlas styles unchanged (lib/stage.js + lib/sound.js + styles/<slug>.js, cards.json with each
style's card: look, motion, light, camera, what it is good for). A style becomes usable for a beat once it has a FILLER
here: the AI writes only the style's content block (as JSON), Python checks it, and the filler swaps those values into the
style's own source. The look, camera, light and sound stay the reference's own.

    beat -> kind() -> filler -> DeepSeek fills the content (JSON) -> checked (numbers must be in the narration) -> source

Fillers so far:
    data-skyline   statistics, rankings, a series over time, a table of values: one stone tower per value
"""
import json
import re
from pathlib import Path

ATLAS = Path(__file__).resolve().parent / "stage_kit" / "atlas"

NUM = re.compile(r"(?<![\w.])[-+]?\$?\d[\d,]*(?:\.\d+)?\s*(?:%|percent|per ?cent|million|billion|trillion|thousand|bn|m|k|x)?", re.I)
DATA_WORDS = re.compile(r"\b(statistics?|stats|percent|percentage|per ?cent|ranking|ranked|rank|table|chart|survey|poll|"
                        r"average|median|share|rate|growth|grew|fell|dropped|rose|increase[sd]?|decrease[sd]?|compared|"
                        r"versus|vs\.?|record|highest|lowest|most|least|top \d+|number of|out of|half|double[sd]?|"
                        r"tripled?|figures?|data|budget|revenue|profit|cost|price|salary|population|score)\b", re.I)
YEAR = re.compile(r"\b(1[5-9]\d\d|20\d\d)\b")


def cards():
    try:
        return json.loads((ATLAS / "cards.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def numbers(text):
    """The figures said in the narration, years left out (a year is a label, not a value)."""
    out = []
    for m in NUM.finditer(text or ""):
        raw = m.group(0).strip()
        digits = re.sub(r"[^\d.]", "", raw)
        if not digits or digits == ".":
            continue
        if YEAR.fullmatch(digits):
            continue
        out.append(raw)
    return out


def kind(text):
    """'data' when a beat is about figures (two or more values, or one value and a data word), else None."""
    nums = numbers(text)
    if len(nums) >= 2 or (len(nums) >= 1 and DATA_WORDS.search(text or "")):
        return "data"
    return None


# ------------------------------------------------------------------ data-skyline
SKYLINE_SYSTEM = """You fill in ONE beat of an explainer video for a fixed animated 3D bar chart: stone towers rising out of
a printed plinth, one tower per value, one tower in an accent colour, a headline while they rise and a takeaway headline at
the end. The look, camera and timing are fixed; you only choose the words and the numbers. Reply with ONLY JSON:
{"fits": true,
 "kicker": "<what is measured, 2-4 words, max 26 chars>",
 "title": ["<headline line 1, max 18 chars>", "<line 2, max 18 chars>"],
 "takeaway": ["<the point, line 1, max 20 chars>", "<line 2, max 20 chars>"],
 "unit": "<unit printed by every value, 1-2 words, max 14 chars, e.g. PERCENT, BILLION, MILLION USD>",
 "data": [{"label": "<max 10 chars>", "value": <positive number in that unit>}],
 "hero": <index of the tower that matters most>,
 "gaps": ["<optional: what lies between neighbours, max 12 chars>"]}
Rules:
- 2 to 6 towers, each a value the narration SAYS, in the narration's own unit. Never invent, estimate or round a number
  the narration does not give. If the narration does not give at least 2 comparable values (or 1 value against a stated
  whole, like "40 percent" vs 100), reply {"fits": false}.
- Values are plain numbers in the unit (72 with unit MILLION USD, not 72000000). All values positive.
- Labels are what each value belongs to (a year, a country, a company, a group), short and in capitals if a name.
- gaps: either [] or exactly one short note per neighbour pair (N-1 notes), only when the narration states them.
- Headlines are plain words for a phone screen, from the narration's point."""


def _s(v, n):
    t = " ".join(str(v or "").split())
    if len(t) <= n:
        return t
    head = t[:n + 1].rsplit(" ", 1)[0] if " " in t[:n + 1] else t[:n]
    return head.rstrip(",;:-")


def _said(value, text):
    """True when the number appears in the narration (72 matches "$72M", "72 million", "72.0"; 0.4 matches "40 percent"
    only as 40, so the AI must keep the narration's unit)."""
    v = float(value)
    forms = {f"{v:g}", f"{v:.1f}", f"{v:,.0f}", f"{v:,g}"}
    if v == int(v):
        forms |= {str(int(v)), f"{int(v):,}"}
    said = {re.sub(r"[,\s]", "", x) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text or "")}
    said |= {x.rstrip("0").rstrip(".") if "." in x else x for x in list(said)}
    return any(re.sub(r",", "", f) in said for f in forms)


def clean_skyline(c, narration):
    """Repair the AI's block into one the style can always draw. Raises when it does not fit or invents a number."""
    if not isinstance(c, dict) or c.get("fits") is False:
        raise ValueError("the narration has no figures to chart")
    rows = []
    for d in (c.get("data") or [])[:6]:
        if not isinstance(d, dict):
            continue
        try:
            v = float(d.get("value"))
        except (TypeError, ValueError):
            continue
        if v <= 0:
            continue
        if not _said(v, narration):
            raise ValueError(f"value {v:g} is not in the narration")
        rows.append({"label": _s(d.get("label"), 10).upper() or str(len(rows) + 1), "value": round(v, 3)})
    if len(rows) < 2:
        raise ValueError("fewer than 2 values to compare")
    hero = c.get("hero")
    hero = int(hero) if isinstance(hero, (int, float)) and 0 <= int(hero) < len(rows) else max(range(len(rows)), key=lambda i: rows[i]["value"])
    two = lambda x, n: [_s(y, n) for y in (x if isinstance(x, list) else [x]) if _s(y, n)][:2] or [""]
    gaps = [_s(g, 12).upper() for g in (c.get("gaps") or []) if _s(g, 12)]
    # a gap note is drawn only when the narration says it (2026-11-30 test: the AI computed "2", "23", "43" itself)
    if len(gaps) != len(rows) - 1 or not all(all(_said(float(x), narration) for x in re.findall(r"\d+(?:\.\d+)?", g)) for g in gaps):
        gaps = []
    # A ranking or comparison stands smallest to largest: the style's camera and headline are composed for the tallest tower
    # on the right (2026-11-30 test: tall towers on the left ran into the headline). A series over time keeps its order.
    if not all(YEAR.search(r["label"]) for r in rows):
        hv = rows[hero]
        rows.sort(key=lambda r: r["value"])
        hero = rows.index(hv); gaps = []
    vmax = max(r["value"] for r in rows)
    step = _nice_step(vmax)
    return {"kicker": _s(c.get("kicker"), 26).upper(), "title": two(c.get("title"), 18), "takeaway": two(c.get("takeaway"), 20),
            "unit": _s(c.get("unit"), 14).upper(), "data": rows, "hero": hero, "gaps": gaps, "step": step}


def _nice_step(vmax):
    """One stacked block per step: 1, 2 or 5 x 10^k, so the tallest tower has 4 to 10 countable blocks."""
    import math
    raw = vmax / 8.0
    p = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    for m in (1, 2, 5, 10):
        if raw <= m * p:
            return m * p
    return 10 * p


def skyline_source(content, slug, duration=None):
    """The reference style with its content block replaced by `content` (from clean_skyline)."""
    src = (ATLAS / "styles" / "data-skyline.js").read_text(encoding="utf-8")
    js = lambda v: json.dumps(v, ensure_ascii=False)
    step = content["step"]
    dec = 0 if all(float(r["value"]).is_integer() for r in content["data"]) else 1
    repl = {
        r"const KICKER = .*": f"const KICKER = {js(content['kicker'])};",
        r"const TITLE = .*": f"const TITLE = {js(content['title'])};",
        r"const TAKEAWAY = .*": f"const TAKEAWAY = {js(content['takeaway'])};",
        r"const UNIT = .*": f"const UNIT = {js(content['unit'])};",
        r"const HERO = .*": f"const HERO = {int(content['hero'])};",
        r"const STEP = .*": f"const STEP = {step:g};",
        r"const GAPS = .*": f"const GAPS = {js(content['gaps'])};",
        r"const fmt = .*": f"const fmt = (v, landed) => (landed ? {js('')} + v : v.toFixed({dec}));",
    }
    for pat, new in repl.items():
        src, n = re.subn(pat, lambda _m, new=new: new, src, count=1)
        if not n:
            raise RuntimeError(f"data-skyline source changed: {pat}")
    rows = ",\n".join(f"    {{ label: {js(r['label'])}, value: {r['value']:g} }}" for r in content["data"])
    src, n = re.subn(r"const DATA = \[.*?\n  \];", lambda _m: "const DATA = [\n" + rows + "\n  ];", src, count=1, flags=re.S)
    if not n:
        raise RuntimeError("data-skyline source changed: DATA")
    src = src.replace("id: 'data-skyline'", f"id: {js(slug)}", 1)
    src = re.sub(r"\n    topic: '[^\n]*',", lambda _m: "\n    topic: " + js(content["kicker"]) + ",", src, count=1)
    # values close together make several tall towers, and the middle ones then run into the headline (2026-11-30 test):
    # the whole chart is scaled lower, still in proportion
    old_u = "const U = 4.8 / VMAX;"
    if old_u not in src:
        raise RuntimeError("data-skyline source changed: U")
    src = src.replace(old_u, "const U = ([...DATA].map((d) => d.value).sort((a, b) => b - a)[1] / VMAX > 0.5 ? 3.3 : 4.8) / VMAX;", 1)
    # long labels shrink to fit under their tower (the reference's are 4-digit years)
    old = "K.textPlane(d.label, { font: '700 200px \"Space Grotesk\"', height: 0.72,"
    if old not in src:
        raise RuntimeError("data-skyline source changed: label")
    src = src.replace(old, "K.textPlane(d.label, { font: '700 200px \"Space Grotesk\"', height: 0.72 * Math.min(1, 5 / Math.max(5, d.label.length)),", 1)
    if duration:
        src = re.sub(r"duration: [\d.]+,", f"duration: {max(8.5, float(duration)):.1f},", src, count=1)
    return src


FILLERS = {
    "data": {"style": "data-skyline", "system": SKYLINE_SYSTEM, "clean": clean_skyline, "source": skyline_source,
             "landscape_only": True},
}


def filler_for(text, width, height):
    """-> (kind, filler) for a beat an atlas style can draw, else (None, None)."""
    k = kind(text)
    f = FILLERS.get(k)
    if not f or (f.get("landscape_only") and height > width):
        return None, None
    return k, f
