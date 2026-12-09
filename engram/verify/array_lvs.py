"""Array LVS: generated layout vs generated schematic (M1).

Steps: write the array GDS with top-level net labels, flatten it in gdstk (half-cuts at
cell boundaries must merge before Magic turns cut layers into contacts), extract with
Magic, drop the drain = source devices from both sides (counted against the expected
number), and compare with netgen. Verify: pytest -q -m eda tests/test_array_lvs.py"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from engram.gen.array import ArrayPlan
from engram.gen.gds import flatten_for_lvs, write_array_gds
from engram.gen.netlist import array_netlist, expected_shorted_devices, lvs_cell_library

from .env import Env, find_env
from .magic import _run_magic
from .netgen import LvsResult, run_lvs, strip_shorted_devices


@dataclass
class ArrayLvs:
    lvs: LvsResult
    devices: int  # active devices compared (after dropping drain = source devices)
    shorted: int
    shorted_expected: int

    @property
    def ok(self) -> bool:
        return self.lvs.match and self.lvs.unique and self.shorted == self.shorted_expected


def _extract(gds: Path, top: str, out: Path, env: Env, timeout: int) -> Path:
    script = f"""drc off
gds read {gds}
load {top}
select top cell
extract no capacitance
extract no coupling
extract no resistance
extract all
ext2spice lvs
ext2spice -o {out}
quit -noprompt
"""
    log = _run_magic(script, env, gds.parent, timeout)
    if not out.exists():
        raise RuntimeError(f"extraction failed:\n{log[-2000:]}")
    return out


def array_lvs(plan: ArrayPlan, work: str | Path, env: Env | None = None,
              timeout: int = 7200) -> ArrayLvs:
    env = env or find_env()
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    gds = work / "array.gds"
    top = write_array_gds(plan, gds)
    flat = flatten_for_lvs(gds, top, work / "array_flat.gds")
    lay = _extract(work / "array_flat.gds", flat, work / "layout.spice", env, timeout)
    text, n = strip_shorted_devices(lay.read_text())
    (work / "layout_active.spice").write_text(text)
    devices = sum(1 for ln in text.splitlines() if ln.startswith(("X", "x")))
    lib = lvs_cell_library({p.cell for p in plan.placements}, work / "cells")
    (work / "schematic.spice").write_text(array_netlist(plan, top, lib))
    res = run_lvs(work / "layout_active.spice", flat, work / "schematic.spice", top, env,
                  timeout)
    (work / "lvs_tail.txt").write_text(res.report_tail)
    return ArrayLvs(res, devices, n, expected_shorted_devices(plan))
