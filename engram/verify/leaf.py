"""Sign-off for one flat leaf cell: Magic drc(full), KLayout DRC and netgen LVS of the
Magic extraction against the cell's own transistor list (engram.layout.cell.Cell)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from engram.layout.cell import Cell

from .env import find_env
from .klayout import run_drc as klayout_drc
from .magic import _run_magic
from .magic import run_drc as magic_drc
from .netgen import LvsResult, run_lvs


@dataclass
class LeafCheck:
    magic: dict
    klayout: dict
    lvs: LvsResult

    @property
    def ok(self) -> bool:
        return not self.magic and not self.klayout and self.lvs.match and self.lvs.unique


def extract(gds: Path, top: str, out: Path, timeout: int = 600) -> Path:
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
    log = _run_magic(script, find_env(), gds.parent, timeout)
    if not out.exists():
        raise RuntimeError(f"extraction failed:\n{log[-2000:]}")
    return out


def check_leaf(cell: Cell, work: str | Path, waive: tuple[str, ...] = ()) -> LeafCheck:
    """waive: Magic/KLayout rule substrings to ignore, e.g. the latch-up tap-distance rules
    for a cell that relies on taps in its neighbours. Waivers are listed by the caller."""
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    gds = cell.write_gds(work / f"{cell.name}.gds")
    m = magic_drc(gds, cell.name, "drc(full)")
    mag = {r: n for r, n in m.by_rule.items() if not any(w in r for w in waive)}
    k = klayout_drc(gds, cell.name, work / f"{cell.name}.lyrdb")
    kl = {r: n for r, n in k.categories.items() if not any(w in r for w in waive)}
    lay = extract(gds, cell.name, work / f"{cell.name}.ext.spice")
    sch = work / f"{cell.name}.sch.spice"
    sch.write_text(cell.spice())
    lvs = run_lvs(lay, cell.name, sch, cell.name)
    return LeafCheck(mag, kl, lvs)
