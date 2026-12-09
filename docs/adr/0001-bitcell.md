# 0001: Use the SkyWater foundry SRAM bitcell, checked in array context

- Status: Accepted
- Date: 2026-12-09

## Context
A 6T bitcell drawn to logic rules is several times larger than a foundry SRAM cell. SkyWater
ships SRAM cells (`sky130_fd_bd_sram`, single-port `sram_sp_cell_opt1` and its strap/edge
cells) drawn to SRAM-specific rules; OpenRAM's SKY130 macros, verified in silicon, use them.
The M0 spike (2026-12-08) ran Magic 8.3.711 `drc(full)` on `sram_sp_cell_opt1` alone and got
violations in about 29 rule categories (well taps, latch-up distance, li1 width/spacing, licon
overlaps), which is expected for a cell that is only legal inside an array with its
neighbours, straps and edge cells.

## Decision
Use the foundry single-port cell, from the library commit OpenRAM pins
(`vlsida/sky130_fd_bd_sram` @ `fc63b12`). DRC of the array is always run in context (a full
array with straps and edges, never a lone cell), and any remaining foundry-rule hits are
listed in a reviewed waiver file with the rule, location class and reason.

## Consequences
- Dense array and silicon history; matches OpenRAM, so comparisons are like for like.
- Waivers exist and must be justified; the M1 gate is a 64 x 64 array with an empty or
  fully-justified waiver list.

## Alternatives considered
- Own logic-rule 6T cell: clean with the standard deck, larger. Kept as the fallback if M1
  cannot reach a justified waiver list.
