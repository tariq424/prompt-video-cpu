"""Google Flow in ONE batch per video, for the beats nothing cheaper covered (owner, 2026-11-30).

The Video factory has sent whole batches to Flow as one Agent message since 2026-11-22 (topic renders 22, 23, 24 Nov:
3-5 pictures each, no refusal). Video Studio now does the same, sparingly: after the cheap pass (source, the STAGE rung
for figures, stock), the beats still without a picture go to Flow together, once, and the second pass offers each its
Flow picture before the AI picture rungs. Per-prompt Flow use stays off (flow_on false): that is what got flagged.

The batch runs scripts/flow_batch_driver.py in a subprocess with the factory's own Flow code, browser profile and
Flow-browser interlock (one driver at a time, the factory included). If Flow ever answers with a rate-limit or
unusual-activity notice, the rung switches itself off for good (flow_batch_off.json beside the jobs folder) and says so.

Settings: flow_batch_on (true), flow_batch_min (3 beats, else not worth a batch), flow_batch_max (20 per video),
flow_batch_wait_min (30), flow_factory_dir (F:\\code\\video-flow), flow_batch_python ("python").
"""
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "scripts" / "flow_batch_driver.py"


def _off_file(cfg):
    return Path(cfg.get("jobs_dir") or r"F:\videos_test\jobs").parent / "flow_batch_off.json"


def enabled(cfg):
    """(on, why)."""
    if not cfg.get("flow_batch_on", True):
        return False, "the Flow batch is off (flow_batch_on)"
    f = _off_file(cfg)
    if f.exists():
        try:
            why = json.loads(f.read_text(encoding="utf-8")).get("why", "")
        except (OSError, ValueError):
            why = ""
        return False, f"the Flow batch switched itself off ({why[:120]})"
    if not (Path(cfg.get("flow_factory_dir") or r"F:\code\video-flow") / "topic_video.py").is_file():
        return False, "the Video factory's Flow code is not on this PC"
    return True, ""


def switch_off(cfg, why, log):
    _off_file(cfg).write_text(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "why": why}, indent=1), encoding="utf-8")
    log(f"Flow batch: Flow refused the batch ({why[:160]}). The Flow batch is now OFF for every video "
        f"(delete {_off_file(cfg)} to allow it again)")


def run(cfg, job, beats, log, stop=lambda: False, sub="flow_batch"):
    """beats: [{"id", "prompt", "narration"}] -> {id: Path to its picture}. Never raises."""
    on, why = enabled(cfg)
    if not on:
        log(f"Flow batch: skipped ({why})"); return {}
    beats = beats[: int(cfg.get("flow_batch_max", 20))]
    if len(beats) < int(cfg.get("flow_batch_min", 3)):
        log(f"Flow batch: only {len(beats)} beat(s) left without a picture; not worth a Flow batch"); return {}
    wd = Path(job) / "build" / sub   # "asset_bible": the pre-production reference pictures
    wd.mkdir(parents=True, exist_ok=True)
    have = {p.stem: p for p in wd.glob("*.jpg")}
    if all(b["id"] in have for b in beats):
        log(f"Flow batch: {len(beats)} picture(s) already made for this job"); return {b["id"]: have[b["id"]] for b in beats}
    for b in beats:   # one scene, one short prompt (the factory's own batches run ~300 characters a scene)
        b["prompt"] = " ".join(str(b.get("prompt") or "").split())[:int(cfg.get("flow_batch_prompt_chars", 600))]
    (wd / "batch.json").write_text(json.dumps({"title": Path(job).name, "beats": beats, "context": (cfg.get("story_facts") or "")[:1200]},
                                              indent=1, ensure_ascii=False), encoding="utf-8")
    wait = float(cfg.get("flow_batch_wait_min", 15))   # Flydubai redo: 16 of 20 in 7 min; nothing more came after that
    cmd = [cfg.get("flow_batch_python") or "python", "-u", str(DRIVER), str(wd / "batch.json"), str(wd),
           "--factory", str(cfg.get("flow_factory_dir") or r"F:\code\video-flow"), "--wait-min", f"{wait:g}"]
    log(f"Flow batch: {len(beats)} beat(s) in one Flow message (waiting up to {wait:g} min for the pictures)")
    t0 = time.time()
    try:
        pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for line in pr.stdout:
            line = line.rstrip()
            if line and not line.startswith("FLOW_BATCH_DONE"):
                log(f"  flow: {line[:200]}")
            if stop():
                pr.kill(); raise RuntimeError("cancelled")
            if time.time() - t0 > (wait + 20) * 60:
                pr.kill(); log("Flow batch: took too long; stopped it"); break
        code = pr.wait(timeout=60)
    except RuntimeError:
        raise
    except Exception as e:
        log(f"Flow batch: could not run ({type(e).__name__}: {str(e)[:150]})"); return {}
    try:
        res = json.loads((wd / "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        res = {}
    if code == 3:
        switch_off(cfg, res.get("error") or "rate limit / unusual activity", log)
    elif res.get("error"):
        log(f"Flow batch: {res['error'][:200]}")
    got = {p.stem: p for p in wd.glob("*.jpg") if p.stem in {b["id"] for b in beats}}
    log(f"Flow batch: {len(got)} of {len(beats)} picture(s) back in {(time.time() - t0) / 60:.0f} min")
    return got
