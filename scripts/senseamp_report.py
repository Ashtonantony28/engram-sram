"""M2 sense-amplifier offset Monte Carlo: the sizing sweep behind engram.char.senseamp's
defaults (tt_mm local mismatch, 100 samples each, dV resolution 4 mV).

    python scripts/senseamp_report.py [--k 100] [--out docs/results/m2-senseamp-mc.json]
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engram.char.senseamp import SenseAmpSizes, offset_mc

OPTIONS = {
    "textbook (pair 0.65/0.15)": SenseAmpSizes(w_pair=0.65, l_pair=0.15, w_foot=0.65,
                                               w_load=1.26, w_iso=2.0),
    "pair 1.3/0.3": SenseAmpSizes(w_pair=1.3, l_pair=0.3, w_foot=1.3, w_load=1.26, w_iso=2.0),
    "pair 1.3/0.3, load 2.0": SenseAmpSizes(w_pair=1.3, l_pair=0.3, w_foot=1.3, w_load=2.0,
                                            w_iso=2.0),
    "layout (defaults)": SenseAmpSizes(),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=100)
    ap.add_argument("--out", default="docs/results/m2-senseamp-mc.json")
    a = ap.parse_args()

    def run(item):
        name, s = item
        r = offset_mc(k=a.k, sizes=s, dv_max=0.12, dv_step=0.004)
        r["option"] = name
        return r

    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(run, OPTIONS.items()))
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    for r in res:
        print(f"{r['option']:28s} sigma {r['sigma_mv']:5.1f} mV  3sigma {r['abs_3sigma_mv']:5.1f}"
              f" mV  unresolved {r['unresolved']}")


if __name__ == "__main__":
    main()
