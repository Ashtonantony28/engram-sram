"""Schematic (LVS reference) netlist for a planned bitcell array.

Nets: core column c has bit lines bl_c / br_c and core row r has word line wl_r. The
replica column (left) uses rbl / rbr and the dummy row (bottom) uses the word line dwl.
The dummy-row cells ("noblcon") lack their own half of the shared bit-line contact
but share the diffusion of the core row above, so they still sit on the bit lines.
Supplies are vdd / gnd. The n-well (vpb) and p-substrate (vnb) are separate ports: the
array has no well or substrate taps of its own, and the macro ties them (M2).
Cell port orders come from the foundry cell netlists (OpenRAM's sky130 sp_lib).

The per-cell netlists used for LVS are copied from that sp_lib with one edit (see
lvs_cell_library): the obsolete model name special_pfet_pass is written as
special_pfet_latch, the name the current sky130A Magic tech file extracts (the netgen setup
keeps the old name only "for backwards compatibility"). Devices whose source and drain are
the same net carry no current (two gate-overlap structures per bitcell, one per column
end, one more tied-off device per replica cell); both sides drop them with
engram.verify.netgen.strip_shorted_devices, and the layout count is checked against
expected_shorted_devices so that a real short cannot hide there."""

from __future__ import annotations

import os
from pathlib import Path

from ..verify.netgen import strip_shorted_devices
from .array import ArrayPlan, P

SP_LIB = Path(os.environ.get("ENGRAM_CELL_SPICE",
                             Path.home() / "eda/openram/technology/sky130/sp_lib"))


def _bit(g: int) -> tuple[str, str]:
    return ("rbl", "rbr") if g == 0 else (f"bl_{g - 1}", f"br_{g - 1}")


def _wl(h: int) -> str:
    return "dwl" if h == 0 else f"wl_{h - 1}"


def array_ports(plan: ArrayPlan) -> list[str]:
    cols = ["rbl", "rbr"] + [n for c in range(plan.cols) for n in (f"bl_{c}", f"br_{c}")]
    return cols + ["dwl"] + [f"wl_{r}" for r in range(plan.rows)] + ["vdd", "gnd", "vpb", "vnb"]


def _conns(kind: str, g: int, h: int) -> list[str]:
    if "sp_cell" in kind:  # BL BR VGND VPWR VPB VNB WL
        bl, br = _bit(g)
        return [bl, br, "gnd", "vdd", "vpb", "vnb", _wl(h)]
    if kind.startswith("sram_sp_colend") and "cent" not in kind:  # bl br vdd gnd vpb vnb gate
        bl, br = _bit(g)
        return [bl, br, "vdd", "gnd", "vpb", "vnb", "gnd"]
    if "rowend" in kind:  # VPWR WL
        return ["vdd", _wl(h)]
    if kind.endswith("_p_cent"):  # VGND VPB VNB
        return ["gnd", "vpb", "vnb"]
    if "cent" in kind or "corner" in kind:  # VPWR VPB VNB
        return ["vdd", "vpb", "vnb"]
    if "wlstrap" in kind:
        return ["gnd"] if kind.endswith("_p") else ["vdd"]
    raise ValueError(kind)


def array_netlist(plan: ArrayPlan, top: str, cell_lib: Path) -> str:
    """SPICE text for the array, including the cell library files it needs."""
    kinds = sorted({p.cell for p in plan.placements})
    lines = [f"* Engram array {plan.rows}x{plan.cols} (schematic for LVS)"]
    lines += [f".include {cell_lib / (k + '.sp')}" for k in kinds]
    lines.append(f".subckt {top} " + " ".join(array_ports(plan)))
    for i, p in enumerate(plan.placements):
        lines.append(f"X{i} " + " ".join(_conns(p.cell.removeprefix(P), p.g, p.h)) + f" {p.cell}")
    lines.append(".ends")
    return "\n".join(lines) + "\n"


def lvs_cell_library(kinds: set[str], out: Path, sp_lib: Path = SP_LIB) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    for k in sorted(kinds):
        text = (sp_lib / f"{k}.sp").read_text()
        text = text.replace("special_pfet_pass", "special_pfet_latch")
        text, _ = strip_shorted_devices(text)  # e.g. the replica cell's VPWR-Q-VPWR device
        (out / f"{k}.sp").write_text(text)
    return out


def expected_shorted_devices(plan: ArrayPlan) -> int:
    n = 0
    for p in plan.placements:
        k = p.cell.removeprefix(P)
        if "sp_cell" in k:
            n += 3 if "replica" in k else 2
        elif k.startswith("sram_sp_colend") and "cent" not in k:
            n += 1
    return n
