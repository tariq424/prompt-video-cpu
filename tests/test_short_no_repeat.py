"""A Short never speaks the same line twice (owner 2026-12-04, Katt Williams Short: asides said 2-3 times)."""
import copy
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from studio import director, writer  # noqa: E402

TAKE = "The hiatus is the funny part: he won, then basically forgot comedy was a job."
JOKE = "Classic comic move: get the dream, then ghost it for five years."


def _plan():
    body = ("At 16 he told a bouncer he was a comedian to get into a club, then won a stand-up competition. "
            "The prize was 25 bucks and an opening slot, but he didn't perform again for five years.")
    vo = writer.order_commentary_beat_joke(body, TAKE, JOKE)
    return {"sections": [
        {"id": "b0", "vo": "He grew up hard. That he ran away at 13 only makes you wonder how he found the nerve."},
        {"id": "b1", "vo": vo, "take": TAKE, "commentary": TAKE, "punchline": JOKE, "graphics": []},
        {"id": "b2", "vo": "Follow for more.", "cta": True},
    ]}


def _sentences(plan):
    return Counter(writer._norm(x) for s in plan["sections"] for x in writer._SENT.findall(s["vo"]) if len(x.split()) >= 6)


def test_split_then_voice_reorder_says_each_line_once():
    plan = director.split_short(_plan())
    assert len(plan["sections"]) > 3                       # the aside and the joke became beats of their own
    before = " ".join(s["vo"] for s in plan["sections"])
    writer.place_commentary_before_the_joke(plan)          # what the voice step runs on the split beats
    assert " ".join(s["vo"] for s in plan["sections"]) == before
    assert max(_sentences(plan).values()) == 1


def test_split_pieces_keep_only_asides_they_say():
    for s in director.split_short(_plan())["sections"]:
        for f in ("take", "commentary", "punchline", "joke"):
            if s.get(f): assert s[f] in s["vo"]


def test_comment_already_spoken_elsewhere_is_not_added_again():
    plan = {"sections": [{"id": "b0", "vo": TAKE + " Something else happened next in the story."},
                         {"id": "b1", "vo": "He won the prize at the club that night.", "commentary": TAKE}]}
    writer.place_commentary_before_the_joke(plan)
    assert TAKE not in plan["sections"][1]["vo"]


def test_safety_net_drops_a_repeated_line_but_never_empties_a_beat():
    plan = {"sections": [
        {"id": "b0", "vo": TAKE + " He left Ohio and hitched south to Miami."},
        {"id": "b1", "vo": TAKE},                                          # nothing but the repeat: keeps its words
        {"id": "b2", "vo": TAKE + " At 16 he told a bouncer he was a comedian.", "commentary": TAKE},
    ]}
    n = writer.drop_repeated_lines(plan, log=lambda m: None)
    assert n == 1
    assert plan["sections"][1]["vo"] == TAKE
    assert plan["sections"][2]["vo"] == "At 16 he told a bouncer he was a comedian."
    assert "commentary" not in plan["sections"][2]


def test_short_lines_and_cta_are_left_alone():
    plan = {"sections": [{"id": "b0", "vo": "Wow. Follow for more."}, {"id": "b1", "vo": "Wow. Follow for more.", "cta": True}]}
    assert writer.drop_repeated_lines(plan, log=lambda m: None) == 0


def test_comment_with_other_quote_style_is_not_spoken_twice():
    # Iran explainer: comment written with ', narration with a curly apostrophe -> said twice
    com = "Our take: the panic isn't just rumor, it's official rhetoric, and that's arguably scarier."
    vo = "Officials warned of strikes. " + com.replace("'", "’")
    out = writer.order_commentary_beat_joke(vo, com)
    assert writer._norm(out).count("our take") == 1


def test_near_repeat_of_a_fact_is_dropped_and_the_fuller_line_kept():
    plan = {"sections": [{"id": "b0", "vo": "That he ran away at thirteen only makes you wonder. "
                          "He was tied to a pole and beaten with a two-by-four from ages five to twelve. "
                          "From ages five to twelve, Katt Williams says he was tied to a pole in a basement and beaten, "
                          "first with belts, then a water hose and a two-by-four."}]}
    assert writer.drop_repeated_lines(plan, log=lambda m: None) == 1
    vo = plan["sections"][0]["vo"]
    assert "He was tied to a pole and beaten" not in vo and "in a basement" in vo and vo.startswith("That he ran away")


def test_a_different_name_or_number_is_a_different_fact():
    plan = {"sections": [{"id": "s4", "vo": "Now, Google's cash flow has gone negative this quarter for sure. "
                          "Amazon's cash flow has gone negative this quarter for sure too."},
                         {"id": "s5", "vo": "Iran bought 40 tons of uranium last year from them. Iran bought 60 tons of uranium last year from them."}]}
    assert writer.drop_repeated_lines(plan, log=lambda m: None) == 0


def test_abbreviations_do_not_end_a_sentence():
    assert writer._vo_sentences("Iran braces for a U.S. strike. Mr. Smith left!") == ["Iran braces for a U.S. strike.", "Mr. Smith left!"]
