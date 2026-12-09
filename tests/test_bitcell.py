"""M1 bitcell characterisation. Verify: pytest -q tests/test_bitcell.py (-m eda for ngspice)."""

import shutil

import numpy as np
import pytest

from engram.char.bitcell import _snm
from engram.verify.env import find_env

VDD = 1.8
X = np.linspace(0, VDD, 1801)


def test_snm_ideal_step_inverters_is_half_vdd():
    step = np.where(X < VDD / 2, VDD, 0.0)
    assert _snm(X, step, step) == pytest.approx(VDD / 2, abs=0.01)


def test_snm_linear_inverter_has_no_second_lobe():
    line = VDD - X
    assert _snm(X, line, line) == 0.0


def test_snm_piecewise_inverter_matches_hand_value():
    # gain -4 around VDD/2: output = clip(VDD/2 - 4 (x - VDD/2)). A direct search over
    # squares inside the lobe {x >= f(y), y <= f(x)} gives side 0.675 V.
    f = np.clip(VDD / 2 - 4 * (X - VDD / 2), 0, VDD)
    assert _snm(X, f, f) == pytest.approx(0.675, abs=0.005)


@pytest.mark.eda
@pytest.mark.skipif(shutil.which("ngspice") is None
                    or not (find_env().pdk / "libs.ref/sky130_fd_pr").is_dir(),
                    reason="ngspice / sky130_fd_pr models not installed")
def test_tt_bitcell_is_sane():
    from engram.char.bitcell import simulate

    r = simulate("tt")
    assert 0.1 < r.read_snm < r.hold_snm < VDD / 2
    assert 0.2 < r.write_margin < VDD
    assert 10 < r.read_current_ua < 200
