"""Owner 2026-12-03 (Panama test): no airliner or shards unless the line is about them; water and lock walls under ships."""
from studio import scene_beats, stage_rung

def _scene(*kinds):
    return {"look": "model", "objects": [{"kind": k, "label": "", "at": [0.1 * i, 0], "enter": 0.3 + i} for i, k in enumerate(kinds)]
            + [{"kind": "check", "label": "", "at": [0.8, 0], "enter": 4}]}   # something always drawable

def kinds(c): return [o["kind"] for o in c["objects"]]

def test_airliner_and_shards_only_when_the_line_says_so():
    c = scene_beats.clean(_scene("airliner", "fragments", "clock"), 6, "So why does the whole canal run on rain?")
    assert "airliner" not in kinds(c) and "fragments" not in kinds(c)
    sc = _scene("airliner", "fragments"); sc["objects"][1]["assemble"] = False   # shards breaking apart
    c = scene_beats.clean(sc, 6, "The jet broke apart over the runway.")
    assert "airliner" in kinds(c) and "fragments" in kinds(c)
    # owner 2026-12-04 ("floating triangles represent what?"): shards assembling into an abstract shape never stay
    c = scene_beats.clean(_scene("airliner", "fragments"), 6, "The jet broke apart over the runway.")
    assert "airliner" in kinds(c) and "fragments" not in kinds(c)

def test_water_and_walls_under_a_canal_line():
    c = scene_beats.clean(_scene("clock"), 6, "Fresh water pours into the lock chamber and lifts the ship.")
    assert kinds(c)[:2] == ["water", "walls"]
    c = scene_beats.clean(_scene("clock"), 6, "A tanker crosses the open ocean.")
    assert kinds(c)[0] == "water" and "walls" not in kinds(c)
    c = scene_beats.clean(_scene("clock"), 6, "Moody's sees a shortfall.")
    assert "water" not in kinds(c)

def test_water_survives_the_skin_and_ships_float():
    c = scene_beats.clean(_scene("clock", "arrow"), 6, "The ship rises nine meters in the lock.")
    s = stage_rung.with_skin(c, {"name": "subject", "motion": "float"})
    assert kinds(s)[:3] == ["water", "walls", "skin"] and "arrow" not in kinds(s)
    assert scene_beats.floats("a cargo ship in the canal") and not scene_beats.floats("an investor in an office")
