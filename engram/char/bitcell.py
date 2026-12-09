"""Bitcell characterisation with ngspice and the SKY130 SRAM device models (M1).

Device sizes are the foundry cell's (sky130_fd_bd_sram__sram_sp_cell_opt1 netlist):
pass nfet W/L 0.14/0.15, pull-down "latch" nfet 0.21/0.15, pull-up pfet 0.14/0.15 (um).
All numbers are simulated, not measured (CLAUDE.md).

Metrics
  hold / read SNM  Seevinck butterfly: each half-cell's transfer curve is swept open-loop;
                   the SNM is the side of the largest square inside the smaller lobe.
                   Hold: WL = 0, read: WL = VDD; bit lines precharged to VDD.
  write margin     WL = VDD, BR = VDD, cell holding Q = 1; BL is swept down from VDD and
                   the margin is the BL voltage at which Q falls through VDD/2 (higher is
                   an easier write).
  read current     WL = BL = VDD with Q = 0 and QB held at VDD: current out of BL.
Monte Carlo uses the PDK's local-mismatch models (corner tt_mm etc.), one seed per sample.
"""

from __future__ import annotations

import math
import os
import statistics
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from engram.verify.env import find_env

W_PASS, W_PD, W_PU, L = 0.14, 0.21, 0.14, 0.15
NP, NL, PL = ("sky130_fd_pr__special_nfet_pass", "sky130_fd_pr__special_nfet_latch",
              "sky130_fd_pr__special_pfet_latch")


@dataclass
class BitcellResult:
    corner: str
    temp: float
    vdd: float
    seed: int | None
    hold_snm: float
    read_snm: float
    write_margin: float
    read_current_ua: float


def _half(tag: str, inp: str, out: str, wl: str, bl: str) -> str:
    """Half cell: inverter (pull-up, pull-down) driving `out` from `inp`, plus the
    access device from `out` to bit line `bl`."""
    return (f"Xpu{tag} {out} {inp} vdd vdd {PL} w={W_PU} l={L}\n"
            f"Xpd{tag} {out} {inp} 0 0 {NL} w={W_PD} l={L}\n"
            f"Xpg{tag} {bl} {wl} {out} 0 {NP} w={W_PASS} l={L}\n")


def netlist(corner: str, vdd: float, temp: float, seed: int | None, out: Path) -> str:
    lib = find_env().pdk / "libs.tech/ngspice/sky130.lib.spice"
    seed_opt = f" seed={seed}" if seed is not None else ""
    step = vdd / 360
    return f"""* Engram bitcell characterisation
.lib "{lib}" {corner}
.option scale=1e-6{seed_opt}
.temp {temp}
Vdd vdd 0 {vdd}
Vwl1 wlon 0 {vdd}
Vwl0 wloff 0 0
Vbl blp 0 {vdd}
Vin vin 0 0
* butterfly halves: A maps Q -> QB, B maps QB -> Q (hold and read copies)
{_half("ha", "vin", "qbh", "wloff", "blp")}{_half("hb", "vin", "qh", "wloff", "blp")}\
{_half("ra", "vin", "qbr", "wlon", "blp")}{_half("rb", "vin", "qr", "wlon", "blp")}\
* write: full cell, BR at VDD, BL swept down
{_half("wl", "wqb", "wq", "wlon", "blw")}{_half("wr", "wq", "wqb", "wlon", "blp")}\
Vblw blw 0 {vdd}
.nodeset v(wq)={vdd} v(wqb)=0
* read current: Q side with QB forced high
{_half("ic", "qbhi", "qic", "wlon", "blic")}\
Vqbhi qbhi 0 {vdd}
Vblic blic 0 {vdd}
.control
set wr_singlescale
set wr_vecnames
dc Vin 0 {vdd} {step}
wrdata {out}.bfly v(qbh) v(qh) v(qbr) v(qr)
dc Vblw {vdd} 0 {-step}
wrdata {out}.write v(wq)
op
print i(Vblic)
.endc
.end
"""


def _snm(x: np.ndarray, fa: np.ndarray, gb: np.ndarray) -> float:
    """Seevinck SNM of curves y = fa(x) and x = gb(y) (both sampled on the sweep x)."""
    s2 = math.sqrt(2.0)
    # rotate by 45 degrees: u along the anti-diagonal (both curves are single-valued in u),
    # v along the diagonal; the largest square in a lobe has its diagonal along v
    ua, va = (x - fa) / s2, (x + fa) / s2  # curve A: points (x, fa)
    ub, vb = (gb - x) / s2, (gb + x) / s2  # curve B: points (gb, x)
    ia, ib = np.argsort(ua), np.argsort(ub)
    u = np.linspace(max(ua.min(), ub.min()), min(ua.max(), ub.max()), 2000)
    d = np.interp(u, ua[ia], va[ia]) - np.interp(u, ub[ib], vb[ib])
    lobe1, lobe2 = d.max(), -d.min()
    if lobe1 <= 1e-9 or lobe2 <= 1e-9:
        return 0.0  # monostable: no second lobe
    return float(min(lobe1, lobe2) / s2)


def simulate(corner: str = "tt", vdd: float = 1.8, temp: float = 27.0,
             seed: int | None = None, timeout: int = 120) -> BitcellResult:
    with tempfile.TemporaryDirectory(prefix="engram_bc_") as d:
        base = Path(d) / "bc"
        (Path(d) / "bc.sp").write_text(netlist(corner, vdd, temp, seed, base))
        p = subprocess.run(["ngspice", "-b", "bc.sp"], cwd=d, capture_output=True, text=True,
                           timeout=timeout)
        try:
            b = np.loadtxt(f"{base}.bfly", skiprows=1)
            w = np.loadtxt(f"{base}.write", skiprows=1)
        except OSError as e:
            raise RuntimeError(f"ngspice failed:\n{p.stdout[-2000:]}{p.stderr[-2000:]}") from e
        iread = next(float(ln.split("=")[1]) for ln in p.stdout.splitlines()
                     if ln.strip().lower().startswith("i(vblic)"))
    x = b[:, 0]
    hold = _snm(x, b[:, 1], b[:, 2])
    read = _snm(x, b[:, 3], b[:, 4])
    blw, wq = w[:, 0], w[:, 1]  # blw descending
    flipped = np.nonzero(wq < vdd / 2)[0]
    wm = float(blw[flipped[0]]) if len(flipped) else 0.0
    return BitcellResult(corner, temp, vdd, seed, hold, read, wm, -iread * 1e6)


def monte_carlo(n: int, corner: str = "tt_mm", vdd: float = 1.8, temp: float = 27.0,
                seed0: int = 1, jobs: int | None = None) -> dict:
    """n mismatch samples (seeds seed0 .. seed0 + n - 1, so results are reproducible).
    Returns the samples and mean / sigma / mean - 3 sigma per metric."""
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=jobs or os.cpu_count() or 1) as ex:
        samples = list(ex.map(lambda i: simulate(corner, vdd, temp, seed0 + i), range(n)))
    out: dict = {"corner": corner, "vdd": vdd, "temp": temp, "n": n,
                 "samples": [asdict(s) for s in samples]}
    for k in ("hold_snm", "read_snm", "write_margin", "read_current_ua"):
        v = [getattr(s, k) for s in samples]
        mu, sd = statistics.fmean(v), statistics.stdev(v) if n > 1 else 0.0
        out[k] = {"mean": mu, "sigma": sd, "mean_minus_3sigma": mu - 3 * sd,
                  "min": min(v), "max": max(v)}
    return out
