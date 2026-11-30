"""Story facts (owner, 2026-11-30): every picture the ladder makes or picks has to stay true to the story.

The Flydubai video showed a crashed airliner (the plane landed safely), a woman pilot (the story has two men), European faces and
an Airbus flight deck (a Boeing 737-800). Each prompt only saw its own line, so "the crash team must determine" became wreckage.

Once per job the script AI reads the script and the source notes and writes a short fact sheet (job/story_facts.json):
  cast     - the people of the story: role, sex, origin/look as the source states it (never guessed)
  vehicles - the exact make/model/livery of every vehicle, aircraft or vessel, and its interior when one is shown
  places   - where it happens
  outcome  - what happened in the end
  never    - things a picture must never show because they did NOT happen (a crash, wreckage, a fire, a death...)
The sheet is editable: change the file and every later beat (and a Resume) uses it.

`line(cfg, job)` is the one-paragraph form that goes into every AI picture prompt (ChatGPT, Gemini, Flow batch), the stock
relevance judge and the render gate's vision check."""
import json
import re
from pathlib import Path

ASK = """You write a FACT SHEET for the picture team of a news video. Every picture they make must stay true to it.
Use ONLY what the script and the source notes state or clearly imply (he/his = a man). Never guess a nationality, sex or model.

Script:
{script}

Source notes (the original video's transcript, possibly a rough machine transcript in another language):
{source}

Reply with JSON only:
{{"cast": [{{"role": "captain", "sex": "man|woman|unknown", "origin": "nationality or ethnicity as the source states it, else ''",
            "look": "age, uniform or clothing if stated, else ''"}}],
  "count_people": "how many people are central to the story, e.g. 'two pilots' (or '')",
  "vehicles": ["exact make, model and livery (e.g. 'flydubai Boeing 737-800, white with a blue and orange tail')"],
  "interiors": ["what the inside looks like when shown (e.g. 'a Boeing 737 flight deck: two control yokes, not side-sticks')"],
  "places": ["where it happens"],
  "outcome": "what happened in the end, one sentence",
  "never": ["short phrases for EVENTS or objects a picture must NEVER show because they did not happen, e.g. 'plane crash',
            'wreckage', 'fire', 'a knife' when no weapon was confirmed, and 'a woman pilot' when both pilots are men.
            Never style rules (faces, uniforms, angles) and never opinions or unconfirmed claims"]}}"""

_CACHE = {}


def _script(job):
    job = Path(job)
    for f in ("plan.json", "short/plan.json"):
        p = job / f
        try:
            plan = json.loads(p.read_text(encoding="utf-8"))
            return " ".join(str(s.get("vo") or "") for s in plan.get("sections", []))[:6000]
        except (OSError, ValueError, AttributeError):
            continue
    return ""


def _source(job):
    src = Path(job) / "src"
    parts = []
    for f in ("notes.txt", "transcript.txt"):
        try: parts.append((src / f).read_text(encoding="utf-8", errors="ignore")[:4000])
        except OSError: pass
    try:
        meta = json.loads((src / "meta.json").read_text(encoding="utf-8"))
        parts.insert(0, f"Title: {meta.get('title', '')}. {str(meta.get('description') or '')[:800]}")
    except (OSError, ValueError):
        pass
    return "\n".join(parts)[:7000]


def _clean(j):
    if not isinstance(j, dict): return {}
    out = {}
    cast = []
    for c in j.get("cast") or []:
        if not isinstance(c, dict): continue
        cast.append({k: re.sub(r"\s+", " ", str(c.get(k) or "")).strip()[:80] for k in ("role", "sex", "origin", "look")})
    out["cast"] = cast[:8]
    for k in ("vehicles", "interiors", "places", "never"):
        v = j.get(k) or []
        if isinstance(v, str): v = [v]
        out[k] = [re.sub(r"\s+", " ", str(x)).strip()[:140] for x in v if str(x).strip()][:8]
    for k in ("outcome", "count_people"):
        out[k] = re.sub(r"\s+", " ", str(j.get(k) or "")).strip()[:320]
    return out


def load(cfg, job, log=print):
    """-> the fact sheet dict ({} when it can't be made). Made once per job, kept in job/story_facts.json."""
    if not job or not (cfg or {}).get("story_facts_on", True): return {}
    f = Path(job) / "story_facts.json"
    key = str(f)
    try:
        mt = f.stat().st_mtime_ns
        if key in _CACHE and _CACHE[key][0] == mt: return _CACHE[key][1]
        facts = _clean(json.loads(f.read_text(encoding="utf-8")))
        _CACHE[key] = (mt, facts)
        return facts
    except (OSError, ValueError):
        pass
    script, source = _script(job), _source(job)
    if not script and not source: return {}
    try:
        from .llm import LLM
        with LLM(cfg, log, lambda: False) as llm:
            j = llm.chat_json("You are a careful fact checker. Reply with JSON only.",
                              ASK.format(script=script or "(not written yet)", source=source or "(none)"), max_tokens=900)
        facts = _clean(j)
    except Exception as e:
        log(f"  story facts: not made ({str(e)[:100]}); pictures use their own line only")
        return {}
    if not facts: return {}
    try:
        f.write_text(json.dumps(facts, indent=1, ensure_ascii=False), encoding="utf-8")
        _CACHE[key] = (f.stat().st_mtime_ns, facts)
    except OSError:
        pass
    log(f"  story facts: {line_of(facts)[:300]}")
    return facts


def line_of(facts):
    """One paragraph for a prompt."""
    if not facts: return ""
    bits = []
    who = []
    for c in facts.get("cast") or []:
        sex = c.get("sex", "")
        sex = sex if sex in ("man", "woman") else ""
        desc = " ".join(x for x in (c.get("origin", ""), sex) if x).strip()
        look = f", {c['look']}" if c.get("look") else ""
        if c.get("role"): who.append(f"{c['role']}: {desc or 'as the source shows'}{look}")
    if facts.get("count_people"): bits.append(f"People: {facts['count_people']}" + (f" ({'; '.join(who)})" if who else "") + ".")
    elif who: bits.append("People: " + "; ".join(who) + ".")
    if facts.get("vehicles"): bits.append("Vehicle: " + "; ".join(facts["vehicles"]) + ".")
    if facts.get("interiors"): bits.append("Inside: " + "; ".join(facts["interiors"]) + ".")
    if facts.get("places"): bits.append("Places: " + "; ".join(facts["places"]) + ".")
    if facts.get("outcome"): bits.append("Outcome: " + facts["outcome"].rstrip(".") + ".")
    if facts.get("never"): bits.append("Never show: " + ", ".join(facts["never"]) + ".")
    return " ".join(bits)


def line(cfg, job, log=print):
    return line_of(load(cfg, job, log))


def prompt_tail(cfg_or_line):
    """What an AI picture prompt ends with: the facts it must not contradict."""
    s = cfg_or_line.get("story_facts", "") if isinstance(cfg_or_line, dict) else str(cfg_or_line or "")
    return f" Stay true to these story facts: {s}" if s else ""


def with_facts(cfg, job, log=print):
    """cfg with "story_facts" set (the line), for the walks to hand down to every rung."""
    if (cfg or {}).get("story_facts"): return cfg
    s = line(cfg, job, log)
    return dict(cfg, story_facts=s) if s else cfg
