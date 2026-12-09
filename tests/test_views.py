from pathlib import Path

import pytest

from engram.spec.tech import load_tech
from engram.verify.magic import parse_drc_log
from engram.verify.netgen import parse_lvs_report
from engram.views.lef import read_lef
from engram.views.liberty import read_liberty

FIX = Path(__file__).parent / "fixtures"


def test_lef_reader_and_track_check():
    m = read_lef(FIX / "mini.lef")
    assert (m.width, m.height) == (9.2, 6.8)
    assert {p.name for p in m.signal_pins()} == {"clk", "dout[0]"}
    assert m.pin_layers() == {"met4": 1, "met3": 1}
    assert m.obs_layers == {"met1", "met2"}
    # clk centre x=0.46 is a met4 track; dout[0] centre y=0.40 is not a met3 track (0.34+0.68k)
    assert m.on_track_fraction() == 0.5


def test_fakeram_pins_are_off_the_met3_grid():
    m = read_lef(FIX / "fakeram130_512x64.lef")
    assert m.pin_layers() == {"met3": 204}
    assert m.on_track_fraction() == 0.0  # 0.6 um pin pitch vs 0.68 um met3 tracks (ADR 0003)


def test_liberty_reader():
    s = read_liberty(FIX / "mini.lib")
    assert s.cell == "mini" and s.area == pytest.approx(62.56)
    assert (s.clk_to_q_min, s.clk_to_q_max) == (0.9, 1.5)
    assert s.time_unit == "1ns"


def test_drc_log_parser():
    r = parse_drc_log((FIX / "magic_drc.log").read_text(), "top", "drc(full)")
    assert r.total == 6 and r.magic_total == 6 and not r.clean
    assert r.by_rule["Metal1 width < 28 (met1.1)"] == 3


def test_lvs_parser():
    assert parse_lvs_report("...\nCircuits match uniquely.\n").unique
    bad = parse_lvs_report("Netlists do not match.\n")
    assert not bad.match
    # tail of netgen's real report on OpenRAM's 1 KB SKY130 macro (M0 results sec. 4)
    real = parse_lvs_report((FIX / "netgen_mismatch_tail.txt").read_text())
    assert not real.match


def test_tech_grid():
    t = load_tech()
    assert t.layer("met1") == (68, 20) and t.layer("areaid.core") == (81, 2)
    assert t.routing("met3").on_track(0.34 + 0.68 * 7)
    assert not t.routing("met3").on_track(0.6)
    assert t.on_grid(1.235) and not t.on_grid(1.2349)
