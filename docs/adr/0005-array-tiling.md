# 0005: Bitcell array tiling, odd sizes and cell-library loading

- Status: Accepted
- Date: 2026-12-09

## Context
M1 builds the bitcell array from the SkyWater SRAM cells (ADR 0001). Three facts found while
doing it shape every later milestone:

1. The cells alternate with a period of two (cell variants, strap types, cap types,
   mirroring). With an even number of core rows or core columns the far edges do not
   close: the SRAM-aware KLayout deck reports 931 errors on a 64x64 core (nwell.2a, via.1a,
   m2.4, psdm, m2.2 at the right edge; m1.1, m1.2 at the top) and 0 on 65x65.
2. Sub-cell names are not unique across the per-cell GDS files. The dummy-row cell
   (openram_sp_cell_opt1a_noblcon) carries its own sram_sp_cell_opt1_ce and
   sram_sp_cell_metopt1 without the bit-line contact. Merging the files by cell name made
   every core bitcell lose its BL contact. DRC (KLayout and Magic) did not notice; array LVS
   did (core bit lines floating).
3. The dummy row's missing half-contact faces core row 0, so the core row's half-contact
   is left unpaired (Magic: 516 mcon.1 errors on 65x129, one per bit line pair end; the
   SRAM-aware KLayout deck accepts it). OpenRAM v1.2.50 merges the files the other way
   round, so in OpenRAM's arrays the dummy-row cell silently gets the full contact.

## Decision
- Core rows and columns must be odd. `plan_array` rejects even sizes and `odd_dims` rounds
  a data size up (64x64 -> 65x65); the extra row/column is a spare, as in OpenRAM.
- The GDS writer loads each cell file separately and renames any sub-cell whose geometry
  differs from an already-loaded cell of the same name. A test checks that every placed
  cell is written with exactly its own file's geometry.
- The array is signed off by: the OpenRAM placement fingerprint (same cells, positions,
  orientations as OpenRAM's 1 KB array), KLayout sky130A_mr DRC with feol, beol, offgrid
  and the deck's SRAM rules = 0, and flat Magic + netgen LVS = unique match.
- The dummy-row cell is used exactly as the foundry ships it for now. Whether to flip the
  dummy row, use the other noblcon variant, or pair dummy rows is decided in M2 with the
  periphery, when it can be checked in a full-macro LVS and in simulation.

## Consequences
Array area is (2 x 1.3 + 2.5 (cols + 1) - 1.3) x (2 x 2.055 + 1.58 (rows + 1)) um for an
odd rows x cols core. Engram's arrays differ from OpenRAM's in one place only (fact 3), and
this is reported, not hidden.

## Alternatives considered
- Allow even sizes with edge fix-up cells: no such cells in the library.
- Merge by name in OpenRAM's order: reproduces OpenRAM, but then the dummy row is a normal
  cell and the foundry's noblcon intent is lost silently.
