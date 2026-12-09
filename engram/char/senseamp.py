"""Sense-amplifier offset Monte Carlo (M2) for Engram's latch sense amplifier.

Topology: cross-coupled latch (PMOS loads, NMOS pair on an EN footer) with PMOS isolation
devices from the bit lines and an output inverter, plus a dummy inverter on the other latch
node. Without the dummy the output inverter's gate load makes the latch lopsided: a
systematic offset of 50-200 mV in this analysis (OpenRAM's SKY130 sense amplifier has the
same one-sided load). It is the standard voltage-latch sense
amplifier, also used by OpenRAM's SKY130 cell; sizes here are Engram's (chosen from this
analysis). All numbers are simulated with the PDK's mismatch models, not measured.

Method: K copies of the amplifier in one netlist, each with independent local mismatch
(PDK "*_mm" corners draw per instance). BL sits at VDD and BR at VDD - dV; EN rises and the
latch resolves. dV is stepped over a grid and each copy's input-referred offset is the dV
at which its decision flips. Parsing the models once and sweeping dV with `alter` keeps
the mismatch draw fixed across the sweep.
"""

from __future__ import annotations

import statistics
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from engram.verify.env import find_env

NF, PF = "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8"


@dataclass
class SenseAmpSizes:
    w_pair: float = 1.3     # NMOS latch pair (4x the textbook area: offset sigma 29 -> 11.5 mV)
    w_load: float = 1.3     # PMOS latch loads
    w_foot: float = 1.3     # EN footer
    w_iso: float = 1.3      # PMOS isolation
    l_pair: float = 0.3
    w_inv_n: float = 0.65
    w_inv_p: float = 1.26


def sa_subckt(s: SenseAmpSizes, name: str = "engram_sa") -> str:
    return f""".subckt {name} bl br dout en vdd gnd
Xfoot tail en gnd gnd {NF} w={s.w_foot} l=0.15
Xn1 dint dint_b tail gnd {NF} w={s.w_pair} l={s.l_pair}
Xn2 dint_b dint tail gnd {NF} w={s.w_pair} l={s.l_pair}
Xp1 dint dint_b vdd vdd {PF} w={s.w_load} l=0.15
Xp2 dint_b dint vdd vdd {PF} w={s.w_load} l=0.15
Xi1 bl en dint vdd {PF} w={s.w_iso} l=0.15
Xi2 br en dint_b vdd {PF} w={s.w_iso} l=0.15
Xo1 dout dint_b vdd vdd {PF} w={s.w_inv_p} l=0.15
Xo2 dout dint_b gnd gnd {NF} w={s.w_inv_n} l=0.15
Xd1 dum dint vdd vdd {PF} w={s.w_inv_p} l=0.15
Xd2 dum dint gnd gnd {NF} w={s.w_inv_n} l=0.15
.ends
"""


def offset_mc(k: int = 200, sizes: SenseAmpSizes | None = None, corner: str = "tt_mm",
              vdd: float = 1.8, temp: float = 27.0, seed: int = 1, dv_max: float = 0.08,
              dv_step: float = 0.002, c_bl: float = 20e-15) -> dict:
    """Offsets (V) of k sense-amplifier instances; positive = needs BL above BR."""
    s = sizes or SenseAmpSizes()
    lib = find_env().pdk / "libs.tech/ngspice/sky130.lib.spice"
    grid = np.round(np.arange(-dv_max, dv_max + dv_step / 2, dv_step), 6)
    lines = [f"* sense amp offset MC\n.lib \"{lib}\" {corner}",
             f".option scale=1e-6 seed={seed}", f".temp {temp}", sa_subckt(s),
             f"Vdd vdd 0 {vdd}", f"Ven en 0 pwl(0 0 0.2n 0 0.25n {vdd})",
             f"Vbl bl 0 {vdd}", f"Vbr br 0 {vdd - grid[0]}"]
    for i in range(k):
        lines.append(f"Xsa{i} blr{i} brr{i} d{i} en vdd 0 engram_sa")
        # bit-line capacitance behind a small resistance, so the inputs are realistic
        lines.append(f"Rbl{i} bl blr{i} 100\nCbl{i} blr{i} 0 {c_bl}")
        lines.append(f"Rbr{i} br brr{i} 100\nCbr{i} brr{i} 0 {c_bl}")
    outs = " ".join(f"v(d{i})" for i in range(k))
    ctrl = [".control", "set wr_singlescale", "set wr_vecnames", "let j = 0"]
    for j, dv in enumerate(grid):
        ctrl += [f"alter Vbr dc = {vdd - dv:.6f}", "tran 10p 1.2n",
                 f"wrdata out{j}.txt {outs}", "destroy all"]
    ctrl += [".endc", ".end"]
    with tempfile.TemporaryDirectory(prefix="engram_sa_") as d:
        Path(d, "sa.sp").write_text("\n".join(lines + ctrl) + "\n")
        p = subprocess.run(["ngspice", "-b", "sa.sp"], cwd=d, capture_output=True,
                           text=True, timeout=3600)
        dec = []
        for j in range(len(grid)):
            f = Path(d, f"out{j}.txt")
            if not f.exists():
                raise RuntimeError(p.stdout[-2000:] + p.stderr[-2000:])
            last = np.loadtxt(f, skiprows=1)[-1, 1:]
            dec.append(last > vdd / 2)  # True: read BL > BR
    dec = np.array(dec)  # [grid, k]
    offsets, bad = [], 0
    for i in range(k):
        col = dec[:, i]
        flips = np.nonzero(col[1:] != col[:-1])[0]
        if len(flips) != 1 or col[0] or not col[-1]:
            bad += 1  # non-monotonic or outside the grid
            continue
        f = flips[0]
        offsets.append(float((grid[f] + grid[f + 1]) / 2))
    mu = statistics.fmean(offsets)
    sd = statistics.stdev(offsets)
    return {"corner": corner, "vdd": vdd, "temp": temp, "k": k, "unresolved": bad,
            "mean_mv": mu * 1e3, "sigma_mv": sd * 1e3, "abs_3sigma_mv": (abs(mu) + 3 * sd) * 1e3,
            "offsets_mv": [o * 1e3 for o in offsets], "sizes": s.__dict__}
