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
import re
import sys
import time
from pathlib import Path


def _rematch(tv, rows, tiles, tries=2):
    """2026-11-30 (Flydubai redo): Flow made 16 pictures without the "S03" titles and the factory's DeepSeek matcher got a
    reply with no JSON, so all 16 were dropped. A short, strict ask, retried; a reply that still can't be read matches
    nothing (a picture is never guessed onto a beat)."""
    if not rows or not tiles:
        return {}
    listing = "\n".join(f"T{i}: {t.get('label') or '(untitled)'}" for i, t in enumerate(tiles))
    scenes = "\n".join(f"{r['asset']}: {r['prompt'][:160]}" for r in rows)
    ask = ("Match each generated image (by its title) to the scene it was made for. Leave out any you are unsure of.\n"
           f"IMAGES:\n{listing}\n\nSCENES:\n{scenes}\n\n"
           'Reply with ONLY a JSON object, no other words: {"<scene id>": "T<number>", ...}')
    for _ in range(tries):
        try:
            j = tv._json_of(tv.ask(ask, system="You reply with one JSON object only.", max_tokens=1500))
        except Exception as e:
            tv.log(f"  re-matching: {str(e)[:100]}")
            continue
        out, used = {}, set()
        ids = {r["asset"] for r in rows}
        for asset, tid in (j or {}).items():
            m = re.match(r"T(\d+)$", str(tid).strip())
            if asset in ids and m and int(m.group(1)) < len(tiles) and int(m.group(1)) not in used:
                used.add(int(m.group(1))); out[asset] = tiles[int(m.group(1))]
        return out
    return {}


def _open_project(fa, tv, page, url):
    """Reopen an earlier Flow project (the Asset Bible's) so its pictures can be ingredients. -> its URL, or None when it
    did not open (the batch then starts a new project without ingredients)."""
    try:
        fa.goto(page, url)
        page.wait_for_timeout(6000)
        if not fa.run_gate(page):
            raise fa.Blocker("Flow sign-in not confirmed")
        fa.close_news(page)
        if "/project/" not in page.url:
            tv.log(f"Flow: the Asset Bible project did not open (at {page.url}); a new project without its pictures")
            return None
        return page.url
    except fa.Blocker:
        raise
    except Exception as e:
        tv.log(f"Flow: the Asset Bible project did not open ({str(e)[:120]}); a new project without its pictures")
        return None


def _wait_stall(fa, tv, page, before, expected, minutes, msg, first_wait=5.0, stall=3.0):
    """Poll Flow's grid every 20 s until every picture is in, or no NEW picture has come for `stall` minutes (none at all:
    `first_wait` minutes), or `minutes` in all. Owner 2026-12-03: the Cybersecurity batch had 7 of 20 by minute 5 and then
    nothing, and still waited the full 15 minutes; the factory's own wait only gives up after 10 minutes."""
    import time as _t
    t0, last, changed, steady, approved = _t.time(), -1, _t.time(), 0, False
    new = []
    while _t.time() - t0 < minutes * 60:
        page.wait_for_timeout(20000)
        fa._session_refusal(page, msg)            # raises AutomationFlagged on a rate/unusual-activity notice
        if not approved:
            approved = tv._approve_once(page, False)
        new = [t for t in tv._tiles(page) if t["key"] not in before]
        if len(new) != last:
            changed, steady = _t.time(), 0
        else:
            steady += 1
        last = len(new)
        quiet = (_t.time() - changed) / 60
        tv.log(f"  {_t.time() - t0:4.0f} s: {len(new)} of {expected} new item(s)")
        if len(new) >= expected and steady >= 1:
            return new
        if not new and _t.time() - t0 >= first_wait * 60:
            return []
        if new and quiet >= stall:
            tv.log(f"  no new picture for {stall:g} min - continuing with the {len(new)} Flow made")
            return new
    return new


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
    first = int(data.get("first_n") or 1)   # after the reference pictures already in a reopened project (S01, S02 ...)
    rows = [{"n": i, "mode": "still", "prompt": b["prompt"], "narration": b.get("narration") or "", "extras": [],
             "refs": b.get("refs") or []} for i, b in enumerate(beats, first)]
    todo = [{"asset": b["id"], "n": i, "extra": "", "mode": "still", "prompt": b["prompt"]} for i, b in enumerate(beats, first)]
    code = 0
    pw = ctx = page = None
    try:
        pw, ctx, page = fa.attach_or_launch(onscreen=False, lock_desc="Video Studio flow batch")
        res["project"] = _open_project(fa, tv, page, data.get("project")) if data.get("project") else None
        if res["project"]:
            tv.log(f"Flow project (reopened, with the Asset Bible pictures): {res['project']}")
            for r in rows:   # owner 2026-12-02: the bible's own picture is the ingredient, so it is the same man
                for ref in r["refs"]:
                    r["prompt"] += (f" Use the reference image titled \"{ref['label']}\" in this project ({ref['name']}) "
                                    f"as an ingredient so it looks exactly the same.")
        else:
            res["project"] = tv._new_project(page)
            tv.log(f"Flow project: {res['project']}")
        ctx_line = str(data.get("context") or "").strip()   # the story facts, once for the whole message
        msg = tv.SCENE_PREAMBLE + (f"\nEvery scene stays true to these story facts: {ctx_line}" if ctx_line else "") \
            + "\n\n" + tv._scene_lines(rows) \
            + (f"\n\nIMPORTANT: start every item's title with its scene label, exactly S{first:02d}, S{first + 1:02d} ... "
               f"(for example \"S{first:02d} server hall\"). The label is the item's TITLE only: never write it, or any "
               f"other text or number, inside the picture. "
               "Untitled or renamed items cannot be used.")   # 2026-12-01: a 9-scene batch came back titled "Man standing in data center"
        before = {x["key"] for x in tv._tiles(page)}
        tv.log(f"Flow message: {len(rows)} scene(s) in one Agent message")
        tv._send(page, msg)
        # profile 2026-12-03: four batches made 0 of 20 pictures and still waited 13-31 min each. Flow's first picture comes
        # in 1-2 min when it works; nothing after `first_wait` minutes = this batch is not coming, stop now
        first_wait = float(data.get("first_wait_min") or 5)
        stall = float(data.get("stall_min") or 3)
        got = _wait_stall(fa, tv, page, before, len(rows), wait_min, msg, first_wait, stall)
        if not got:
            tv.log(f"Flow: nothing in the first {first_wait:g} min; not waiting the rest of the {wait_min:g} min")
            res["error"] = f"no picture in the first {first_wait:g} min"
        tv.log(f"Flow: {len(got)} of {len(rows)} picture(s) made")
        res["labels"] = [t.get("label", "") for t in got]   # what Flow titled them (for the log)
        matched = tv._match(todo, got)
        if len(matched) < min(len(got), len(todo)):
            matched.update(_rematch(tv, [r for r in todo if r["asset"] not in matched],
                                    [t for t in got if t["key"] not in {m["key"] for m in matched.values()}]))
            tv.log(f"Flow: {len(matched)} picture(s) matched to their scenes")
        for r in todo:
            tile = matched.get(r["asset"])
            if not tile:
                continue
            img = fa._download(tile["key"], ctx, page, "image")
            if img:
                (out / f"{r['asset']}.jpg").write_bytes(img)
                res["saved"].append(r["asset"])
        tv.log(f"Flow: saved {len(res['saved'])} picture(s)")
        # 2026-12-01 (Asset Bible test): Flow titled 9 pictures "Man standing in data center" with no scene numbers and all
        # 9 were dropped. A picture no title placed is kept as extra_NN.jpg; Video Studio places it by what it shows.
        used = {m["key"] for m in matched.values()}
        res["extras"] = []
        for k, t in enumerate(x for x in got if x["key"] not in used):
            img = fa._download(t["key"], ctx, page, "image")
            if img:
                (out / f"extra_{k:02d}.jpg").write_bytes(img)
                res["extras"].append({"file": f"extra_{k:02d}.jpg", "label": t.get("label", "")})
        if res["extras"]:
            tv.log(f"Flow: {len(res['extras'])} picture(s) kept for placing by content")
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
