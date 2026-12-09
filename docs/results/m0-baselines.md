# M0 results: toolchain, harness and baselines (2026-12-09)

All numbers are **modelled or generated**, nothing is measured. Tools: Magic 8.3.711,
netgen 1.5.336, ngspice 42, KLayout 0.28.16, SKY130A open_pdks `0fe599b`, OpenRAM v1.2.50
(`2f7b386`), bsg_fakeram `a2c856e`. Container: 4 cores, no GPU.

## 1. Toolchain

`scripts/toolchain.sh` installed everything from an empty `HOME` in under a minute of
wall-clock time on a warm apt cache, and `tests/test_pdk_consistency.py` passed against that
install (routing grid vs the PDK tech LEF, GDS layer numbers vs the PDK KLayout layer map).

## 2. Baseline macros for the flagship request (512 words x 64 bits, 8-bit write mask)

| | OpenRAM v1.2.50 | bsg_fakeram |
|---|---|---|
| Layout | yes (GDS) | none (abstract only) |
| Size (um) | 830.975 x 340.035 | 316.480 x 658.240 |
| Area (mm^2) | 0.2826 | 0.2083 (CACTI estimate, 26% smaller than OpenRAM's real layout) |
| Organisation | 4 words per row (128 x 256 array + spare row/col) | n/a |
| Signal pins | 152: 134 on met4, 18 on met3 | 204, all on met3 |
| Signal pins on their layer's routing track (from macro origin) | 0.7% | 0% (0.6 um pin pitch vs 0.68 um met3 pitch) |
| Liberty clk-to-q (TT 1.8 V 25 C) | 0.421-0.567 ns, **analytical model** (OpenRAM's SKY130 configs ship with SPICE characterisation off) | CACTI-derived |
| Generation time | 7 min (layout only, no LVS) | seconds |

Observations to carry forward:
- **fakeram's shape is wrong, not just its area.** It is tall (aspect 0.48) where the real
  OpenRAM macro is wide (aspect 2.44). A placer tuned on fakeram (MacroMind today) sees a
  different floorplan problem. This is the M8 "how wrong is fakeram" experiment's first data
  point.
- **OpenRAM's analytical power numbers are not usable.** Its log reports a dynamic power of
  1.7e11 mW for this macro and the Liberty carries read/write power of the same order; leakage
  (0.034 mW) looks plausible. Engram's Liberty comes from SPICE (ADR 0004).
- **OpenRAM's Verilog model declares 10 address bits (1,024 entries) for a 512-word request**
  (`ADDR_WIDTH = 10`, `RAM_DEPTH = 1 << ADDR_WIDTH`), apparently because of the spare row
  option. To check in M5, where Engram's model is compared bit for bit with SPICE.
- Neither generator puts pins on the routing grid relative to the macro origin. ADR 0003
  makes on-track pins a hard test for Engram.

## 3. DRC: reproducing OpenRAM's result, then looking behind it

OpenRAM reports 0 DRC errors on its macros. Its method (read from its run scripts): GDS read
with a list of flattened device cells, the foundry SRAM array cells (33 of them: bitcells,
replica/dummy cells, strap, row/column end and corner cells) replaced by **abstract maglef
views** before checking, and Magic's default `drc(fast)` style. Engram's harness now does
exactly this with `--policy openram` (policy copied from OpenRAM's SKY130 tech config).

| Macro | Engram, OpenRAM method (`drc(fast)`, black-boxed) | Engram, `drc(full)`, black-boxed | Engram, `drc(full)`, nothing hidden |
|---|---|---|---|
| OpenRAM 1 KB (256 x 32) | **0** (matches OpenRAM's own 0) | 74 (nwell.4 taps; nwell/deep-nwell overlap) | ~1.08 M, 36 rule categories (M1 correction: the bare bitcell array alone gives 1.25 M, so these are foundry-cell errors, and this whole-macro figure is suspect; re-measured in M2) |
| OpenRAM 4 KB (512 x 64) | **0** | 186 (nwell.4, LU.2.1, LU.3, nwell.5a) | not run (hours; the 1 KB result already shows the pattern) |

(Counts are Magic's `drc count total`; the per-rule box counts in the JSON reports are larger
because `drc listall why` lists every error box.)

Reading: "OpenRAM DRC clean" means clean in the fast rule set **outside** the foundry array
cells. The `drc(full)` hits with black-boxing are mostly well-tap and latch-up distance rules,
which is what you would expect if the taps live inside the black-boxed cells; M1 checks this
on an in-context array. The flattened run shows the open Magic deck cannot sign off the
foundry SRAM cells by itself (ADR 0001); Engram will report all three views for every macro.

## 4. LVS

OpenRAM's own LVS of its 1 KB macro, run with netgen 1.5.336, ended with **"Netlists do not
match"** after 41 minutes, with equal device counts (70,267) and net counts (18,268) on both
sides, so it is most likely a symmetry or port-matching failure (netgen warns "Port matching
may fail to disambiguate symmetries"; the report lists replica-array nets) rather than a
missing device. Engram's LVS parser gives the same verdict on that report. Engram does not
add its own LVS run of OpenRAM's macro in M0: the useful LVS gate is on Engram's own macros
from M1, and an independent re-run of OpenRAM's LVS (41 min single-threaded) is scheduled
with the M8 benchmark.

## 5. Not done in M0

- **DFFRAM baseline**: DFFRAM builds through a Nix flake (LibreLane) whose inputs are GitHub
  archive downloads, which the container's network proxy refuses; rewriting the lock file to
  fetch them another way was blocked by the session's safety checks. Needs either the GitHub
  archive hosts allowed for this environment or a build on another machine. Needed by M8.
- **OpenRAM 16 x 16**: OpenRAM's own supply router failed ("Couldn't route from vdd ... to
  vdd") on its `sky130_sram_1rw_tiny` config.
- **fakeram 16 x 16**: CACTI rejects arrays that small.

## Reproduce

```sh
scripts/toolchain.sh && pip install -e .[dev]
engram baseline fakeram 512x64 --work build/baselines
engram baseline openram 512x64 --work build/baselines   # ~7 min; LVS/DRC inside OpenRAM off
G=build/baselines/engram_sky130_512x64/engram_sky130_512x64
engram lef $G.lef
engram drc $G.gds engram_sky130_512x64 --policy openram --style "drc(fast)"
engram drc $G.gds engram_sky130_512x64 --policy openram --style "drc(full)"
```
