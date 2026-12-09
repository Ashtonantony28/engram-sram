"""EDA regression tests (need Magic + PDK + OpenRAM's SKY130 cell library)."""

import json
from importlib import resources
from pathlib import Path

import pytest

from engram.baselines.openram import OPENRAM_SRC
from engram.verify.env import find_env
from engram.verify.magic import DrcPolicy, run_drc

ENV = find_env()
GDS_LIB = OPENRAM_SRC / "technology/sky130/gds_lib"
pytestmark = [
    pytest.mark.eda,
    pytest.mark.skipif(not ENV.has_pdk() or ENV.magic is None or not GDS_LIB.exists(),
                       reason="Magic/PDK/OpenRAM cell library not installed"),
]
BITCELL = "sky130_fd_bd_sram__sram_sp_cell_opt1"


def test_standalone_foundry_bitcell_is_not_clean_in_drc_full():
    """ADR 0001: the foundry bitcell is only legal inside an array."""
    r = run_drc(GDS_LIB / f"{BITCELL}.gds", BITCELL, "drc(full)", DrcPolicy("full"))
    assert r.total > 0 and len(r.by_rule) >= 10


def test_policy_file_lists_the_flagship_bitcell():
    raw = json.loads(resources.files("engram.tech")
                     .joinpath("openram_sky130_drc_policy.json").read_text())
    assert BITCELL in raw["tech_cypress_cell"]["blackbox_cells"]
    assert Path(OPENRAM_SRC / "technology/sky130/maglef_lib" / f"{BITCELL}.mag").exists()
