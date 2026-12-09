# 0003: Pin and LEF conventions

- Status: Accepted
- Date: 2026-12-09

## Context
Macros that place-and-route tools cannot reach cleanly cost routing DRCs and timing. The M0
baseline check showed bsg_fakeram's SKY130 example puts all signal pins on met3 at a 0.6 um
pitch, which does not match the met3 routing pitch (0.68 um) in the `sky130_fd_sc_hd` tech LEF,
so none of its pin centres sit on a met3 track relative to the macro origin.

## Decision
- Signal pins on met3 (horizontal tracks, left/right edges) and met4 (vertical tracks,
  top/bottom edges); pin centres on their layer's track grid relative to the macro origin,
  and the macro width/height are multiples of the met4/met3 pitch so the origin can be placed
  on-grid. Grids come from `engram/tech/sky130A.json`, which a test checks against the PDK
  tech LEF.
- Power: vdd/gnd straps on met4 at a pitch compatible with the OpenRAM/ORFS sky130hd PDN,
  exposed as LEF PIN shapes.
- OBS covers each used layer except the pin access region; `engram lef` reports pin layers,
  OBS layers and the on-track fraction for every macro, including baselines.
- Pin names follow bsg_fakeram (`clk`, `ce_in`, `we_in`, `addr_in[]`, `wd_in[]`, `w_mask_in[]`,
  `rd_out[]`) so fakeram-based designs can swap in Engram macros (plan differentiator 4).

## Consequences
On-track pins are a hard test for every generated LEF. The fakeram-compatible names mean an
adapter is needed for OpenRAM-style names (`din0`, `dout0`, `csb0`, `web0`, `wmask0`); the
memory mapper (M7) provides both.
