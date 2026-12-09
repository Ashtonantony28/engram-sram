"""Command-line entry point: `engram <command>`. M0 commands only; the compiler proper
(`engram compile`) arrives in M4 (docs/PLAN.md sec. 7)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from engram.spec.org import default_organisation, legal_organisations
from engram.spec.request import Request, RequestError, parse_size


def _req(args) -> Request:
    w, b = parse_size(args.size)
    return Request(words=w, bits=b, write_size=getattr(args, "write_size", None),
                   name=getattr(args, "name", "") or "")


def cmd_orgs(args) -> int:
    req = _req(args)
    best = default_organisation(req)
    for o in legal_organisations(req):
        print(("* " if o == best else "  ") + str(o))
    return 0


def cmd_env(args) -> int:
    from engram.verify.env import find_env

    e = find_env()
    for k in ("magic", "netgen", "ngspice", "klayout"):
        print(f"{k:8s} {getattr(e, k) or 'MISSING'}")
    print(f"pdk      {e.pdk} ({'ok' if e.has_pdk() else 'MISSING'})")
    return 1 if e.missing() else 0


def cmd_drc(args) -> int:
    from engram.verify.magic import DrcPolicy, foundry_mag_policy, openram_policy, run_drc

    policy = {"full": lambda: DrcPolicy("full"),
              "flat": lambda: DrcPolicy("flat", flatten_top=True),
              "foundry-mag": lambda: foundry_mag_policy(flatten=True),
              "openram": lambda: openram_policy(blackbox=True),
              "openram-flat": lambda: openram_policy(blackbox=False)}[args.policy]()
    r = run_drc(args.gds, args.top, style=args.style, policy=policy)
    print(r.summary())
    if args.json:
        Path(args.json).write_text(json.dumps(
            {"top": r.top, "style": r.style, "total": r.total, "magic_total": r.magic_total,
             "by_rule": dict(r.by_rule)}, indent=2))
    return 0 if r.clean else 1


def cmd_lvs(args) -> int:
    from engram.verify.magic import extract_spice
    from engram.verify.netgen import run_lvs

    lay = extract_spice(args.gds, args.top, Path(args.workdir) / f"{args.top}.lvs.spice")
    r = run_lvs(lay, args.top, args.spice, args.schem_top or args.top)
    print(r.summary())
    if not r.match:
        print(r.report_tail)
    return 0 if r.match else 1


def cmd_lef(args) -> int:
    from engram.views.lef import read_lef

    m = read_lef(args.lef, args.macro)
    print(json.dumps({
        "macro": m.name, "width_um": m.width, "height_um": m.height,
        "area_um2": round(m.area_um2, 1), "signal_pins": len(m.signal_pins()),
        "pin_layers": m.pin_layers(), "obs_layers": sorted(m.obs_layers),
        "pins_on_track": round(m.on_track_fraction(), 3),
    }, indent=2))
    return 0


def cmd_baseline(args) -> int:
    req = _req(args)
    if args.kind == "openram":
        from engram.baselines.openram import run_openram

        extra = None if args.with_checks else {"check_lvsdrc": False}
        r = run_openram(req, args.work, extra=extra)
        print(f"OpenRAM {req.name}: rc={r.returncode} ok={r.ok} log={r.log}")
        return 0 if r.ok else 1
    from engram.baselines.fakeram import run_fakeram

    done = run_fakeram([req], args.work)
    print(f"fakeram {req.name}: {'ok ' + str(done[req.name]) if done else 'no output'}")
    return 0 if done else 1


def cmd_array(args) -> int:
    from engram.gen.array import odd_dims, plan_array
    from engram.gen.gds import write_array_gds

    rows, cols = (int(v) for v in args.size.lower().split("x"))
    if args.pad:
        rows, cols = odd_dims(rows, cols)
    plan = plan_array(rows, cols)
    out = Path(args.out or f"engram_array_{rows}x{cols}.gds")
    top = write_array_gds(plan, out)
    print(f"{top}: {plan.width} x {plan.height} um, {len(plan.placements)} cells -> {out}")
    if args.lvs:
        from engram.verify.array_lvs import array_lvs

        r = array_lvs(plan, out.with_suffix(".lvs"))
        print(f"{r.lvs.summary()}: {r.devices} devices; drain=source devices dropped "
              f"{r.shorted} (expected {r.shorted_expected})")
        if not r.ok:
            return 1
    if args.drc:
        from engram.verify.klayout import run_drc

        res = run_drc(out, top, out.with_suffix(".lyrdb"))
        print(f"KLayout sky130A_mr (feol+beol+offgrid): {res.total} violations")
        for rule, n in res.categories.most_common():
            print(f"  {n:6d}  {rule}")
        return 0 if res.clean else 1
    return 0


def cmd_bitcell(args) -> int:
    from dataclasses import asdict

    from engram.char.bitcell import monte_carlo, simulate

    if args.mc:
        res = monte_carlo(args.mc, args.corner if args.corner.endswith("_mm")
                          else args.corner + "_mm", args.vdd, args.temp)
        for k in ("hold_snm", "read_snm", "write_margin", "read_current_ua"):
            m = res[k]
            print(f"{k:16s} mean {m['mean']:.4f}  sigma {m['sigma']:.4f}  "
                  f"mean-3sigma {m['mean_minus_3sigma']:.4f}  min {m['min']:.4f}")
    else:
        res = asdict(simulate(args.corner, args.vdd, args.temp))
        print(json.dumps(res, indent=1))
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1))
    return 0


def cmd_kdrc(args) -> int:
    from engram.verify.klayout import run_drc

    res = run_drc(args.gds, args.top, args.report or Path(args.gds).with_suffix(".lyrdb"),
                  sram_exclude=not args.no_sram_rules)
    print(f"{args.top}: {res.total} violations")
    for rule, n in res.categories.most_common():
        print(f"  {n:6d}  {rule}")
    return 0 if res.clean else 1

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="engram", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("orgs", help="list legal array organisations for WORDSxBITS")
    p.add_argument("size")
    p.set_defaults(fn=cmd_orgs)

    p = sub.add_parser("env", help="report which EDA tools and PDK were found")
    p.set_defaults(fn=cmd_env)

    p = sub.add_parser("drc", help="Magic DRC on a GDS top cell")
    p.add_argument("gds")
    p.add_argument("top")
    p.add_argument("--style", default="drc(full)")
    p.add_argument("--policy", default="full",
                   choices=["full", "flat", "foundry-mag", "openram", "openram-flat"],
                   help="flat = flatten everything first; openram = OpenRAM v1.2.50's method")
    p.add_argument("--json")
    p.set_defaults(fn=cmd_drc)

    p = sub.add_parser("lvs", help="extract GDS with Magic and compare with netgen")
    p.add_argument("gds")
    p.add_argument("top")
    p.add_argument("spice", help="schematic netlist")
    p.add_argument("--schem-top")
    p.add_argument("--workdir", default=".")
    p.set_defaults(fn=cmd_lvs)

    p = sub.add_parser("lef", help="summarise a LEF macro (size, pins, track alignment)")
    p.add_argument("lef")
    p.add_argument("--macro")
    p.set_defaults(fn=cmd_lef)

    p = sub.add_parser("array", help="generate a foundry-cell bitcell array GDS (M1)")
    p.add_argument("size", help="ROWSxCOLS core size, e.g. 65x65")
    p.add_argument("--pad", action="store_true", help="round rows/cols up to odd")
    p.add_argument("--out")
    p.add_argument("--drc", action="store_true", help="run KLayout DRC on the result")
    p.add_argument("--lvs", action="store_true", help="run array LVS (Magic + netgen)")
    p.set_defaults(fn=cmd_array)

    p = sub.add_parser("bitcell", help="ngspice bitcell SNM / write margin / read current")
    p.add_argument("--corner", default="tt")
    p.add_argument("--vdd", type=float, default=1.8)
    p.add_argument("--temp", type=float, default=27.0)
    p.add_argument("--mc", type=int, default=0, help="Monte Carlo samples (mismatch)")
    p.add_argument("--json")
    p.set_defaults(fn=cmd_bitcell)

    p = sub.add_parser("kdrc", help="KLayout SKY130 DRC (SRAM-aware deck) on a GDS")
    p.add_argument("gds")
    p.add_argument("top")
    p.add_argument("--report")
    p.add_argument("--no-sram-rules", action="store_true",
                   help="check SRAM core cells against logic rules (expect many errors)")
    p.set_defaults(fn=cmd_kdrc)

    p = sub.add_parser("baseline", help="build a reference macro with another generator")
    p.add_argument("kind", choices=["openram", "fakeram"])
    p.add_argument("size")
    p.add_argument("--write-size", type=int, default=8)
    p.add_argument("--name", default="")
    p.add_argument("--work", default="build/baselines")
    p.add_argument("--with-checks", action="store_true",
                   help="let OpenRAM run its own DRC/LVS (LVS of 1 KB took 41 min in M0)")
    p.set_defaults(fn=cmd_baseline)

    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except RequestError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
