# Engram

An open SRAM memory compiler for the SkyWater SKY130 process. You ask for `512x64`; it is
meant to return the layout (GDS), the place-and-route abstract (LEF), Liberty timing, a
Verilog model and a datasheet, and to **prove** each one: two-deck DRC, LVS,
Liberty-vs-SPICE, Verilog-vs-SPICE, and a routed test design.

**Status: M0 (toolchain, baselines, harness).** The compiler itself starts in M1. All
results are modelled (SPICE on extracted layout); nothing here has been to silicon.
Plan: [docs/PLAN.md](docs/PLAN.md). Decisions: [docs/adr/](docs/adr/).
M0 results: [docs/results/m0-baselines.md](docs/results/m0-baselines.md).

## Quick start (cloud container, Ubuntu 24.04)

```sh
scripts/toolchain.sh          # Magic, netgen, ngspice, KLayout, SKY130A, OpenRAM, bsg_fakeram
pip install -e .[dev]
engram env                    # every line must show a path / ok
pytest -q                     # unit tests (+ PDK consistency tests when the PDK is installed)
engram orgs 512x64            # legal array organisations; * marks the default
engram lef some_macro.lef     # size, pin layers, OBS layers, pins-on-track fraction
engram drc macro.gds TOP --policy openram --style "drc(fast)"   # OpenRAM's own DRC method
engram drc macro.gds TOP --policy full --style "drc(full)"      # sign-off style, nothing hidden
engram baseline fakeram 512x64 --work build/baselines
engram baseline openram 512x64 --work build/baselines
```

## Prior art and credit

OpenRAM (VLSIDA, BSD-3), bsg_fakeram (Bespoke Silicon Group, BSD-3), DFFRAM (AUCOHL,
Apache-2.0), SRAM22 (UC Berkeley), and the SkyWater `sky130_fd_bd_sram` cell library. The
DRC black-box policy in `engram/tech/openram_sky130_drc_policy.json` is copied from OpenRAM's
SKY130 tech configuration so its results can be reproduced exactly.

License: BSD-3-Clause.
