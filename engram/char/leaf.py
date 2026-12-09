"""Per-leaf SPICE timing on extracted layout (M2).

Each periphery leaf is extracted by Magic with parasitic capacitance (no resistance yet;
RC extraction of the assembled macro is M5) and simulated in ngspice against the load it
sees in a real column or row. Loads are built from the M1 array, not guessed:

  bit line, per row   one pass device (drain junction ad/pd from the extracted bitcell)
                      + C_BL_WIRE of wire capacitance
  word line, per col  two pass-device gates + C_WL_WIRE of wire capacitance

C_BL_WIRE and C_WL_WIRE come from Magic extraction of a 33 x 17 Engram array with
capacitance (scripts/leaf_report.py prints how): bl 19.84 fF over 34 cells, wl 36.0 fF
over 36 pass gates. All results are simulated on extracted layout (CLAUDE.md: modelled,
not measured) and name their corner, supply and temperature.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from engram.layout.cell import Cell
from engram.verify.env import find_env
from engram.verify.magic import _run_magic

C_BL_WIRE = 0.58e-15   # F per row on one bit line (19.84 fF / 34 cells)
C_WL_WIRE = 2.0e-15    # F per column on a word line (36.0 fF / 18 cells)
PASS = "sky130_fd_pr__special_nfet_pass"
AD_BL, PD_BL = 0.0168, 0.38  # extracted bitcell pass-device drain on the bit line (um)

CORNERS = {  # name: (model corner, vdd, temp)
    "tt": ("tt", 1.8, 25.0),
    "ss": ("ss", 1.6, 100.0),
    "ff": ("ff", 1.95, -40.0),
}


@dataclass
class LeafTiming:
    cell: str
    metric: str
    corner: str
    vdd: float
    temp: float
    load: str
    value_ps: float

    def as_dict(self) -> dict:
        return asdict(self)


def extract_c(cell: Cell, work: Path) -> tuple[str, list[str]]:
    """Magic extraction with capacitance; returns (subckt text, port order)."""
    work.mkdir(parents=True, exist_ok=True)
    gds = cell.write_gds(work / f"{cell.name}.gds")
    out = work / f"{cell.name}.rc.spice"
    script = f"""drc off
gds read {gds}
load {cell.name}
select top cell
extract all
ext2spice cthresh 0
ext2spice subcircuit top on
ext2spice -o {out}
quit -noprompt
"""
    log = _run_magic(script, find_env(), work, 600)
    if not out.exists():
        raise RuntimeError(f"extraction failed:\n{log[-2000:]}")
    text = re.sub(r"\s+\*\*FLOATING", "", out.read_text(), flags=re.I)
    m = re.search(rf"^\.subckt {re.escape(cell.name)} (.*)$", text, re.M)
    if not m:
        raise RuntimeError("no subckt in extraction")
    return text, m.group(1).split()


def _inst(name: str, ports: list[str], conn: dict[str, str]) -> str:
    nodes = [conn.get(p, "0" if p.lower() in ("vsubs", "gnd", "vnb") else p) for p in ports]
    return f"X{name} " + " ".join(nodes) + f" {name}"


def _run(deck: str) -> dict[str, float]:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "tb.spice"
        p.write_text(deck)
        r = subprocess.run([str(find_env().ngspice), "-b", str(p)], capture_output=True,
                           text=True, timeout=600)
    out = r.stdout + r.stderr
    vals = {}
    for ln in out.splitlines():
        m = re.match(r"^\s*(\w+)\s*=\s*([-+0-9.eE]+)", ln)
        if m:
            vals[m.group(1).lower()] = float(m.group(2))
    if not vals:
        raise RuntimeError(f"ngspice produced no measurements:\n{out[-3000:]}")
    return vals


def _header(corner: str) -> tuple[str, float, float]:
    model, vdd, temp = CORNERS[corner]
    lib = find_env().pdk / "libs.tech/ngspice/sky130.lib.spice"
    return (f"* Engram leaf timing\n.lib \"{lib}\" {model}\n.option scale=1e-6\n"
            f".temp {temp}\nVdd vdd 0 {vdd}\n"), vdd, temp


def _bl_load(node: str, rows: int, tag: str) -> str:
    """`rows` unselected cells on a bit line: off pass devices (storage node held at 0,
    the worst case for leakage and the full junction) plus wire capacitance."""
    return (f"X{tag} {node} 0 0 0 {PASS} w=0.14 l=0.15 ad={AD_BL} pd={PD_BL} "
            f"as=0.02187 ps=0.53 mult={rows}\nC{tag} {node} 0 {rows * C_BL_WIRE}\n")


def wl_driver_timing(cell: Cell, cols: int = 256, corner: str = "tt",
                     work: Path | None = None) -> list[LeafTiming]:
    work = work or Path(tempfile.mkdtemp())
    sub, ports = extract_c(cell, work)
    hdr, vdd, temp = _header(corner)
    t0 = 1e-9
    deck = f"""{hdr}{sub}
Va a 0 {vdd}
Vb b 0 PULSE(0 {vdd} {t0} 50p 50p 2n 4n)
{_inst(cell.name, ports, {"a": "a", "b": "b", "wl": "wl", "vdd": "vdd", "gnd": "0"})}
* word-line load: {cols} cells = {2 * cols} pass gates (bit lines at VDD) + wire
Xg vdd wl qx 0 {PASS} w=0.14 l=0.15 mult={2 * cols}
Vqx qx 0 0
Cw wl 0 {cols * C_WL_WIRE}
.tran 2p 5n
.meas tran tr TRIG v(b) VAL={vdd / 2} RISE=1 TARG v(wl) VAL={vdd / 2} RISE=1
.meas tran tf TRIG v(b) VAL={vdd / 2} FALL=1 TARG v(wl) VAL={vdd / 2} FALL=1
.meas tran slew TRIG v(wl) VAL={0.1 * vdd} RISE=1 TARG v(wl) VAL={0.9 * vdd} RISE=1
.end
"""
    v = _run(deck)
    load = f"{cols} columns"
    return [LeafTiming(cell.name, m, corner, vdd, temp, load, v[k] * 1e12)
            for m, k in (("b->wl rise", "tr"), ("b->wl fall", "tf"), ("wl slew 10-90", "slew"))]


def precharge_timing(cell: Cell, rows: int = 128, corner: str = "tt",
                     work: Path | None = None) -> list[LeafTiming]:
    """Worst case after a write: one bit line at 0, the other at VDD; time from en_b
    falling to the low line reaching 90% VDD."""
    work = work or Path(tempfile.mkdtemp())
    sub, ports = extract_c(cell, work)
    hdr, vdd, temp = _header(corner)
    deck = f"""{hdr}{sub}
Ven en_b 0 PULSE({vdd} 0 1n 50p 50p 3n 6n)
{_inst(cell.name, ports, {"t0": "bl", "t1": "br", "en_b": "en_b", "vdd": "vdd"})}
{_bl_load("bl", rows, "lb")}{_bl_load("br", rows, "lr")}
.ic v(bl)=0 v(br)={vdd}
.tran 2p 4n uic
.meas tran tpre TRIG v(en_b) VAL={vdd / 2} FALL=1 TARG v(bl) VAL={0.9 * vdd} RISE=1
.meas tran teq TRIG v(en_b) VAL={vdd / 2} FALL=1 TARG v(br) VAL={0.95 * vdd} CROSS=LAST
.end
"""
    v = _run(deck)
    return [LeafTiming(cell.name, "en_b->bl 90% (from 0)", corner, vdd, temp,
                       f"{rows} rows", v["tpre"] * 1e12)]


def write_driver_timing(cell: Cell, rows: int = 128, corner: str = "tt",
                        work: Path | None = None) -> list[LeafTiming]:
    """Write 0: din = 0, both lines precharged; time from en rising to bl at 10% VDD."""
    work = work or Path(tempfile.mkdtemp())
    sub, ports = extract_c(cell, work)
    hdr, vdd, temp = _header(corner)
    deck = f"""{hdr}{sub}
Vdin din 0 0
Ven en 0 PULSE(0 {vdd} 1n 50p 50p 3n 6n)
{_inst(cell.name, ports, {"din": "din", "en": "en", "bl": "bl", "br": "br",
                          "vdd": "vdd", "gnd": "0"})}
{_bl_load("bl", rows, "lb")}{_bl_load("br", rows, "lr")}
.ic v(bl)={vdd} v(br)={vdd}
.tran 2p 4n uic
.meas tran tw TRIG v(en) VAL={vdd / 2} RISE=1 TARG v(bl) VAL={0.1 * vdd} FALL=1
.end
"""
    v = _run(deck)
    return [LeafTiming(cell.name, "en->bl 10% (write 0)", corner, vdd, temp,
                       f"{rows} rows", v["tw"] * 1e12)]


def sense_amp_timing(cell: Cell, dv: float = 0.1, corner: str = "tt",
                     work: Path | None = None) -> list[LeafTiming]:
    """br = VDD - dv, bl = VDD (dout = !dint_b rises); time from en to dout at VDD/2."""
    work = work or Path(tempfile.mkdtemp())
    sub, ports = extract_c(cell, work)
    hdr, vdd, temp = _header(corner)
    deck = f"""{hdr}{sub}
Vbl bl 0 {vdd}
Vbr br 0 {vdd - dv}
Ven en 0 PULSE(0 {vdd} 1n 50p 50p 2n 4n)
{_inst(cell.name, ports, {"bl": "bl", "br": "br", "dout": "dout", "en": "en",
                          "vdd": "vdd", "gnd": "0"})}
Cl dout 0 10f
.tran 2p 3n
.meas tran tsa TRIG v(en) VAL={vdd / 2} RISE=1 TARG v(dout) VAL={vdd / 2} RISE=1
.meas tran vfin FIND v(dout) AT=2.5n
.end
"""
    v = _run(deck)
    res = [LeafTiming(cell.name, f"en->dout (dV {dv * 1e3:.0f} mV)", corner, vdd, temp,
                      "10 fF", v["tsa"] * 1e12)]
    res[0].load += f", dout settles to {v['vfin']:.2f} V"
    return res
