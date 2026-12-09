# 0004: Characterisation method and error budget

- Status: Accepted
- Date: 2026-12-09

## Context
Full post-layout SPICE of a 32 Kbit macro is infeasible on 4 cores. Liberty views must still
be trustworthy, and baselines (OpenRAM) characterise with their own methods and tool versions.

## Decision
- Characterise from a **trimmed** extracted netlist: the accessed row, accessed column(s),
  replica path and control kept at transistor level with extracted parasitics; the rest of
  the array replaced by extracted RC loads. Validated against full-netlist SPICE on a 64 x 16
  macro: delays within 3%.
- Liberty: NLDM 7 x 7 (input slew x output load) for clk-to-q; setup/hold by bisection to
  1 ps; min pulse width; pin caps; leakage; read/write energy; corners from
  `sky130A.json` (tt/ss/ff).
- Error budget: OpenSTA path delay with the Liberty within 5% of SPICE of the trimmed netlist
  on a set of test paths; Verilog model bit-exact with SPICE on shared vectors.
- All SPICE runs are cached by netlist hash + corner + point; long sweeps resume by filling
  missing points (container restarts kill long jobs).
- Baseline numbers from OpenRAM are reported as OpenRAM produced them **and** re-checked with
  Engram's harness; when the two DRC/LVS runs differ, both are shown. Measured in M0 on
  OpenRAM's 1 KB (256 x 32) SKY130 macro: OpenRAM checks in Magic's default `drc(fast)` style
  with the foundry array cells swapped for abstract (maglef) views. Engram reproduces its
  0 errors with `--policy openram --style "drc(fast)"`; the same black-boxing in `drc(full)`
  gives 74 errors (nwell.4 tap and nwell/deep-nwell overlap, probably because the taps live
  inside the black-boxed cells; to be confirmed in M1), and a fully flattened `drc(full)`
  check gave about 1.08 million. In M1 the bare 1 KB bitcell array alone gave 1.25 million
  flat drc(full) errors, for OpenRAM's array and for Engram's identical one (within 0.02%),
  so the errors are foundry-cell errors; since that is more than the M0 whole-macro figure,
  the M0 flat number is suspect and is re-measured on the full macro in M2. Magic's full deck has no SRAM core
  rule set, so arrays are signed off with KLayout's SRAM-aware sky130A_mr deck (ADR 0005).

## Consequences
Every number in reports carries its corner and method. A trimmed-vs-full mismatch above 3%
blocks M6.
