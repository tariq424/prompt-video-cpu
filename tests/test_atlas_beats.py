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
    assert rung_walk.walk_names(NAR)[0] == "blender"
    assert rung_walk.walk_names("A quiet street at dawn.")[0] != "blender"   # (stock now follows the AI picture rungs)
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
