"""Build an OpenRAM SKY130 macro for an Engram request (PLAN.md sec. 6 "Baselines").

OpenRAM runs from a source checkout pinned to v1.2.50 (pip on Python 3.13 resolves only
1.2.48); scripts/toolchain.sh installs it into ~/eda/openram with its SKY130 cell libraries.
When `nix` is on PATH OpenRAM runs Magic/netgen through its own flake (its tested tool
versions); Engram then re-checks the output with its own harness (ADR 0004 records why the
two DRC runs can differ).
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from engram.spec.request import Request

OPENRAM_SRC = Path(os.environ.get("OPENRAM_SRC", Path.home() / "eda/openram"))
OPENRAM_VERSION = "1.2.50"


def openram_config(req: Request, output_path: Path, extra: dict | None = None) -> str:
    """OpenRAM config text equivalent to `req`, matching OpenRAM's sky130_sram_common.py."""
    if req.ports != "1rw":
        raise ValueError("only 1rw requests have an OpenRAM baseline in v1")
    lines = [
        f"word_size = {req.bits}",
        f"num_words = {req.words}",
        f"write_size = {req.write_size or req.bits}",
        "num_rw_ports = 1",
        "num_r_ports = 0",
        "num_w_ports = 0",
        "num_spare_rows = 1",
        "num_spare_cols = 1",
        'tech_name = "sky130"',
        "nominal_corner_only = True",
        'route_supplies = "ring"',
        "check_lvsdrc = True",
        "uniquify = True",
        f'output_name = "{req.name}"',
        f'output_path = "{output_path}"',
    ]
    if req.mux:
        lines.append(f"words_per_row = {req.mux}")
    for k, v in (extra or {}).items():
        lines.append(f"{k} = {v!r}")
    return "\n".join(lines) + "\n"


@dataclass
class OpenRamRun:
    name: str
    out_dir: Path
    returncode: int
    log: Path

    def view(self, ext: str) -> Path:
        return self.out_dir / f"{self.name}.{ext}"

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and self.view("gds").exists() and self.view("lef").exists()


def run_openram(req: Request, work: str | Path, extra: dict | None = None,
                timeout: int = 6 * 3600) -> OpenRamRun:
    work = Path(work).resolve()
    out = work / req.name
    out.mkdir(parents=True, exist_ok=True)
    cfg = work / f"{req.name}_cfg.py"
    cfg.write_text(openram_config(req, out, extra))
    env = dict(os.environ)
    env.setdefault("PDK_ROOT", str(Path.home() / "pdk"))
    env["OPENRAM_HOME"] = str(OPENRAM_SRC / "compiler")
    env["OPENRAM_TECH"] = str(OPENRAM_SRC / "technology")
    env["PATH"] = f"{Path.home() / 'eda/bin'}:{env.get('PATH', '')}"
    log = work / f"{req.name}.openram.log"
    with log.open("w") as fh:
        p = subprocess.run(
            ["python3", str(OPENRAM_SRC / "sram_compiler.py"), "-v", str(cfg)],
            cwd=work, stdout=fh, stderr=subprocess.STDOUT, env=env, timeout=timeout,
        )
    return OpenRamRun(req.name, out, p.returncode, log)
