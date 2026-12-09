"""Row predecoders from sky130_fd_sc_hd standard cells (M2 logic, M4 placement).

The row address is split into two groups (split_rows); each group is fully decoded by a
predecoder into one-hot lines, and each array row's wordline slice (engram.layout.wldriver)
ANDs one line from each group. The wordline enable is folded into group 0 only: with
en low every group-0 line is low, so every wordline is low, at the cost of one extra AND
input on 2**n0 gates instead of one per row.

Cells: one inverter per address bit for the complements, then one AND gate per output
(and2/and3/and4 at drive 2, chosen by input count). A group of 4 bits with enable needs
five inputs; it is built as and4 of the address followed by and2 with en.

The physical predecoder is a standard-cell block placed and routed with the control
logic in M4; M2 verifies the logic exhaustively in ngspice with the foundry cell netlists
(tests/test_predecode.py)."""

from __future__ import annotations

import math
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from engram.verify.env import find_env

LIB = "sky130_fd_sc_hd"
AND = {2: "and2_2", 3: "and3_2", 4: "and4_2"}
PINS = "ABCD"


def split_rows(rows: int) -> tuple[int, int]:
    """Address bits per predecoder group for a power-of-two row count (NAND2 final
    stage, groups of at most 4 bits: up to 256 rows per bank)."""
    k = int(math.log2(rows))
    if 2**k != rows or not 2 <= k <= 8:
        raise ValueError(f"rows must be a power of two from 4 to 256, got {rows}")
    return (k + 1) // 2, k // 2


@dataclass
class Gate:
    cell: str
    name: str
    conns: dict[str, str]


@dataclass
class Predecoder:
    n: int
    en: bool
    name: str
    gates: list[Gate] = field(default_factory=list)

    @property
    def inputs(self) -> list[str]:
        return [f"a{i}" for i in range(self.n)] + (["en"] if self.en else [])

    @property
    def outputs(self) -> list[str]:
        return [f"p{j}" for j in range(2**self.n)]

    def verilog(self) -> str:
        ports = self.inputs + self.outputs
        lines = [f"module {self.name} ({', '.join(ports)});"]
        lines += [f"  input {p};" for p in self.inputs]
        lines += [f"  output {p};" for p in self.outputs]
        nets = sorted({n for g in self.gates for n in g.conns.values()} - set(ports))
        lines += [f"  wire {n};" for n in nets]
        for g in self.gates:
            pins = ", ".join(f".{k}({v})" for k, v in g.conns.items())
            lines.append(f"  {LIB}__{g.cell} {g.name} ({pins});")
        lines.append("endmodule")
        return "\n".join(lines) + "\n"

    def spice(self) -> str:
        ports = self.inputs + self.outputs + ["vdd", "gnd"]
        lines = [f".subckt {self.name} " + " ".join(ports)]
        for g in self.gates:
            out = "Y" if g.cell.startswith("inv") else "X"
            ins = [g.conns[p] for p in PINS if p in g.conns]
            lines.append(f"X{g.name} " + " ".join(ins) + f" gnd gnd vdd vdd {g.conns[out]} "
                         f"{LIB}__{g.cell}")
        lines.append(".ends")
        return "\n".join(lines) + "\n"


def predecoder(n: int, en: bool = False, name: str | None = None) -> Predecoder:
    if not 1 <= n <= 4:
        raise ValueError("predecoder groups are 1 to 4 bits")
    p = Predecoder(n, en, name or f"engram_predec{n}{'_en' if en else ''}")
    for i in range(n):
        p.gates.append(Gate("inv_2", f"inv{i}", {"A": f"a{i}", "Y": f"a{i}_b"}))
    for j in range(2**n):
        lits = [f"a{i}" if (j >> i) & 1 else f"a{i}_b" for i in range(n)]
        if en and n < 4:
            lits.append("en")
        if len(lits) == 1:  # n = 1 without enable: buffer the literal through an and2
            lits = lits * 2
        conns = {PINS[k]: v for k, v in enumerate(lits)}
        if en and n == 4:
            conns["X"] = f"m{j}"
            p.gates.append(Gate(AND[4], f"and{j}", conns))
            p.gates.append(Gate(AND[2], f"en{j}", {"A": f"m{j}", "B": "en", "X": f"p{j}"}))
        else:
            conns["X"] = f"p{j}"
            p.gates.append(Gate(AND[len(lits)], f"and{j}", conns))
    return p


def simulate(p: Predecoder, corner: str = "tt", vdd: float = 1.8, period: float = 2e-9,
             c_load: float = 30e-15) -> list[tuple[int, int, list[int]]]:
    """Exhaustive transient: every (en, address) combination held for `period`, outputs
    loaded with c_load. Returns (en, addr, [output bits sampled at 90% of the window])."""
    env = find_env()
    lib = env.pdk / "libs.tech/ngspice/sky130.lib.spice"
    cells = env.pdk / f"libs.ref/{LIB}/spice/{LIB}.spice"
    combos = [(e, a) for e in ((0, 1) if p.en else (1,)) for a in range(2**p.n)]
    src = []
    for name in p.inputs:
        pts = []
        for w, (e, a) in enumerate(combos):
            bit = e if name == "en" else (a >> int(name[1:])) & 1
            t = w * period
            pts += [f"{t + (50e-12 if w else 0):.4e} {bit * vdd}",
                    f"{t + period:.4e} {bit * vdd}"]
        src.append(f"V{name} {name} 0 PWL({' '.join(pts)})")
    outs = " ".join(p.outputs)
    meas = [f".meas tran o{j}_{w} FIND v({o}) AT={(w + 0.9) * period:.4e}"
            for w in range(len(combos)) for j, o in enumerate(p.outputs)]
    deck = "\n".join([
        "* predecoder function", f'.lib "{lib}" {corner}', f'.include "{cells}"',
        ".option scale=1e-6", f"Vdd vdd 0 {vdd}", p.spice(), *src,
        f"X0 {' '.join(p.inputs)} {outs} vdd 0 {p.name}",
        *[f"C{o} {o} 0 {c_load}" for o in p.outputs],
        f".tran 10p {len(combos) * period:.4e}", *meas, ".end", ""])
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "tb.spice"
        f.write_text(deck)
        r = subprocess.run([str(env.ngspice), "-b", str(f)], capture_output=True, text=True,
                           timeout=900)
    vals = {m.group(1): float(m.group(2)) for m in
            re.finditer(r"^\s*(o\d+_\d+)\s*=\s*([-+0-9.eE]+)", r.stdout, re.M)}
    if len(vals) != len(meas):
        raise RuntimeError(r.stdout[-2000:] + r.stderr[-2000:])
    return [(e, a, [int(vals[f"o{j}_{w}"] > vdd / 2) for j in range(len(p.outputs))])
            for w, (e, a) in enumerate(combos)]


def simulate_row_decoder(rows: int, wl_subckt: str, wl_ports: list[str], wl_name: str,
                         cols: int = 16, corner: str = "tt", vdd: float = 1.8,
                         period: float = 3e-9) -> list[tuple[int, int, list[int]]]:
    """Whole row decoder: both predecoders (foundry cell netlists) feeding `rows` copies
    of the extracted wordline slice, each wordline loaded with `cols` cells. Every
    (en, address) pair is applied; returns sampled wordline bits like simulate()."""
    from engram.char.leaf import C_WL_WIRE, PASS

    env = find_env()
    lib = env.pdk / "libs.tech/ngspice/sky130.lib.spice"
    cells = env.pdk / f"libs.ref/{LIB}/spice/{LIB}.spice"
    n0, n1 = split_rows(rows)
    p0, p1 = predecoder(n0, True), predecoder(n1, False)
    k = n0 + n1
    combos = [(e, a) for e in (0, 1) for a in range(rows)]
    src = []
    for name in [f"a{i}" for i in range(k)] + ["en"]:
        pts = []
        for w, (e, a) in enumerate(combos):
            bit = e if name == "en" else (a >> int(name[1:])) & 1
            t = w * period
            pts += [f"{t + (50e-12 if w else 0):.4e} {bit * vdd}",
                    f"{t + period:.4e} {bit * vdd}"]
        src.append(f"V{name} {name} 0 PWL({' '.join(pts)})")
    g0 = " ".join([f"a{i}" for i in range(n0)] + ["en"] + [f"x{j}" for j in range(2**n0)])
    g1 = " ".join([f"a{n0 + i}" for i in range(n1)] + [f"y{j}" for j in range(2**n1)])
    body = [f"Xp0 {g0} vdd 0 {p0.name}", f"Xp1 {g1} vdd 0 {p1.name}"]
    for r in range(rows):
        conn = {"a": f"x{r % 2**n0}", "b": f"y{r >> n0}", "wl": f"wl{r}", "vdd": "vdd",
                "gnd": "0"}
        nodes = [conn.get(q, "0") for q in wl_ports]
        body.append(f"Xr{r} " + " ".join(nodes) + f" {wl_name}")
        body.append(f"Xg{r} vdd wl{r} 0 0 {PASS} w=0.14 l=0.15 mult={2 * cols}")
        body.append(f"Cw{r} wl{r} 0 {cols * C_WL_WIRE}")
    meas = [f".meas tran o{r}_{w} FIND v(wl{r}) AT={(w + 0.9) * period:.4e}"
            for w in range(len(combos)) for r in range(rows)]
    deck = "\n".join([
        "* row decoder function", f'.lib "{lib}" {corner}', f'.include "{cells}"',
        ".option scale=1e-6", f"Vdd vdd 0 {vdd}", p0.spice(), p1.spice(), wl_subckt,
        *src, *body, f".tran 10p {len(combos) * period:.4e}", *meas, ".end", ""])
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "tb.spice"
        f.write_text(deck)
        r = subprocess.run([str(env.ngspice), "-b", str(f)], capture_output=True, text=True,
                           timeout=1800)
    vals = {m.group(1): float(m.group(2)) for m in
            re.finditer(r"^\s*(o\d+_\d+)\s*=\s*([-+0-9.eE]+)", r.stdout, re.M)}
    if len(vals) != len(meas):
        raise RuntimeError(r.stdout[-2000:] + r.stderr[-2000:])
    return [(e, a, [int(vals[f"o{j}_{w}"] > vdd / 2) for j in range(rows)])
            for w, (e, a) in enumerate(combos)]
