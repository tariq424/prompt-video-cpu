"""Rung postmortem (owner 2026-12-07): "every rung that failed, must be logged with reason marked for postmortem and then a live
document that suggests a guideline incorporated into plan. never do postmortem if it interferes with pipeline run. do it when
idle."

During a run nothing extra happens: every rung failure is already in the job's log with its reason (rung_walk "slot: rung:
failed: why", the Short's "r16: blocker (why); next rung", "stock: failed: ...", "precheck grok: FAILED - why"). A finished job
is MARKED for postmortem simply by not having build/postmortem.json yet.

watch(): a background thread in 42020 that, ONLY while Video Studio is idle (no job running or queued, GPU lock free), does
for each finished job not yet looked at:
  1. reads its log -> every failure (rung, reason, beat) and every rung that fired -> build/postmortem.json;
  2. investigates what it can without a run in the way: a sign-in that failed at the precheck is checked again now
     (transient - signed in again - or still signed out: needs you);
  3. rebuilds the LIVE document <jobs_dir>/../postmortem/RUNG_GUIDELINES.md and guidelines.json from the last WINDOW jobs:
     per rung attempts, fails, fail rate, top reasons, and a suggested guideline.

guidelines.json is read by the plan: demoted() -> rungs that kept failing (>= DEMOTE_RATE of >= DEMOTE_MIN attempts over the
window); rung_walk.walk_names and roadmap.chain try those after the other picture rungs, just before the drawn floor. A rung
that starts working again leaves the list on the next postmortem (the window moves on)."""
import json
import re
import threading
import time
from pathlib import Path

WINDOW = 5            # jobs the guidelines are drawn from
DEMOTE_MIN = 6        # attempts before a rung can be demoted
DEMOTE_RATE = 0.8     # failure share that demotes it
EVERY = 600           # seconds between idle checks
NEVER_DEMOTE = {"card", "static_image", "illustration", "snapshot", "stock"}   # floors, and stock is already the lowest rung
ROUTE = {"r11": "blender", "r12": "meta_chain", "r13": "meta_chain", "r15": "grok", "r16": "grok"}
SITE_RUNG = {"flow_batch": "flow", "grok": "grok", "meta": "meta", "meta_chain": "copilot"}

T = r"^\[(\d\d:\d\d:\d\d)\]\s+"
PAT_PRE = re.compile(T + r"precheck (\S+): FAILED - (.*)$")
PAT_WALK = re.compile(T + r"(\S+): ([a-z][a-z0-9_]*): (failed|fired): ?(.*)$")
PAT_ROUTE = re.compile(T + r"(?:(\S+): )?(r\d+|[a-z][a-z0-9_]*): (blocker|failed)\s*\((.*)\);? next rung")
PAT_NEXT = re.compile(T + r"(?:(\S+): )?([a-z][a-z0-9_]*)(?: failed)?[:,]? (.{3,}?);? next rung\s*$")


def _root(cfg):
    jobs = Path(cfg.get("jobs_dir") or "F:/videos_test/jobs")
    d = jobs.parent / "postmortem"; d.mkdir(parents=True, exist_ok=True)
    return d


def _reason(why):
    """A reason with the per-beat noise (numbers, paths, ids) taken out, so the same cause groups together."""
    w = re.sub(r"[A-Za-z]:[\\/][^\s,;)]+|\S+\.(png|jpg|mp4|json)\b", "<file>", str(why or ""))
    w = re.sub(r"\d+(\.\d+)?", "#", w)
    return re.sub(r"\s+", " ", w).strip()[:110]


def _rung(name):
    return ROUTE.get(name, name)


def scan(log_text):
    """-> {"failures": [{rung, why, slot, kind}], "fired": {rung: n}}."""
    fails, fired = [], {}
    for line in log_text.splitlines():
        m = PAT_PRE.match(line)
        if m:
            fails.append({"rung": _rung(m.group(2)), "why": m.group(3)[:300], "slot": "", "kind": "precheck"}); continue
        m = PAT_WALK.match(line)
        if m:
            rung = _rung(m.group(3))
            if m.group(4) == "fired": fired[rung] = fired.get(rung, 0) + 1
            else: fails.append({"rung": rung, "why": m.group(5)[:300], "slot": m.group(2), "kind": "rung"})
            continue
        m = PAT_ROUTE.match(line)
        if m:
            fails.append({"rung": _rung(m.group(3)), "why": m.group(5)[:300], "slot": m.group(2) or "", "kind": "route"}); continue
        m = PAT_NEXT.match(line)
        if m and m.group(3) not in ("beat", "the", "a"):
            fails.append({"rung": _rung(m.group(3)), "why": m.group(4)[:300], "slot": m.group(2) or "", "kind": "rung"})
    return {"failures": fails, "fired": fired}


def pending(jobs_dir):
    """Finished jobs not looked at yet (no build/postmortem.json), oldest first."""
    out = []
    for d in sorted(Path(jobs_dir).iterdir()) if Path(jobs_dir).is_dir() else []:
        try: st = json.loads((d / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError): continue
        if st.get("status") in ("done", "finished", "failed", "stopped", "error") and (d / "log.txt").is_file() \
                and not (d / "build" / "postmortem.json").is_file():
            out.append(d)
    return out[-2 * WINDOW:]   # only recent jobs: the guidelines use the last WINDOW anyway (182 old jobs are history)


def investigate(cfg, rows, log=print):
    """What can be checked again while idle: a sign-in that failed at the precheck. -> notes [{rung, now}]."""
    notes, seen = [], set()
    for r in rows:
        site = SITE_RUNG.get(r["rung"])
        if r["kind"] != "precheck" or not site or site in seen: continue
        seen.add(site)
        try:
            from . import precheck
            state, ev = precheck._signin(cfg, site, 0)
            notes.append({"rung": r["rung"], "now": "signed in again (the failure was passing)" if state == "signed_in"
                          else f"still {state}: needs you to sign in to {site} ({str(ev)[:120]})"})
        except Exception as e:
            notes.append({"rung": r["rung"], "now": f"could not be checked again ({type(e).__name__}: {str(e)[:100]})"})
    return notes


def one(cfg, job, log=print, recheck=True):
    """Postmortem of one finished job -> build/postmortem.json."""
    job = Path(job)
    try: text = (job / "log.txt").read_text(encoding="utf-8", errors="replace")
    except OSError: text = ""
    res = scan(text)
    res["notes"] = investigate(cfg, res["failures"], log) if recheck else []
    res.update(job=job.name, at=time.strftime("%Y-%m-%d %H:%M:%S"))
    (job / "build").mkdir(parents=True, exist_ok=True)
    (job / "build" / "postmortem.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def _suggest(rung, att, fails, reasons, notes):
    top = reasons[0][0] if reasons else ""
    t = top.lower()
    if rung in NEVER_DEMOTE: g = "keep in place (a floor / the lowest rung)"
    elif att >= DEMOTE_MIN and fails / max(att, 1) >= DEMOTE_RATE: g = "DEMOTED in the plan: tried after the other picture rungs, before the drawn floor"
    else: g = "keep in place"
    if any(k in t for k in ("sign", "login", "logged out", "not signed")): g += "; sign-in problem: check it at the precheck (the job skips it, never waits)"
    elif any(k in t for k in ("not found", "not usable", "selector", "prompt box")): g += "; the site's page changed: update the route's selectors"
    elif any(k in t for k in ("timeout", "no answer", "within")): g += "; slow: lower its timeout or its share of beats"
    elif "nothing suitable" in t: g += "; searches find nothing that fits: better queries, or fewer beats sent to it"
    for n in notes:
        if n["rung"] == rung: g += f"; re-checked while idle: {n['now']}"
    return g


def guidelines(cfg, log=print):
    """Rebuild guidelines.json and the live RUNG_GUIDELINES.md from the last WINDOW postmortems."""
    jobs = Path(cfg.get("jobs_dir") or "F:/videos_test/jobs")
    pms = []
    for d in sorted(jobs.iterdir()) if jobs.is_dir() else []:
        p = d / "build" / "postmortem.json"
        if p.is_file():
            try: pms.append(json.loads(p.read_text(encoding="utf-8")))
            except (OSError, ValueError): pass
    pms = pms[-WINDOW:]
    stats = {}
    for pm in pms:
        for f in pm.get("failures") or []:
            s = stats.setdefault(f["rung"], {"fails": 0, "fired": 0, "reasons": {}, "jobs": set()})
            s["fails"] += 1; s["jobs"].add(pm["job"])
            k = _reason(f["why"]); s["reasons"][k] = s["reasons"].get(k, 0) + 1
        for r, n in (pm.get("fired") or {}).items():
            s = stats.setdefault(r, {"fails": 0, "fired": 0, "reasons": {}, "jobs": set()})
            s["fired"] += n; s["jobs"].add(pm["job"])
    notes = [n for pm in pms[-1:] for n in pm.get("notes") or []]
    rows, demote = [], []
    for rung, s in sorted(stats.items(), key=lambda kv: -kv[1]["fails"]):
        att = s["fails"] + s["fired"]
        reasons = sorted(s["reasons"].items(), key=lambda kv: -kv[1])[:3]
        g = _suggest(rung, att, s["fails"], reasons, notes)
        if g.startswith("DEMOTED"): demote.append(rung)
        rows.append({"rung": rung, "attempts": att, "failed": s["fails"], "fired": s["fired"],
                     "fail_rate": round(s["fails"] / max(att, 1), 2), "jobs": len(s["jobs"]),
                     "top_reasons": [{"why": w, "n": n} for w, n in reasons], "guideline": g})
    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "jobs": [pm["job"] for pm in pms], "demote": demote, "rungs": rows, "notes": notes}
    root = _root(cfg)
    (root / "guidelines.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    md = [f"# Rung guidelines (live)", "",
          f"Rebuilt {out['at']} from the last {len(pms)} finished job(s): {', '.join(out['jobs']) or 'none'}.",
          "Made by studio/postmortem.py while Video Studio is idle. The plan reads guidelines.json: demoted rungs are tried after",
          "the other picture rungs, just before the drawn floor. A rung that works again leaves the list as the window moves on.", "",
          f"**Demoted now:** {', '.join(demote) or 'none'}", "",
          "| Rung | Attempts | Failed | Fired | Fail rate | Top reasons | Guideline |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        why = "<br>".join(f"{x['n']}× {x['why']}".replace("|", "/") for x in r["top_reasons"])
        md.append(f"| {r['rung']} | {r['attempts']} | {r['failed']} | {r['fired']} | {r['fail_rate']:.0%} | {why} | {r['guideline']} |")
    if notes:
        md += ["", "## Re-checked while idle (newest job)", ""] + [f"- {n['rung']}: {n['now']}" for n in notes]
    (root / "RUNG_GUIDELINES.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return out


def demoted(cfg=None):
    """Rungs the live guidelines demote (read by the plan). Empty when there are none or the file is unreadable."""
    try:
        if cfg is None:
            from . import config
            cfg = config.load()
        if not cfg.get("postmortem_demote", True): return set()
        g = json.loads((_root(cfg) / "guidelines.json").read_text(encoding="utf-8"))
        return {r for r in g.get("demote") or [] if r not in NEVER_DEMOTE}
    except Exception:
        return set()


def apply(names, cfg=None):
    """A rung order with the demoted rungs moved after the other picture rungs (just before the drawn floor)."""
    down = demoted(cfg) & set(names)
    if not down: return list(names)
    from .rungs import DRAWN_FLOOR
    keep = [n for n in names if n not in down]
    at = next((i for i, n in enumerate(keep) if n in DRAWN_FLOOR or n in ("snapshot", "illustration", "card")), len(keep))
    return keep[:at] + [n for n in names if n in down] + keep[at:]


def idle(cfg):
    """True when no job runs or waits and the GPU lock is free."""
    try:
        import urllib.request
        port = int(cfg.get("port") or 42020)
        d = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/jobs", timeout=10).read())
        d = d.get("jobs", d) if isinstance(d, dict) else d
        if any(str(j.get("status")) in ("running", "queued", "pending", "waiting", "paused") for j in d): return False
    except Exception:
        return False
    try:
        lk = json.loads(Path("F:/code/gpu.lock.json").read_text(encoding="utf-8"))
        import psutil
        if lk.get("pid") and psutil.pid_exists(int(lk["pid"])): return False
    except Exception:
        pass
    return True


def run_idle(cfg, log=print):
    """One idle pass: postmortem every pending job (re-checking idleness between jobs), then the live document."""
    done = 0
    for job in pending(cfg.get("jobs_dir") or "F:/videos_test/jobs"):
        if not idle(cfg): return done   # a job started: stop at once, the rest waits for the next idle moment
        try: one(cfg, job, log); done += 1
        except Exception as e: log(f"postmortem {job.name}: {type(e).__name__}: {str(e)[:150]}")
    if done:
        g = guidelines(cfg, log)
        log(f"Postmortem: {done} job(s); demoted: {', '.join(g['demote']) or 'none'}; {_root(cfg) / 'RUNG_GUIDELINES.md'}")
    return done


_thread = None


def watch(every=EVERY):
    """Server start: the idle postmortem runs in the background every `every` seconds, only when idle."""
    global _thread
    if _thread and _thread.is_alive(): return
    def loop():
        from . import config
        while True:
            time.sleep(every)
            try:
                cfg = config.load()
                if cfg.get("postmortem_on", True) and idle(cfg): run_idle(cfg, lambda m: print(m, flush=True))
            except Exception as e:
                print(f"postmortem watcher: {type(e).__name__}: {str(e)[:150]}", flush=True)
    _thread = threading.Thread(target=loop, name="postmortem", daemon=True); _thread.start()
