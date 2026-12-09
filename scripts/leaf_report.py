"""M2 leaf timing report: every periphery leaf, extracted with capacitance, simulated at
the tt/ss/ff corners against loads from the M1 array (engram.char.leaf).

    python scripts/leaf_report.py [--rows 128] [--cols 256] [--out docs/results/m2-leaf-timing.json]
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engram.char import leaf as L
from engram.layout.column import precharge
from engram.layout.senseamp import sense_amp
from engram.layout.wldriver import wl_driver
from engram.layout.writedriver import write_driver


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=128)
    ap.add_argument("--cols", type=int, default=256)
    ap.add_argument("--out", default="docs/results/m2-leaf-timing.json")
    ap.add_argument("--work", default="/tmp/engram_leaf_timing")
    a = ap.parse_args()
    jobs = []
    for corner in L.CORNERS:
        w = Path(a.work) / corner
        jobs += [
            (L.wl_driver_timing, wl_driver(), dict(cols=a.cols), w),
            (L.precharge_timing, precharge(), dict(rows=a.rows), w),
            (L.write_driver_timing, write_driver(), dict(rows=a.rows), w),
            (L.sense_amp_timing, sense_amp(), {}, w),
        ]

    def run(job):
        f, cell, kw, w = job
        return f(cell, corner=w.name, work=w / cell.name, **kw)

    with ThreadPoolExecutor(4) as ex:
        res = [r for rs in ex.map(run, jobs) for r in rs]
    Path(a.out).write_text(json.dumps([r.as_dict() for r in res], indent=1) + "\n")
    print(f"{'cell':22s} {'metric':26s} {'corner':6s} {'ps':>7s}  load")
    for r in res:
        print(f"{r.cell:22s} {r.metric:26s} {r.corner:6s} {r.value_ps:7.0f}  {r.load}")


if __name__ == "__main__":
    main()
