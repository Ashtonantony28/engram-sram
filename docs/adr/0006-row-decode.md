# 0006: Row decode scheme and the pitch-matched wordline slice

- Status: Accepted
- Date: 2026-12-09

## Context
Every array row needs a decoder output and a wordline driver within one bitcell row
(1.58 um). A standard cell is 2.72 um tall, so stacked std cells cannot be pitch-matched.
OpenRAM's sky130 port uses foundry `*_nand{2,3,4}_dec` cells; Engram generates its own.

## Decision
- Two predecode groups of at most 4 address bits each (`split_rows`: up to 256 rows per
  bank), built from sky130_fd_sc_hd inverters and AND gates. The final per-row stage is a
  NAND2 (one line from each group) plus a wide inverter, in one generated slice.
- The wordline enable is folded into group 0's predecoder (one extra AND input on 2**n0
  gates instead of a third input in every row).
- The slice is drawn upright, ROW_H wide, with the gates' poly running along the long
  axis through nmos and pmos (a standard cell on its side): device width never limits
  W, which grows along the free axis. Implants run edge to edge and every other shape
  keeps half spacing to the long edges, so copies mirrored as the bitcell rows are abut
  cleanly (checked by `wl_driver_strip`). The assembler rotates it by 90 degrees.
- The predecoders are placed and routed as a std-cell block with the control logic in
  M4; in M2 they are verified exhaustively in SPICE with the foundry cell netlists, and
  the whole 16-row decoder (predecoders + extracted slices) is simulated end to end.

## Consequences
- More than 256 rows per bank needs a NAND3 slice or a third group; the organisation
  explorer (M8) uses banks instead, which also shortens the bit lines.
- Wordline driver size is a parameter; M3/M4 size it from the column count.

## Alternatives considered
- Foundry `nand*_dec` cells: not Engram's own geometry and tied to OpenRAM's routing.
- NAND3/NAND4 per row: does not fit 1.58 um without splitting the series stack; not
  needed up to 256 rows.
