"""Owner 2026-11-30: the Futurepedia style atlas as a library; a beat about figures is drawn out of band (Data Skyline)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import atlas_beats as ab, rung_walk  # noqa: E402

NAR = "Denmark scored 90, Finland 88, while the United States fell to 65 and Russia sank to 22."


def test_the_library_has_all_27_styles_with_their_cards():
    cards = ab.cards()
    assert len(cards) == 27 and all((ab.ATLAS / "styles" / f"{c['slug']}.js").is_file() for c in cards)
    assert all(c.get("good_for") and c.get("look") for c in cards)
    assert (ab.ATLAS / "lib" / "stage.js").is_file() and (ab.ATLAS / "player.html").is_file()


def test_figures_make_a_data_beat_and_years_alone_do_not():
    assert ab.kind(NAR) == "data"
    assert ab.kind("Revenue rose 40 percent last year.") == "data"
    assert ab.kind("In 1967 the city changed hands.") is None
    assert ab.kind("The pilot turned back toward Dubai.") is None


def test_a_number_the_narration_never_said_is_refused():
    c = {"data": [{"label": "Denmark", "value": 90}, {"label": "Mars", "value": 12}]}
    with pytest.raises(ValueError):
        ab.clean_skyline(c, NAR)
    with pytest.raises(ValueError):
        ab.clean_skyline({"fits": False}, NAR)


def test_a_ranking_stands_smallest_to_largest_and_invented_gaps_are_dropped():
    c = {"kicker": "index", "title": ["a"], "takeaway": ["b"], "unit": "points", "hero": 0, "gaps": ["2", "23", "43"],
         "data": [{"label": "Denmark", "value": 90}, {"label": "Finland", "value": 88}, {"label": "US", "value": 65}, {"label": "Russia", "value": 22}]}
    out = ab.clean_skyline(c, NAR)
    assert [r["value"] for r in out["data"]] == [22, 65, 88, 90] and out["data"][out["hero"]]["label"] == "DENMARK"
    assert out["gaps"] == []
    years = ab.clean_skyline({"data": [{"label": "2024", "value": 58}, {"label": "2019", "value": 12}]}, "12 in 2019 and 58 in 2024")
    assert [r["label"] for r in years["data"]] == ["2024", "2019"]          # a series over time keeps its order


def test_the_filled_source_keeps_the_style_and_swaps_only_the_content():
    c = ab.clean_skyline({"kicker": "Index", "title": ["Denmark", "leads"], "takeaway": ["Russia", "lags"], "unit": "points",
                          "data": [{"label": "Russia", "value": 22}, {"label": "Denmark", "value": 90}]}, NAR)
    src = ab.skyline_source(c, "_gen_test", 6.0)
    assert "const DATA = [\n    { label: \"RUSSIA\", value: 22 }" in src and "id: \"_gen_test\"" in src
    assert "WORLD POPULATION" not in src and "1804" not in src and "registerStyle({" in src and "duration: 8.5," in src


def test_a_data_beat_puts_the_stage_rung_first():
    assert rung_walk.walk_names(NAR)[0] == "physics_react" and "blender" in rung_walk.walk_names(NAR)
    assert "blender" not in rung_walk.walk_names("A quiet street at dawn.")   # (stock now follows the AI picture rungs)
    assert ab.filler_for(NAR, 1080, 1920) == (None, None)                     # portrait: the landscape-only style is not used


def test_growth_and_bursts_go_to_the_particle_swarm():
    assert ab.kind("A single patch of algae spreads until it chokes the lake.") == "process"
    assert ab.kind("The tank exploded.") == "process"
    c = ab.clean_swarm({"story": "burst", "main": "orange", "minor": "white", "wall": "navy",
                        "captions": ["Pressure builds", "Steel strains", "It ruptures", "Fragments fly"]}, "the tank exploded")
    src = ab.swarm_source(c, "_gen_swarm")
    assert '"story": "burst"' in src and "popcorn" not in src.split("registerStyle({")[0] and "id: \"_gen_swarm\"" in src
    assert "if (STORY === 'burst') {" in src
    import pytest
    with pytest.raises(ValueError):
        ab.clean_swarm({"story": "grow", "captions": ["It grew 40 times", "b"]}, "the algae spread")      # a number never said
    with pytest.raises(ValueError):
        ab.clean_swarm({"fits": False}, "x")


def test_spelled_out_figures_count_and_pass_the_number_check():
    # owner 2026-12-01: the writer spelled every figure out, so no beat counted as a figure and STAGE never fired
    s3 = "Moody's Analytics projects a hundred and twenty billion dollar AI revenue shortfall by twenty thirty."
    assert ab.spelled_as_digits(s3) == "Moody's Analytics projects 120 billion dollar AI revenue shortfall by 2030."
    assert ab.numbers(s3) == ["120 billion"] and ab.kind(s3) == "data"
    s1 = "The biggest tech companies plan roughly four hundred billion dollars in AI data center spending this year."
    assert ab.numbers(s1) == ["400 billion"] and ab.kind(s1) == "data"
    assert ab.numbers("Revenue grew to two point five billion, up from nine hundred million.") == ["2.5 billion", "900 million"]
    assert ab.numbers("It rose to forty percent, three times the norm.") == ["40 percent", "3"]
    assert ab._said(120, s3) and ab._said(400, s1) and ab._said(2.5, "two point five billion")
    assert rung_walk.walk_names(s3)[0] == "physics_react" and "blender" in rung_walk.walk_names(s3)


def test_bare_small_words_and_spoken_years_are_not_figures():
    for t in ("One of them said it two years ago.", "No one knows, and someone left.", "By twenty thirty the boom may end.",
              "Eisman says watch the gap between AI capital spending and actual customer revenue."):
        assert ab.kind(t) is None, t
    assert ab.spelled_as_digits("in nineteen eighty-four") == "in 1984"


def test_one_scaled_figure_is_a_figure_beat():
    # test 2026-12-02: one money figure and no data word in that half of the line missed STAGE
    assert ab.kind("even open. Big tech plans roughly four hundred billion dollars on AI buildings this year.") == "data"
    assert ab.kind("It rose to forty percent.") == "data" and ab.kind("It cost $72.") == "data"
    assert ab.kind("He waited 3 hours.") is None


def test_a_scale_word_after_digits_stays_with_them():
    # "72 million" read as "72 1 million" (two figures) once spelled-out numbers were read
    assert ab.numbers("Revenue of $72 million.") == ["$72 million"]
    assert ab.numbers("2.5 billion and 900 million") == ["2.5 billion", "900 million"]
