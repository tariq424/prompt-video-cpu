"""One Flow batch for Video Studio, with the Video factory's own Flow code (owner, 2026-11-30).

The factory's topic page has sent whole batches to Google Flow as ONE Agent message since 2026-11-22 without a refusal
(renders 22, 23 and 24 Nov). This driver reuses exactly that code (F:\\code\\video-flow: topic_video._new_project / _send /
_wait_for / _match, flow_automation's browser profile, download and machine-wide Flow interlock), so Video Studio never
scripts Flow prompt by prompt.

    python scripts/flow_batch_driver.py <batch.json> <out_dir> [--factory F:\\code\\video-flow] [--wait-min 30]

batch.json: {"title": "...", "beats": [{"id": "s1_3", "prompt": "...", "narration": "..."}]}   (stills only, no Veo)
out_dir/<id>.jpg for every picture Flow made and we could match; out_dir/result.json with what happened.
Exit codes: 0 done (maybe partial), 2 blocked (sign-in, busy, layout), 3 FLAGGED (a rate-limit or unusual-activity
notice: the caller switches the Flow batch rung off for good).
"""
import json
import sys
import time
from pathlib import Path


def main():
    args = sys.argv[1:]
    batch, out = Path(args[0]), Path(args[1])
    factory = Path(args[args.index("--factory") + 1]) if "--factory" in args else Path(r"F:\code\video-flow")
    wait_min = float(args[args.index("--wait-min") + 1]) if "--wait-min" in args else 30.0
    out.mkdir(parents=True, exist_ok=True)
    res = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "saved": [], "project": None, "error": None}
    save = lambda: (out / "result.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    sys.path.insert(0, str(factory))
    import flow_automation as fa
    import topic_video as tv

    data = json.loads(batch.read_text(encoding="utf-8"))
    beats = data["beats"]
    rows = [{"n": i, "mode": "still", "prompt": b["prompt"], "narration": b.get("narration") or "", "extras": []}
            for i, b in enumerate(beats, 1)]
    todo = [{"asset": b["id"], "n": i, "extra": "", "mode": "still", "prompt": b["prompt"]} for i, b in enumerate(beats, 1)]
    code = 0
    pw = ctx = page = None
    try:
        pw, ctx, page = fa.attach_or_launch(onscreen=False, lock_desc="Video Studio flow batch")
        res["project"] = tv._new_project(page)
        tv.log(f"Flow project: {res['project']}")
        ctx_line = str(data.get("context") or "").strip()   # the story facts, once for the whole message
        msg = tv.SCENE_PREAMBLE + (f"\nEvery scene stays true to these story facts: {ctx_line}" if ctx_line else "") \
            + "\n\n" + tv._scene_lines(rows)
        before = {x["key"] for x in tv._tiles(page)}
        tv.log(f"Flow message: {len(rows)} scene(s) in one Agent message")
        tv._send(page, msg)
        got = tv._wait_for(page, before, len(rows), wait_min, msg, False)
        tv.log(f"Flow: {len(got)} of {len(rows)} picture(s) made")
        matched = tv._match(todo, got)
        for r in todo:
            tile = matched.get(r["asset"])
            if not tile:
                continue
            img = fa._download(tile["key"], ctx, page, "image")
            if img:
                (out / f"{r['asset']}.jpg").write_bytes(img)
                res["saved"].append(r["asset"])
        tv.log(f"Flow: saved {len(res['saved'])} picture(s)")
    except fa.AutomationFlagged as e:
        res["error"] = f"FLAGGED: {e}"; code = 3
    except fa.Blocker as e:
        res["error"] = f"blocked: {e}"; code = 2
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {e}"; code = 2
    finally:
        res["ended"] = time.strftime("%Y-%m-%d %H:%M:%S")
        save()
        try:
            if ctx is not None:
                ctx.browser.new_browser_cdp_session().send("Browser.close")   # leave nothing on screen
        except Exception:
            pass
        try:
            if pw is not None:
                pw.stop()
        except Exception:
            pass
    print("FLOW_BATCH_DONE", json.dumps({"saved": len(res["saved"]), "error": res["error"]}), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
