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


SMALL = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                     "fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
SCALE = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000, "trillion": 1_000_000_000_000}
NUMWORD = "|".join(list(SMALL) + list(TENS) + ["hundred"] + list(SCALE))
SPELLED = re.compile(r"\b(?:an?\s+)?(?:%s)(?:(?:[\s-]+|\s+and\s+)(?:%s))*(?:\s+point(?:\s+(?:%s))+(?:\s+(?:%s))?)?\b" % (NUMWORD, NUMWORD, "|".join(SMALL), "|".join(SCALE)), re.I)
UNIT_AFTER = re.compile(r"\s*(?:%|percent|per ?cent|dollars?|pounds?|euros?|times|fold|x\b)", re.I)


def _spelled_value(words):
    """(value, scale word or None, is_year) for a run of number words: "a hundred and twenty billion" -> (120, "billion")."""
    ws = [w for w in words if w not in ("and", "a", "an")]
    if not ws:
        return None
    # "twenty thirty", "nineteen eighty-four": two pairs side by side is a year
    head = [w for w in ws if w in SMALL or w in TENS]
    if len(ws) >= 2 and len(head) == len(ws) and (ws[0] in TENS or SMALL.get(ws[0], 0) >= 10) and (ws[1] in TENS or SMALL.get(ws[1], 0) >= 10):
        first = TENS.get(ws[0]) or SMALL[ws[0]]
        rest = sum(TENS.get(w) or SMALL.get(w, 0) for w in ws[1:])
        if 15 <= first <= 20 and rest < 100:
            return first * 100 + rest, None, True
    total, cur, scale = 0, 0, None
    for w in ws:
        if w in SMALL: cur += SMALL[w]
        elif w in TENS: cur += TENS[w]
        elif w == "hundred": cur = (cur or 1) * 100
        elif w in SCALE:
            scale = w
            total += (cur or 1) * SCALE[w]; cur = 0
    if scale:
        # keep the narration's scale word: "a hundred and twenty billion" stays 120 billion, as a figure is printed
        return (total + cur) / SCALE[scale], scale, False
    return total + cur, None, False


def spelled_as_digits(text):
    """Spelled-out figures rewritten as digits, the way numbers() and the number check read them (owner 2026-12-01: the
    writer spelled every figure out, "a hundred and twenty billion dollar", so no beat counted as a figure and STAGE never
    fired). A bare small word stays a word ("one of them", "two years"): only a run with a scale (hundred, billion), a
    unit after it (percent, dollars, times) or a value of 100+ becomes digits. A spoken year ("twenty thirty") becomes 2030."""
    t = text or ""
    out, pos = [], 0
    for m in SPELLED.finditer(t):
        words = re.findall(r"[a-z]+", m.group(0).lower())
        if words and words[0] in SCALE and re.search(r"\d\s*$", t[:m.start()]):
            continue   # "72 million": the scale belongs to the digits before it (it read as "72 1 million")
        val =_spelled_value([w for w in words if w != "point"] if "point" not in words else words[:words.index("point")])
        if val is None:
            continue
        v, scale, year = val
        if "point" in words:
            # "two point five billion": the digits after the point, then the scale word the decimal belongs to
            after = words[words.index("point") + 1:]
            frac = "".join(str(SMALL[w]) for w in after if w in SMALL)
            v = float(f"{int(v)}.{frac}") if frac else v
            if after and after[-1] in SCALE:
                scale = after[-1]
        unit = UNIT_AFTER.match(t, m.end())
        if not (year or scale or unit or v >= 100 or "hundred" in words or "point" in words):
            continue
        num = f"{v:g}" if isinstance(v, float) else str(v)
        out.append(t[pos:m.start()]); out.append(num + (f" {scale}" if scale else "")); pos = m.end()
    out.append(t[pos:])
    return "".join(out)


def numbers(text):
    """The figures said in the narration, years left out (a year is a label, not a value). Spelled-out figures count."""
    text = spelled_as_digits(text)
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
    """'data' when a beat is about figures (two or more values, one value and a data word, or one value with a scale or
    unit: "400 billion", "40 percent", "$72"), else None. Test 2026-12-02: "four hundred billion dollars on AI buildings"
    said one figure and no data word in its half of the line, so it missed STAGE."""
    nums = numbers(text)
    scaled = any(re.search(r"[%$]|percent|per ?cent|thousand|million|billion|trillion|\bbn\b", n, re.I) for n in nums)
    if len(nums) >= 2 or (len(nums) >= 1 and (scaled or DATA_WORDS.search(text or ""))):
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
    said = {re.sub(r"[,\s]", "", x) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", spelled_as_digits(text))}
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


# ------------------------------------------------------------------ particle-swarm (growth, spread, bursts)
PROCESS_WORDS = re.compile(r"\b(grow(s|ing|th)?|spread(s|ing)?|bloom(s|ing|ed)?|multipl(y|ies|ied|ying)|colon(y|ies)|swarm(s|ing)?|"
                           r"algae|bacteria|virus(es)?|infect(s|ion|ed)?|outbreak|spill(s|ed)?|"
                           r"burst(s|ing)?|explo(de|des|ded|sion|sions|sive)|erupt(s|ed|ion)?|blast|detonat\w*|rupture[sd]?|"
                           r"shatter(s|ed)?|melt(s|ed|ing)?|boil(s|ed|ing)?|evaporat\w*|dissolv\w*|gather(s|ed|ing)?)\b", re.I)
BURST_WORDS = re.compile(r"\b(burst|explo|erupt|blast|detonat|rupture|shatter|boil|pop)", re.I)
SWARM_COLORS = {
    "green": ["#b6e07a", "#5fa63e", "#2e6b2a"], "teal": ["#8fe0d0", "#2fa08c", "#1b6b60"], "blue": ["#9fd0ff", "#2f86e6", "#1556b0"],
    "red": ["#ff9b8a", "#e0412e", "#9c1f16"], "orange": ["#ffc27a", "#f07a1e", "#b8480c"], "gold": ["#ffe08a", "#f2b32a", "#b67a10"],
    "white": ["#ffffff", "#eef2f6", "#c9d2dc"], "grey": ["#d8dadc", "#9a9ea4", "#5e646c"], "purple": ["#d4b2ff", "#8a55e0", "#55309c"],
    "pink": ["#ffc2d8", "#f06a9a", "#b0335f"], "brown": ["#d9b38a", "#9a6a3e", "#5e3c1e"], "black": ["#6a6e74", "#3a3d42", "#1c1e22"],
}
WALLS = {"teal": "#2a5a63", "navy": "#1f2d4a", "plum": "#4a2a46", "slate": "#3a4048", "olive": "#4a4f2e", "sand": "#b9a98a", "cream": "#e9dfcc"}

SWARM_SYSTEM = """You fill in ONE beat of an explainer video for a fixed animated scene: tens of thousands of glass beads that
ARE the stuff the narration is about. Two stories are possible:
- "burst": a round mass forms, heats up and glows, strains, then bursts into fragments (an explosion, an eruption, a rupture,
  something boiling over).
- "grow": one small patch appears, spreads to a few patches, then covers the whole frame (algae, a colony, an infection,
  a spill, a crowd gathering).
The look, camera and timing are fixed; you choose the story, the colours and four captions. Reply with ONLY JSON:
{"fits": true, "story": "burst" | "grow", "main": <colour of the main stuff>, "minor": <colour of the small second
 population: what feeds it or what escapes>, "wall": <backdrop>, "captions": ["<4 short lines, max 46 chars each>"]}
Colours: """ + ", ".join(SWARM_COLORS) + """
Backdrops: """ + ", ".join(WALLS) + """
Rules: pick the colours the real stuff has (algae green, lava orange, smoke grey). The four captions follow the story's
four moments in order and say what is happening, in plain words from the narration: no new facts or numbers. If the
narration is not about something growing, spreading or bursting, reply {"fits": false}."""


def clean_swarm(c, narration):
    if not isinstance(c, dict) or c.get("fits") is False:
        raise ValueError("the narration is not about something growing, spreading or bursting")
    story = c.get("story") if c.get("story") in ("burst", "grow") else ("burst" if BURST_WORDS.search(narration or "") else "grow")
    caps = [_s(x, 46) for x in (c.get("captions") or []) if _s(x, 46)][:4]
    if len(caps) < 2:
        raise ValueError("no captions")
    for cap in caps:   # captions never bring a number the narration did not say
        for n in re.findall(r"\d+(?:\.\d+)?", cap):
            if not _said(float(n), narration):
                raise ValueError(f"caption number {n} is not in the narration")
    main = c.get("main") if c.get("main") in SWARM_COLORS else ("orange" if story == "burst" else "green")
    minor = c.get("minor") if c.get("minor") in SWARM_COLORS and c.get("minor") != main else ("white" if story == "burst" else "blue")
    wall = c.get("wall") if c.get("wall") in WALLS else "teal"
    return {"story": story, "main": main, "minor": minor, "wall": wall, "captions": caps}


def swarm_source(content, slug, duration=None):
    src = (ATLAS / "styles" / "particle-swarm.js").read_text(encoding="utf-8")
    block = (ATLAS / "fillers" / "swarm_content.js").read_text(encoding="utf-8")
    hot = SWARM_COLORS["orange"] if content["main"] not in ("orange", "red", "gold") else SWARM_COLORS["red"]
    data = {"story": content["story"], "main": SWARM_COLORS[content["main"]], "minor": SWARM_COLORS[content["minor"]],
            "hot": hot, "wall": WALLS[content["wall"]], "captions": content["captions"]}
    block = block.replace("window.SWARM_CONTENT || {}", json.dumps(data, ensure_ascii=False), 1)
    a = src.index("  // ---------------------------------------------------------------- content")
    b = src.index("  registerStyle({")
    src = src[:a] + block + src[b:]
    src = src.replace("id: 'particle-swarm'", f"id: {json.dumps(slug)}", 1)
    src = re.sub(r"\n    topic: '[^\n]*',", lambda _m: "\n    topic: " + json.dumps(content["captions"][0]) + ",", src, count=1)
    # the cooking and popping score belongs to a burst; a growth gets soft landings instead
    h0, h1 = "      // heat: a low burner hum", "      const last = FLIGHTS[FLIGHTS.length - 1];"
    i, j = src.index(h0), src.index(h1)
    src = (src[:i] + "      if (STORY === 'burst') {\n" + src[i:j] + "      } else {\n"
           "        FLIGHTS.slice(1).forEach((f, n) => k.play('ding', f.t0 + f.spread + 0.8 * f.dur, { gain: 0.22, f: ['A4', 'D5'][n % 2] }));\n"
           "      }\n" + src[j:])
    return src


FILLERS["process"] = {"style": "particle-swarm", "system": SWARM_SYSTEM, "clean": clean_swarm, "source": swarm_source,
                      "landscape_only": True}
_kind_data = kind


def kind(text):   # noqa: F811  figures first; then growth, spread and bursts
    return _kind_data(text) or ("process" if PROCESS_WORDS.search(text or "") else None)


# owner 2026-12-02: "if the beat says 'the plane took off' or 'workers are hauling seaweed', build a 3D representation of that
# action. Stop waiting for a hard number to trigger 3D." A line that says something physical HAPPENS goes to STAGE first.
ACTION_WORDS = re.compile(r"\b(descend(s|ed|ing)?|descent|touch(es|ed)? down|slam(s|med|ming)?|fl(y|ies|ew|ying|ight)|took off|takes? off|taking off|land(s|ed|ing)?|soar(s|ed|ing)?|glid(e|es|ed|ing)|"
                          r"flap(s|ped|ping)?|haul(s|ed|ing)?|carr(y|ies|ied|ying)|lift(s|ed|ing)?|push(es|ed|ing)?|pull(s|ed|ing)?|"
                          r"pour(s|ed|ing)?|flow(s|ed|ing)?|launch(es|ed|ing)?|crash(es|ed|ing)?|collaps(e|es|ed|ing)|sink(s|ing)?|sank|"
                          r"float(s|ed|ing)?|spin(s|ning)?|turn(s|ed|ing)?|rotat(e|es|ed|ing)|swing(s|ing)?|drill(s|ed|ing)?|"
                          r"dig(s|ging)?|cut(s|ting)?|build(s|ing)?|built|assembl(e|es|ed|ing)|stack(s|ed|ing)?|load(s|ed|ing)?|"
                          r"ship(s|ped|ping)?|driv(e|es|ing)|drove|sail(s|ed|ing)?|climb(s|ed|ing)?|fall(s|ing)?|fell|rise(s)?|rising|rose|"
                          r"sweep(s|ing)?|swept|twist(s|ed|ing)?|stall(s|ed|ing)?|steer(s|ed|ing)?|brak(e|es|ed|ing)|circl(e|es|ed|ing)|"
                          r"plug(s|ged|ging)?|wir(e|es|ed|ing)|cool(s|ed|ing)?|burn(s|ed|ing)?|melt(s|ed|ing)?|grow(s|ing)?|grew|"
                          r"harvest(s|ed|ing)?|plant(s|ed|ing)?|pump(s|ed|ing)?|march(es|ed|ing)?|run(s|ning)?|ran)\b", re.I)


def action(text):
    """True when the line says something physical happens (a 3D scene can show it)."""
    return bool(ACTION_WORDS.search(text or ""))
