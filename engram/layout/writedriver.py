"""Engram's write driver: per bit, pulls BL low to write 0 or BR low to write 1 while en
is high. Logic: din_b = !din; pull_bl = en & din_b; pull_br = en & din (NAND + INV each);
two NMOS pull-downs. The byte write mask is applied once per byte upstream (en =
we & wmask[byte]), not in every bit (cheaper than OpenRAM-style per-bit gating)."""

from __future__ import annotations

from .cell import Cell
from .rowcell import Dev, rowcell


def write_driver(width: float = 14.0, w_pd: float = 1.0, name: str = "engram_write_driver"
                 ) -> Cell:
    wn, wp = 0.42, 0.55
    n_row = [
        Dev("n", wn, sd=["gnd", "din_b"], g="din"),
        Dev("n", wn, sd=["xa", "gnd"], g="en"),
        Dev("n", wn, sd=["na", "xa"], g="din_b"),
        Dev("n", wn, sd=["xb", "gnd"], g="en"),
        Dev("n", wn, sd=["nb", "xb"], g="din"),
        Dev("n", wn, sd=["gnd", "pull_bl"], g="na"),
        Dev("n", wn, sd=["gnd", "pull_br"], g="nb"),
        Dev("n", w_pd, sd=["bl", "gnd"], g="pull_bl"),
        Dev("n", w_pd, sd=["br", "gnd"], g="pull_br"),
    ]
    p_row = [
        Dev("p", wp, sd=["vdd", "din_b"], g="din"),
        Dev("p", wp, sd=["na", "vdd"], g="en"),
        Dev("p", wp, sd=["vdd", "na"], g="din_b"),
        Dev("p", wp, sd=["nb", "vdd"], g="en"),
        Dev("p", wp, sd=["vdd", "nb"], g="din"),
        Dev("p", wp, sd=["vdd", "pull_bl"], g="na"),
        Dev("p", wp, sd=["vdd", "pull_br"], g="nb"),
    ]
    return rowcell(name, [n_row, p_row], width, ["din", "en", "bl", "br", "vdd", "gnd"])
