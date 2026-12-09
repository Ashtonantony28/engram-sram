"""bsg_fakeram baseline: abstract LEF + Liberty from CACTI estimates, no layout.

Uses bsg_fakeram's own sky130 example settings (pins on met3/met4 at 0.6 um pitch). CACTI
rejects very small arrays (e.g. 16 x 16), so those have no fakeram baseline.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from engram.spec.request import Request

FAKERAM_SRC = Path(os.environ.get("FAKERAM_SRC", Path.home() / "eda/bsg_fakeram"))

SKY130_SETTINGS = {
    "tech_nm": 130,
    "voltage": 1.8,
    "metalPrefix": "met",
    "pinWidth_nm": 300,
    "pinHeight_nm": 800,
    "pinPitch_nm": 600,
    "snapWidth_nm": 460,
    "snapHeight_nm": 2720,
    "flipPins": True,
}


def fakeram_config(reqs: list[Request]) -> dict:
    cfg = dict(SKY130_SETTINGS)
    cfg["srams"] = [
        {"name": r.name, "width": r.bits, "depth": r.words, "banks": r.banks} for r in reqs
    ]
    return cfg


def run_fakeram(reqs: list[Request], out_dir: str | Path) -> dict[str, Path]:
    """Run each request separately (one CACTI failure must not hide the others).
    Returns name -> output dir for the requests that produced a LEF."""
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, CACTI_BUILD_DIR=str(FAKERAM_SRC / "tools/cacti"))
    done = {}
    for r in reqs:
        cfg = out_dir / f"{r.name}.cfg"
        cfg.write_text(json.dumps(fakeram_config([r]), indent=2))
        subprocess.run(
            [str(FAKERAM_SRC / "scripts/run.py"), str(cfg), "--output_dir", str(out_dir)],
            cwd=FAKERAM_SRC, env=env, capture_output=True, text=True,
        )
        if (out_dir / r.name / f"{r.name}.lef").exists():
            done[r.name] = out_dir / r.name
    return done
