"""M1 array GDS integrity and LVS. Verify: pytest -q -m eda tests/test_array_lvs.py"""

import gdstk
import pytest

from engram.gen.array import plan_array
from engram.gen.gds import GDS_LIB, write_array_gds
from engram.verify.env import find_env

ENV = find_env()
pytestmark = pytest.mark.eda


def _geom(cell):
    return {(p.layer, p.datatype, tuple(sorted(map(tuple, p.points.round(4).tolist()))))
            for p in cell.get_polygons()}


@pytest.mark.skipif(not GDS_LIB.is_dir(), reason="foundry cell GDS not installed")
def test_every_cell_keeps_its_own_geometry(tmp_path):
    """Regression: sub-cell names clash across the library files (the dummy-row cell's
    sram_sp_cell_opt1_ce has no bit-line contact). Each placed cell must be written with
    exactly the geometry of its own library file."""
    plan = plan_array(3, 3)
    write_array_gds(plan, tmp_path / "a.gds")
    out = {c.name: c for c in gdstk.read_gds(str(tmp_path / "a.gds")).cells}
    for name in sorted({p.cell for p in plan.placements}):
        ref = next(c for c in gdstk.read_gds(str(GDS_LIB / f"{name}.gds")).cells
                   if c.name == name)
        assert _geom(out[name]) == _geom(ref), name


@pytest.mark.skipif(ENV.magic is None or ENV.netgen is None or not ENV.has_pdk()
                    or not GDS_LIB.is_dir(), reason="Magic/netgen/PDK/cells not installed")
@pytest.mark.parametrize("rows,cols", [(3, 3), (9, 17)])
def test_array_lvs_matches_uniquely(tmp_path, rows, cols):
    from engram.verify.array_lvs import array_lvs

    plan = plan_array(rows, cols)
    r = array_lvs(plan, tmp_path)
    assert r.shorted == r.shorted_expected
    assert r.lvs.match and r.lvs.unique, r.lvs.report_tail
    assert r.devices == 6 * (rows + 1) * (cols + 1) - (rows + 1)  # replica: one tied off
