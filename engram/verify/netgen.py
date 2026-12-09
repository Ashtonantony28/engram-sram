"""netgen LVS wrapper (layout netlist vs schematic netlist, sky130A setup file)."""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .env import Env, find_env


@dataclass
class LvsResult:
    match: bool
    unique: bool
    property_errors: bool
    report_tail: str

    def summary(self) -> str:
        state = "MATCH" if self.match else "MISMATCH"
        extra = " (unique)" if self.unique else ""
        perr = ", property errors" if self.property_errors else ""
        return f"LVS {state}{extra}{perr}"


def parse_lvs_report(text: str) -> LvsResult:
    unique = "Circuits match uniquely" in text
    match = unique or bool(re.search(r"Circuits match correctly|Netlists match", text))
    bad = bool(re.search(r"Netlists do not match|Circuits do not match|failed pin matching",
                         text))
    return LvsResult(
        match=match and not bad,
        unique=unique and not bad,
        property_errors="Property errors were found" in text,
        report_tail=text[-3000:],
    )


def strip_shorted_devices(text: str) -> tuple[str, int]:
    """Comment out X devices whose drain and source are the same net.

    The foundry SRAM cells contain gate-over-diffusion structures that extract as MOSFETs
    with drain = source (two per bitcell, one per column end). They carry no current, and
    the reference cell netlists comment them out. Callers must check the returned count
    against the number they expect so that a real layout short cannot hide here."""
    out, n = [], 0
    for line in text.splitlines():
        f = line.split()
        if f and f[0][0] in "Xx" and len(f) >= 6 and "sky130_fd_pr__" in line and f[1] == f[3]:
            out.append("*" + line)
            n += 1
        else:
            out.append(line)
    return "\n".join(out) + "\n", n


def run_lvs(layout_spice: str | Path, layout_top: str, schem_spice: str | Path,
            schem_top: str, env: Env | None = None, timeout: int = 7200) -> LvsResult:
    env = env or find_env()
    if env.netgen is None or not env.netgen_setup.exists():
        raise RuntimeError(f"netgen/PDK not available: missing {env.missing()}")
    with tempfile.TemporaryDirectory(prefix="engram_lvs_") as d:
        rpt = Path(d) / "lvs.rpt"
        p = subprocess.run(
            [str(env.netgen), "-batch", "lvs",
             f"{Path(layout_spice).resolve()} {layout_top}",
             f"{Path(schem_spice).resolve()} {schem_top}",
             str(env.netgen_setup), str(rpt)],
            cwd=d, capture_output=True, text=True, timeout=timeout,
        )
        text = (rpt.read_text() if rpt.exists() else "") + "\n" + p.stdout + p.stderr
    return parse_lvs_report(text)
