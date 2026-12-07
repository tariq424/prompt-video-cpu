"""The two-step DeepSeek process (owner 2026-12-07 eve).

Step 1: the script is written in ONE chat - the writer's outline and section messages, recorded by llm.thread.
Step 2: the last message of that same chat (the narration is never sent back) asks for every scene's visual prompt in the
owner's template (AI_INSTRUCTIONS.txt: Visual Prompt line, NARRATION: line, blank line between scenes). Each visual slot of
the plan gets its prompt as v["template_prompt"]. The director sends those to Google Flow in ONE batch as the primary B-roll
(its per-beat shot call is skipped for them); the other rungs (Atlas, Rapier, Grok, public archives) fill the gaps.
"""
import re
from pathlib import Path

TEMPLATE_FILE = Path(__file__).with_name("AI_INSTRUCTIONS.txt")

END_OF_CHAT = """Now, based on our entire chat, generate the visual prompts for every scene using the attached template.

{counts}
Start each section with a line "## SECTION <number>", then its scenes in the order they are spoken, each scene in the
template's exact format. Never show a real, named person's face (show the place, the object, the document or the scene
instead); no on-screen text, logos or watermarks.

ATTACHED TEMPLATE:
{template}"""

_HEAD = re.compile(r"^#+\s*SECTION\s+(\d+)", re.I)


def parse(text):
    """-> {section number: [(visual prompt, narration)]} from '## SECTION k' blocks in the template format."""
    out, k = {}, None
    for block in re.split(r"\n\s*\n", str(text or "").replace("\r", "")):
        lines = [l.strip() for l in block.strip().splitlines() if l.strip()]
        while lines and _HEAD.match(lines[0]):
            k = int(_HEAD.match(lines[0]).group(1)); out.setdefault(k, []); lines = lines[1:]
        if k is None or not lines:
            continue
        nar = next((l for l in lines if l.upper().startswith("NARRATION:")), "")
        vis = " ".join(l for l in lines if not l.upper().startswith("NARRATION:")).strip().strip("*").strip()
        if vis:
            out[k].append((vis, nar.split(":", 1)[1].strip() if nar else ""))
    return out


def fill(llm, system, plan, thread, log, jobdir=None):
    """Send the end-of-chat message and put the prompts on the plan's visuals. -> how many visuals got one."""
    try:
        template = TEMPLATE_FILE.read_text(encoding="utf-8")
        counts = "\n".join(f"Section {k}: {len(s.get('visuals') or [])} scene(s)" for k, s in enumerate(plan["sections"], 1))
        llm.thread = thread
        try:
            ans = llm.trace("template prompts").follow_up(system, END_OF_CHAT.format(counts=counts, template=template))
        finally:
            llm.thread = None
        if jobdir:
            try:
                (Path(jobdir) / "template_prompts.txt").write_text(ans, encoding="utf-8")
            except OSError:
                pass
        got, n, short = parse(ans), 0, []
        total = 0
        for k, s in enumerate(plan["sections"], 1):
            vis = [v for v in s.get("visuals") or [] if isinstance(v, dict)]
            total += len(vis)
            for v, (p, nar) in zip(vis, got.get(k) or []):
                v["template_prompt"], v["template_narration"] = p, nar
                n += 1
            if len(got.get(k) or []) < len(vis):
                short.append(k)
        log(f"  visual prompts (last message of the script chat, owner's template): {n} of {total} scenes"
            + (f"; section(s) {', '.join(map(str, short))} got fewer - those beats write their own shot" if short else ""))
        return n
    except Exception as e:
        if str(e) in ("cancelled", "stopped"):
            raise
        log(f"  visual prompts from the script chat failed ({str(e)[:120]}); beats write their own shots")
        return 0
