"""KLayout DRC wrapper around the open_pdks SKY130 deck (sky130A_mr.drc).

This deck is SRAM-aware: with ``sram_exclude`` on (the deck default) the rules that the
foundry SRAM cells deliberately break are replaced inside ``areaid.core`` by the SRAM core
rules. That is how the foundry cells are meant to be checked, and it is the array sign-off
used from M1 (ADR 0004). Magic's ``drc(full)`` has no core rule set and reports about a
million errors on any foundry-cell array, ours or OpenRAM's alike.
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .env import find_env

DECK = "libs.tech/klayout/drc/sky130A_mr.drc"


@dataclass
class KlayoutDrcResult:
    top: str
    report: Path
    categories: Counter = field(default_factory=Counter)

    @property
    def total(self) -> int:
        return sum(self.categories.values())

    @property
    def clean(self) -> bool:
        return self.total == 0


def parse_report(path: str | Path) -> Counter:
    """Count violations per rule in a KLayout .lyrdb report."""
    text = Path(path).read_text()
    counts: Counter = Counter()
    for item in re.findall(r"<item>(.*?)</item>", text, re.S):
        m = re.search(r"<category>'?([^<']+)'?</category>", item)
        if m:
            counts[m.group(1)] += 1
    return counts


def run_drc(gds: str | Path, top: str, report: str | Path, *, feol: bool = True,
            beol: bool = True, offgrid: bool = True, sram_exclude: bool = True,
            threads: int = 4, timeout: int = 3600) -> KlayoutDrcResult:
    env = find_env()
    if not env.klayout:
        raise RuntimeError("klayout not found")
    deck = Path(env.pdk_root) / "sky130A" / DECK
    report = Path(report)

    def flag(b: bool) -> str:
        return "true" if b else "false"

    cmd = [env.klayout, "-b", "-r", str(deck),
           "-rd", f"input={gds}", "-rd", f"top_cell={top}", "-rd", f"report={report}",
           "-rd", f"feol={flag(feol)}", "-rd", f"beol={flag(beol)}",
           "-rd", f"offgrid={flag(offgrid)}", "-rd", f"sram_exclude={flag(sram_exclude)}",
           "-rd", f"thr={threads}"]
    log = report.with_suffix(".log")
    with log.open("w") as fh:
        subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, check=True, timeout=timeout)
    return KlayoutDrcResult(top, report, parse_report(report))
