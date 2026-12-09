"""Turn `bitcell_char.json` (corners + Monte Carlo) into the Markdown tables of
docs/results/m1-array.md and a samples-free summary JSON.

Usage: python scripts/bitcell_report.py bitcell_char.json docs/results/m1-bitcell.json"""

import json
import sys

src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src))
print("| corner | temp (C) | hold SNM (mV) | read SNM (mV) | write margin (V) | I_read (uA) |")
print("|---|---|---|---|---|---|")
for c in d["corners"]:
    print(f"| {c['corner']} | {c['temp']:g} | {c['hold_snm'] * 1e3:.0f} | "
          f"{c['read_snm'] * 1e3:.0f} | {c['write_margin']:.3f} | {c['read_current_ua']:.1f} |")
print()
print("| corner (mismatch) | metric | mean | sigma | mean - 3 sigma | min of n |")
print("|---|---|---|---|---|---|")
summary = {"corners": d["corners"]}
for k, v in d.items():
    if k == "corners":
        continue
    summary[k] = {m: v[m] for m in v if m != "samples"}
    for m, unit, scale in (("hold_snm", "mV", 1e3), ("read_snm", "mV", 1e3),
                           ("write_margin", "V", 1), ("read_current_ua", "uA", 1)):
        s = v[m]
        print(f"| {k} (n={v['n']}) | {m} ({unit}) | {s['mean'] * scale:.3g} | "
              f"{s['sigma'] * scale:.3g} | {s['mean_minus_3sigma'] * scale:.3g} | "
              f"{s['min'] * scale:.3g} |")
json.dump(summary, open(dst, "w"), indent=1)
