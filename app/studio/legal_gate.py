"""Legal gate (owner 2026-12-07): "some of our content is not legally sourced ... we must avoid other party videos which could put
the channel in jeopardy". Criteria from the owner's doc "Copyright-Free & Legal Video Sources for gvideo-studio Pipeline":
80-90% of a video's visuals are public domain / CC / royalty-free stock / our own; another creator's clip appears only as
primary-source evidence - 2-4 s, picture-in-picture, a visual callout, our analytical narration over it, its audio muted -
and every clip's license is archived next to the job.

enforce(data, pub, job, cfg, ...) runs inside beat_smoke.guard, so every render and every beat splice passes it:
  * a third-party clip (the source video's excerpts: tag SOURCE ..., rung source) plays at most legal_clip_max seconds, in the
    portal window (fit=portal: framed over its blurred self, with the credit chip as its callout), muted (backgrounds are);
  * all third-party seconds together stay under legal_third_party_share of the runtime - once spent, a source shot gives
    way entirely;
  * the rest of its slot gets a new picture every FILL_MAX seconds or sooner, each of what is said there from this job's own pool (Asset Bible, the explainer's own
    generated / stock pictures - short_variety._pool: never a face, never another source clip), else a headline card of the
    line itself;
  * a quote with its own sound is never made (config: legal_sources forces source_quotes off); an old one is left alone and
    logged.
The owner's own footage (source_visuals.own) is exempt. manifest(...) writes <job>/licenses.json: every shot's source, its
license or why it is safe, and the third-party clips with their seconds.
Settings: legal_sources (true), legal_clip_max (4.0), legal_third_party_share (0.15)."""
import json
import math
import re
import time
from pathlib import Path

FILL_MAX = 5.0    # the gap a source shot leaves is filled with a new picture at least this often
MIN_PIECE = 1.5   # a source piece shorter than this is not worth showing: the fill takes the whole slot


def third_party(bg):
    if bg.get("user") or bg.get("type") not in ("video", "image"): return False
    return bg.get("rung") == "source" or str(bg.get("tag") or "").upper().startswith("SOURCE")


def _said(b, a, e):
    return [w for w in b.get("words") or [] if a - 0.5 <= float(w[1]) <= e + 0.5]


def _headline(b, a, e):
    words = " ".join(str(w[0]) for w in _said(b, a, e)).strip()
    text = re.sub(r"\s+", " ", words)[:90] or str(b.get("title") or b.get("vo") or "")[:90]
    return {"type": "graphic", "g": {"kind": "headline", "text": text, "kicker": "", "sub": ""}, "tag": "GENERATED · CARD"}


def _extra_pool(data, job, pub):
    """2026-12-07 (India Short, owner: "the Card must be the absolute last resort"): the explainer-only pool left a Short
    with nothing, so every gap became a card. Also offered: this job's Google Flow pictures (each tied to its beat) and the
    render's own non-source pictures - never a source shot, a card, a person's face or a Flow drawing of a real person."""
    from . import short_variety as sv, lookalike
    out, job, pub = [], Path(job), Path(pub)
    try: drawn = lookalike.flagged(job)
    except Exception: drawn = set()
    for sub in ("flow_batch_short", "flow_batch"):
        d = job / "build" / sub
        try: told = {x["id"]: x for x in json.loads((d / "batch.json").read_text(encoding="utf-8")).get("beats") or []}
        except (OSError, ValueError, AttributeError): told = {}
        for f in sorted(d.glob("*.jpg")) if d.is_dir() else []:
            if f.stem not in told or f.stem in drawn or sv._has_face(f): continue
            t = told[f.stem]
            out.append({"src": f.name, "root": d, "type": "image", "tag": "GENERATED · FLOW", "kind": sub, "beat": f.stem,
                        "words": {sv._stem(w) for w in sv._words(f"{t.get('narration') or ''} {t.get('prompt') or ''}".split())}})
    for b in data.get("beats") or []:
        bgs = b.get("bgs") or []
        for i, bg in enumerate(bgs):
            if bg.get("type") not in ("image", "video") or third_party(bg) or bg.get("legal_fill") or bg.get("user") or not bg.get("src"):
                continue
            if sv.CARD.search(Path(bg["src"]).name) or "CARD" in str(bg.get("tag") or "").upper() or not (pub / bg["src"]).is_file():
                continue
            a = float(bg.get("from") or 0)
            e = float(bgs[i + 1].get("from") or 0) if i + 1 < len(bgs) else float(b.get("dur") or 0)
            out.append({"src": bg["src"], "root": pub, "type": bg["type"], "tag": bg.get("tag") or "GENERATED", "kind": "own",
                        "beat": b.get("id"), "start": bg.get("start"),
                        "words": {sv._stem(w) for w in sv._words([w[0] for w in _said(b, a, e)])}})
    return out


def _fill(b, a, n, pool, used, pub, probe):
    """A picture from the pool for [a, a+n) of beat b, else (only with nothing at all to show) a headline card.
    Order: this beat's own unused picture (its Flow picture first) -> an unused picture matching what is said -> a matching
    one again -> any unused picture -> any picture. A card is the absolute last resort (owner 2026-12-07)."""
    from . import short_variety as sv
    said = {sv._stem(w) for w in sv._words([w[0] for w in _said(b, a, a + n)])}
    fresh = lambda it: sv._dest(it, pub) not in used
    def score(it): return (it.get("beat") == b.get("id"), it["type"] == "image", len(it["words"] & said), it["kind"] == "bible")
    fits = [it for it in pool if it["words"] & said]
    mine = [it for it in pool if it.get("beat") is not None and it.get("beat") == b.get("id")]
    best = None
    for group in ([it for it in mine if fresh(it)], [it for it in fits if fresh(it)], fits, [it for it in pool if fresh(it)], mine, pool):
        if group:
            best = max(group, key=score); break
    if best is None:
        cb = _headline(b, a, a + n)
    else:
        src = sv._place(best, pub); used.add(src)
        cb = {"type": best["type"], "src": src, "tag": best["tag"], "cut": True}
        if best["type"] == "video":
            cb["rate"] = 1.0
            if best.get("start"): cb["start"] = best["start"]
            if probe:
                d = probe(src)
                if d and (cb.get("start") or 0) + n + 0.5 > d: cb["freezeAt"] = round(max(0.1, d - (cb.get("start") or 0) - 0.12), 2)
    cb["from"] = round(a, 3); cb["legal_fill"] = True
    return cb


def refill_cards(data, pub, job, log=print, done=None, probe=None, pool=None):
    """2026-12-07 card-last: a headline card an earlier gate put in (its pool was empty) gives way to a picture now that the
    job's own pictures are pooled. -> how many cards were replaced. Runs inside every guard, so a re-splice repairs old renders."""
    done = done if done is not None else []
    cards = [(b, i) for b in data.get("beats") or [] for i, bg in enumerate(b.get("bgs") or [])
             if bg.get("legal_fill") and bg.get("type") == "graphic"]
    if not cards: return 0
    pub, job = Path(pub), Path(job)
    if pool is None:
        from . import short_variety
        try: pool = short_variety._pool(job, pub)
        except Exception: pool = []
        try: pool += _extra_pool(data, job, pub)
        except Exception as x: log(f"  legal gate: own pictures not pooled ({str(x)[:100]})")
    if not pool: return 0
    used = {bg.get("src") for b in data.get("beats") or [] for bg in b.get("bgs") or [] if bg.get("legal_fill") and bg.get("src")}
    n, beats = 0, []
    for b, i in cards:
        bgs = b["bgs"]; a = float(bgs[i].get("from") or 0)
        e = float(bgs[i + 1].get("from") or 0) if i + 1 < len(bgs) else float(b.get("dur") or 0)
        cb = _fill(b, a, max(0.1, e - a), pool, used, pub, probe)
        if cb.get("type") == "graphic": continue
        bgs[i] = cb; n += 1
        if b.get("id") not in beats: beats.append(b.get("id"))
    for bid in beats:
        done.append((bid, "card-fill", "text card from the legal gate replaced by this job's own picture"))
    if n: log(f"  legal gate: {n} text card(s) replaced by the job's own pictures (beats {', '.join(map(str, beats))})")
    return n


def enforce(data, pub, job, cfg, log=print, done=None, probe=None):
    """Cap third-party clips (see the module note). -> seconds of third-party footage taken out."""
    done = done if done is not None else []
    if not cfg.get("legal_sources", True): return 0.0
    from . import source_visuals
    if source_visuals.own(job): return 0.0
    pub, job = Path(pub), Path(job)
    try: refill_cards(data, pub, job, log, done, probe)
    except Exception as x: log(f"  legal gate: card refill skipped ({str(x)[:100]})")
    cap = float(cfg.get("legal_clip_max") or 4.0)
    runtime = sum(float(b.get("dur") or 0) for b in data.get("beats") or [])
    budget = float(cfg.get("legal_third_party_share") or 0.15) * runtime
    pool, cut, used = None, 0.0, {bg.get("src") for b in data.get("beats") or [] for bg in b.get("bgs") or [] if bg.get("legal_fill")}
    for b in data.get("beats") or []:
        bgs = b.get("bgs") or []
        out, changed = [], []
        for i, bg in enumerate(bgs):
            a = float(bg.get("from") or 0)
            e = float(bgs[i + 1].get("from") or 0) if i + 1 < len(bgs) else float(b.get("dur") or 0)
            L = max(0.0, e - a)
            if not third_party(bg) or L <= 0:
                out.append(bg); continue
            if bg.get("quote"):   # an old quote (own sound): left alone, never made again (legal_sources)
                log(f"  legal gate {b.get('id')}: a source quote with its own sound is still in this beat (made before the rule)")
                out.append(bg); budget -= L; continue
            keep = min(cap, L, max(0.0, budget))
            if keep < MIN_PIECE: keep = 0.0
            if keep >= L - 0.05:
                if bg.get("type") == "video" and bg.get("fit") != "portal" and not bg.get("seq"):
                    bg["fit"] = "portal"; changed.append("shown in the portal window")
                out.append(bg); budget -= L; continue
            if keep:
                sb = dict(bg)
                if sb.get("type") == "video" and not sb.get("seq"): sb["fit"] = "portal"
                out.append(sb); budget -= keep
            if pool is None:
                from . import short_variety
                try: pool = short_variety._pool(job, pub)
                except Exception: pool = []
                try: pool += _extra_pool(data, job, pub)
                except Exception as x: log(f"  legal gate: own pictures not pooled ({str(x)[:100]})")
            rest = L - keep; k = max(1, math.ceil(rest / FILL_MAX)); step = rest / k
            for j in range(k):   # a new picture every few seconds, each fitting what is said in its own stretch
                out.append(_fill(b, a + keep + j * step, step, pool, used, pub, probe))
            cut += rest
            changed.append(f"{L:.1f}s source shot -> {keep:.1f}s evidence + {L - keep:.1f}s of our own")
        if changed:
            b["bgs"] = out
            done.append((b.get("id"), "legal-source", "; ".join(changed)))
    cards = sum(1 for b in data.get("beats") or [] for bg in b.get("bgs") or [] if bg.get("legal_fill") and bg.get("type") == "graphic")
    if cards: log(f"  legal gate: {cards} stretch(es) got a headline card - nothing else in this job to show there")
    if cut: log(f"  legal gate: {cut:.0f}s of another creator's footage replaced (clips <= {cap:g}s, "
                f"<= {100 * float(cfg.get('legal_third_party_share') or 0.15):.0f}% of the runtime)")
    return cut


def _stock_licenses(job):
    """{file name: {license, page, credit, author, src}} from the stock picks (footage.fill's footage.json files)."""
    out = {}
    for f in Path(job).rglob("footage.json"):
        try: st = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError): continue
        for picks in (st.get("picked") or {}).values():
            for c in picks or []:
                name = Path(str(c.get("file") or "")).name or f"{c.get('src')}_{c.get('id')}"
                out[name] = {k: c.get(k) for k in ("src", "license", "page", "credit", "author", "id")}
    return out


def _kind(bg):
    tag = str(bg.get("tag") or "").upper()
    if bg.get("user"): return "own footage", "the owner's own video"
    if third_party(bg): return "third-party evidence", "primary-source evidence: <= 4 s, picture-in-picture, credited, muted, under our commentary"
    if "GENERATED" in tag or "CARD" in tag or bg.get("type") == "graphic": return "own (generated)", "made by this pipeline (AI picture, chart, card, 3D)"
    if any(s in tag for s in ("PEXELS", "PIXABAY", "STOCK", "COMMONS", "PRELINGER", "ARCHIVE", "NASA", "DVIDS", "OPENVERSE")):
        return "stock / public domain", "see license"
    return "own (generated)", "made by this pipeline"


def manifest(data, pub, job, kind="explainer"):
    """<job>/licenses.json[kind] = every shot with its source and license; returns the record."""
    job = Path(job); stock = _stock_licenses(job)
    rows, third = [], 0.0
    for b in data.get("beats") or []:
        bgs = b.get("bgs") or []
        for i, bg in enumerate(bgs):
            a = float(bg.get("from") or 0)
            e = float(bgs[i + 1].get("from") or 0) if i + 1 < len(bgs) else float(b.get("dur") or 0)
            k, why = _kind(bg)
            r = {"beat": b.get("id"), "from": round(a, 2), "secs": round(max(0.0, e - a), 2), "src": bg.get("src") or bg.get("type"),
                 "tag": bg.get("tag"), "kind": k, "basis": why}
            lic = stock.get(Path(str(bg.get("src") or "")).name)
            if lic: r.update(kind="stock / public domain", license=lic)
            if bg.get("side_credit"): r["credit"] = bg["side_credit"]
            if k == "third-party evidence": third += r["secs"]
            rows.append(r)
    runtime = sum(float(b.get("dur") or 0) for b in data.get("beats") or []) or 1.0
    rec = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "runtime": round(runtime, 1), "third_party_secs": round(third, 1),
           "third_party_share": round(third / runtime, 3), "shots": rows}
    f = job / "licenses.json"
    try: allr = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError): allr = {}
    allr[kind] = rec
    f.write_text(json.dumps(allr, indent=1, ensure_ascii=False), encoding="utf-8")
    return rec
