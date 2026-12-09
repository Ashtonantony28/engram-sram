"""M2: every periphery leaf is DRC-clean in Magic drc(full) and KLayout and LVS-clean
(unique netgen match against the generator's own transistor list).
Verify: pytest -q tests/leaf"""

import pytest

from engram.layout.column import column_mux, precharge
from engram.layout.senseamp import sense_amp
from engram.layout.wldriver import wl_driver, wl_driver_strip
from engram.layout.writedriver import write_driver
from engram.verify.leaf import check_leaf

from .conftest import NEEDS_EDA

pytestmark = [pytest.mark.eda, NEEDS_EDA]

LEAVES = {
    "precharge": precharge,
    "colmux2_s0": lambda: column_mux(2, 0),
    "colmux4_s3": lambda: column_mux(4, 3),
    "colmux8_s5": lambda: column_mux(8, 5),
    "sense_amp": sense_amp,
    "write_driver": write_driver,
    "wl_driver": wl_driver,
    "wl_driver_strip4": lambda: wl_driver_strip(4),  # mirrored abutment, as in the array
}


@pytest.mark.parametrize("name", sorted(LEAVES))
def test_leaf_signoff(name, tmp_path):
    cell = LEAVES[name]()
    r = check_leaf(cell, tmp_path)
    assert r.magic == {}, r.magic
    assert r.klayout == {}, r.klayout
    assert r.lvs.match and r.lvs.unique, r.lvs.report_tail[-2000:]


def test_wl_driver_is_row_pitched():
    from engram.gen.array import ROW_H

    c = wl_driver()
    x0, _, x1, _ = c.bbox()
    assert (x0, x1) == (0.0, ROW_H)
    assert set(c.ports) == {"a", "b", "wl", "vdd", "gnd"}
