"""Magic wrappers: DRC report and layout extraction for LVS.

DRC is run in the sky130A `drc(full)` style (the sign-off style; Magic's interactive
default is `drc(fast)`). GDS is read with `gds readonly true` so foundry cells keep their
original geometry, as OpenRAM does. Results are parsed from tagged lines this module
prints, never from Magic's free-form log.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .env import Env, find_env

RULE_RE = re.compile(r"^ENGRAM_RULE\t(\d+)\t(.*)$")
TOTAL_RE = re.compile(r"Total DRC errors found:\s*(\d+)")


@dataclass
class DrcResult:
    top: str
    style: str
    by_rule: Counter = field(default_factory=Counter)
    magic_total: int | None = None  # Magic's own "drc count total" line, as a cross-check
    log: str = ""

    @property
    def total(self) -> int:
        return sum(self.by_rule.values())

    @property
    def clean(self) -> bool:
        return self.total == 0 and (self.magic_total in (None, 0))

    def summary(self) -> str:
        lines = [f"DRC {self.top} [{self.style}]: {self.total} error boxes, "
                 f"{len(self.by_rule)} rule categories (magic total: {self.magic_total})"]
        for why, n in self.by_rule.most_common():
            lines.append(f"  {n:6d}  {why}")
        return "\n".join(lines)


def parse_drc_log(text: str, top: str = "", style: str = "") -> DrcResult:
    res = DrcResult(top=top, style=style, log=text)
    for line in text.splitlines():
        m = RULE_RE.match(line)
        if m:
            res.by_rule[m.group(2).strip()] += int(m.group(1))
            continue
        t = TOTAL_RE.search(line)
        if t:
            res.magic_total = int(t.group(1))
    return res


@dataclass(frozen=True)
class DrcPolicy:
    """How a GDS is read and what is black-boxed before DRC.

    `flatglob`: cells flattened into their parents on GDS read (device-only sub-cells).
    `blackbox_cells` + `abstract_dir`: cells replaced by abstract (maglef) views before DRC,
    so only their pins/obstructions are checked. OpenRAM black-boxes the foundry SRAM array
    cells this way (ADR 0004), so "OpenRAM DRC clean" means clean outside those cells.
    """

    name: str
    flatglob: tuple[str, ...] = ()
    blackbox_cells: tuple[str, ...] = ()
    abstract_dir: Path | None = None
    flatten_top: bool = False  # flatten the whole hierarchy before DRC (definitive check)
    # (glob, directory): after GDS->mag, any written cell matching glob is replaced by the
    # .mag of the same name in directory, if present. Used to check foundry cells from their
    # native Magic views rather than from GDS (ADR 0001 / M1 results).
    overrides: tuple[tuple[str, Path], ...] = ()


def openram_policy(abstract_dir: str | Path | None = None, blackbox: bool = True,
                   tech_file: str = "tech_cypress_cell") -> DrcPolicy:
    """The policy OpenRAM v1.2.50 uses for SKY130 macros. Its default tech_file is
    tech_cypress_cell; configs may select tech_custom_cell."""
    import json
    from importlib import resources

    raw = json.loads(resources.files("engram.tech")
                     .joinpath("openram_sky130_drc_policy.json").read_text())
    if abstract_dir is None:
        from engram.baselines.openram import OPENRAM_SRC

        abstract_dir = OPENRAM_SRC / "technology/sky130/maglef_lib"
    return DrcPolicy(
        name="openram-blackbox" if blackbox else "openram-flat-read",
        flatglob=tuple(raw[tech_file]["flatglob"]),
        blackbox_cells=tuple(raw[tech_file]["blackbox_cells"]) if blackbox else (),
        abstract_dir=Path(abstract_dir),
    )


def foundry_mag_policy(mag_dir: str | Path | None = None, flatten: bool = True) -> DrcPolicy:
    """Sign-off policy for arrays of SkyWater SRAM cells: foundry cells are checked from
    their native Magic views (OpenRAM's mag_lib copy of sky130_fd_bd_sram), then the whole
    layout is flattened and checked in drc(full). Nothing is black-boxed."""
    if mag_dir is None:
        from engram.baselines.openram import OPENRAM_SRC

        mag_dir = OPENRAM_SRC / "technology/sky130/mag_lib"
    return DrcPolicy("foundry-mag" + ("-flat" if flatten else ""), flatten_top=flatten,
                     overrides=(("sky130_fd_bd_sram__*", Path(mag_dir)),))


def gds_to_mag_script(gds: Path, top: str, policy: DrcPolicy) -> str:
    globs = "".join(f"gds flatglob {g}\n" for g in policy.flatglob)
    # No `gds readonly`: read-only cells are not written by `writeall`, so a later
    # `load -dereference` would silently find empty sub-cells.
    return f"""drc off
gds warning default
{globs}gds flatten true
gds ordering true
gds read {gds}
load {top}
cellname delete \\(UNNAMED\\)
writeall force
quit -noprompt
"""


def drc_script(top: str, style: str = "drc(full)", flatten: bool = False) -> str:
    flat = f"flatten {top}_engram_flat\nload {top}_engram_flat\n" if flatten else ""
    return f"""drc off
load {top} -dereference
cellname delete \\(UNNAMED\\)
{flat}select top cell
expand
drc style {style}
drc euclidean on
drc on
drc check
drc catchup
select top cell
set res [drc listall why]
foreach {{why boxes}} $res {{ puts "ENGRAM_RULE\\t[llength $boxes]\\t$why" }}
drc count total
quit -noprompt
"""


def _run_magic(script: str, env: Env, cwd: Path, timeout: int) -> str:
    if env.magic is None or not env.has_pdk():
        raise RuntimeError(f"Magic/PDK not available: missing {env.missing()}")
    tcl = cwd / "engram_run.tcl"
    tcl.write_text(script)
    p = subprocess.run(
        [str(env.magic), "-dnull", "-noconsole", "-rcfile", str(env.magicrc), str(tcl)],
        cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False,
    )
    return p.stdout + p.stderr


def run_drc(gds: str | Path, top: str, style: str = "drc(full)",
            policy: DrcPolicy | None = None, env: Env | None = None,
            timeout: int = 7200) -> DrcResult:
    """GDS -> .mag (per policy) -> optional black-boxing -> Magic DRC in `style`."""
    import shutil

    env = env or find_env()
    policy = policy or DrcPolicy("full")
    gds = Path(gds).resolve()
    with tempfile.TemporaryDirectory(prefix="engram_drc_") as d:
        work = Path(d)
        log = _run_magic(gds_to_mag_script(gds, top, policy), env, work, timeout)
        import fnmatch

        for pattern, directory in policy.overrides:
            for f in work.glob("*.mag"):
                src = Path(directory) / f.name
                if fnmatch.fnmatch(f.stem, pattern) and src.exists():
                    shutil.copy(src, f)
        for cell in policy.blackbox_cells:
            src = (policy.abstract_dir or Path()) / f"{cell}.mag"
            if (work / f"{cell}.mag").exists():
                if not src.exists():
                    raise FileNotFoundError(f"abstract view missing for black-box cell {src}")
                shutil.copy(src, work / f"{cell}.mag")
        log += _run_magic(drc_script(top, style, policy.flatten_top), env, work, timeout)
    res = parse_drc_log(log, top, f"{style}, policy={policy.name}")
    return res


def extract_script(gds: Path, top: str, out_spice: Path, readonly: bool = True) -> str:
    ro = "gds readonly true\n" if readonly else ""
    return f"""drc off
gds warning default
{ro}gds flatten true
gds ordering true
gds read {gds}
load {top} -dereference
cellname delete \\(UNNAMED\\)
select top cell
extract no capacitance
extract no coupling
extract no resistance
extract all
ext2spice lvs
ext2spice -o {out_spice}
quit -noprompt
"""


def extract_spice(gds: str | Path, top: str, out_spice: str | Path, readonly: bool = True,
                  env: Env | None = None, timeout: int = 7200) -> Path:
    """Extract a device-level netlist from GDS for LVS (no parasitics)."""
    env = env or find_env()
    gds, out_spice = Path(gds).resolve(), Path(out_spice).resolve()
    with tempfile.TemporaryDirectory(prefix="engram_ext_") as d:
        log = _run_magic(extract_script(gds, top, out_spice, readonly), env, Path(d), timeout)
    if not out_spice.exists():
        raise RuntimeError(f"extraction produced no netlist; magic log tail:\n{log[-2000:]}")
    return out_spice
