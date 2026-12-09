"""M2: SPICE of the extracted leaves and of the row decoder.
Verify: pytest -q tests/leaf"""

import pytest

from engram.char import leaf as L
from engram.gen.predecode import predecoder, simulate, simulate_row_decoder, split_rows
from engram.layout.column import precharge
from engram.layout.senseamp import sense_amp
from engram.layout.wldriver import wl_driver
from engram.layout.writedriver import write_driver

from .conftest import NEEDS_EDA, NEEDS_SPICE

pytestmark = [pytest.mark.eda, NEEDS_SPICE]


def test_split_rows():
    assert split_rows(16) == (2, 2)
    assert split_rows(128) == (4, 3)
    assert split_rows(256) == (4, 4)
    with pytest.raises(ValueError):
        split_rows(512)
    with pytest.raises(ValueError):
        split_rows(96)


@pytest.mark.parametrize("n,en", [(1, False), (2, True), (3, True), (4, True), (4, False)])
def test_predecoder_exhaustive(n, en):
    p = predecoder(n, en)
    for e, a, out in simulate(p):
        assert out == [int(bool(e) and j == a) for j in range(2**n)], (e, a, out)


@NEEDS_EDA
def test_row_decoder_16_rows(tmp_path):
    """Predecoders + 16 extracted wordline slices: exactly one wordline per address
    with en high, none with en low."""
    c = wl_driver()
    sub, ports = L.extract_c(c, tmp_path)
    for e, a, wl in simulate_row_decoder(16, sub, ports, c.name):
        assert wl == [int(bool(e) and j == a) for j in range(16)], (e, a, wl)


# Budgets at tt / 1.8 V / 25 C for a 128-row x 256-column bank (M3 sets the real
# self-timed budget; these catch regressions in the leaf sizing).
BUDGET_PS = {
    "wl": 450, "precharge": 450, "write": 800, "sense": 600,
}


@NEEDS_EDA
def test_leaf_timing_tt(tmp_path):
    wl = {r.metric: r.value_ps for r in L.wl_driver_timing(wl_driver(), 256, "tt",
                                                           tmp_path / "wl")}
    assert max(wl["b->wl rise"], wl["b->wl fall"]) < BUDGET_PS["wl"], wl
    (pre,) = L.precharge_timing(precharge(), 128, "tt", tmp_path / "pre")
    assert pre.value_ps < BUDGET_PS["precharge"], pre
    (wr,) = L.write_driver_timing(write_driver(), 128, "tt", tmp_path / "wr")
    assert wr.value_ps < BUDGET_PS["write"], wr
    (sa,) = L.sense_amp_timing(sense_amp(), 0.1, "tt", tmp_path / "sa")
    assert sa.value_ps < BUDGET_PS["sense"], sa
    assert "settles to 1.80 V" in sa.load
