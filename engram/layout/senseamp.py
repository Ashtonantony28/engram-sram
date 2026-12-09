"""Engram's latch sense amplifier layout (sizes from engram.char.senseamp, M2)."""

from __future__ import annotations

from engram.char.senseamp import SenseAmpSizes

from .cell import Cell
from .rowcell import Dev, rowcell


def sense_amp(width: float = 10.0, s: SenseAmpSizes | None = None,
              name: str = "engram_sense_amp") -> Cell:
    s = s or SenseAmpSizes()
    n_row = [
        Dev("n", s.w_foot / 2, nf=2, sd=["gnd", "tail", "gnd"], g="en"),
        Dev("n", s.w_pair, l=s.l_pair, nf=2, sd=["dint_b", "tail", "dint"],
            g=["dint", "dint_b"]),
        Dev("n", s.w_inv_n, sd=["gnd", "dout"], g="dint_b"),
        Dev("n", s.w_inv_n, sd=["gnd", "dum"], g="dint"),
    ]
    p_row = [
        Dev("p", s.w_iso, sd=["bl", "dint"], g="en"),
        Dev("p", s.w_load, sd=["dint", "vdd"], g="dint_b"),
        Dev("p", s.w_load, sd=["vdd", "dint_b"], g="dint"),
        Dev("p", s.w_iso, sd=["dint_b", "br"], g="en"),
        Dev("p", s.w_inv_p, sd=["vdd", "dout"], g="dint_b"),
        Dev("p", s.w_inv_p, sd=["vdd", "dum"], g="dint"),
    ]
    return rowcell(name, [n_row, p_row], width, ["bl", "br", "dout", "en", "vdd", "gnd"])
