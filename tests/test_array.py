"""M1: bitcell array tiler. Verify: pytest -q tests/test_array.py (add -m eda for DRC)."""

import json
from pathlib import Path

import pytest

from engram.gen.array import CAP_H, COL_PITCH, ROW_H, STRAP_W, odd_dims, plan_array
from engram.gen.fingerprint import fingerprint, plan_items

FIX = Path(__file__).parent / "fixtures"


def test_matches_openram_1kb():
    """Same cells, positions and orientations as OpenRAM v1.2.50's 1 KB SKY130 array."""
    ref = json.loads((FIX / "openram_1kb_array.json").read_text())
    fp = fingerprint(plan_items(plan_array(ref["rows"], ref["cols"])))
    assert fp["counts"] == ref["counts"]
    assert fp["sha256"] == ref["sha256"]


@pytest.mark.parametrize("rows,cols", [(3, 3), (9, 17), (65, 65), (513, 3)])
def test_geometry(rows, cols):
    plan = plan_array(rows, cols)
    G, H = cols + 1, rows + 1
    assert plan.width == pytest.approx(STRAP_W + COL_PITCH * G)
    assert plan.height == pytest.approx(2 * CAP_H + ROW_H * H)
    # cells + straps per row, two cap rows, two row-cap columns with corners
    assert len(plan.placements) == H * (2 * G - 1) + 2 * (2 * G - 1) + 2 * (H + 2)
    for p in plan.placements:  # every origin on the 5 nm manufacturing grid
        assert abs(p.x * 200 - round(p.x * 200)) < 1e-6
        assert abs(p.y * 200 - round(p.y * 200)) < 1e-6


def test_odd_rule():
    assert odd_dims(64, 64) == (65, 65)
    assert odd_dims(65, 128) == (65, 129)
    with pytest.raises(ValueError, match="odd"):
        plan_array(64, 65)
    with pytest.raises(ValueError, match="odd"):
        plan_array(65, 64)
    plan_array(64, 64, allow_even=True)


def _need_drc():
    from engram.gen.gds import GDS_LIB
    from engram.verify.env import find_env

    e = find_env()
    if not (e.klayout and e.has_pdk() and GDS_LIB.is_dir()):
        pytest.skip("klayout / PDK / foundry cell GDS not installed")


@pytest.mark.eda
@pytest.mark.parametrize("rows,cols,clean", [(9, 9, True), (9, 8, False), (8, 9, False)])
def test_klayout_drc(tmp_path, rows, cols, clean):
    _need_drc()
    from engram.gen.gds import write_array_gds
    from engram.verify.klayout import run_drc

    plan = plan_array(rows, cols, allow_even=True)
    gds = tmp_path / "a.gds"
    top = write_array_gds(plan, gds)
    res = run_drc(gds, top, tmp_path / "a.lyrdb")
    assert res.clean == clean, res.categories
