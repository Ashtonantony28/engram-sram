# M1 results: bitcell array and bitcell (2026-12-09)

All numbers are **simulated or generated**, nothing is measured. Tools as in M0 plus the
SKY130 `sky130_fd_pr` device models (now installed by `scripts/toolchain.sh`). Decisions
are in ADR 0005.

## 1. Array tiler

`engram array ROWSxCOLS` places the SkyWater SRAM cells as a capped array: replica column
(left), dummy row (bottom), column caps top and bottom, row caps with corners left and
right. Size for an odd `rows x cols` core:
width = 2.5 (cols + 1) + 1.3 um, height = 1.58 (rows + 1) + 4.11 um.

| check | result |
|---|---|
| Placement vs OpenRAM v1.2.50's 1 KB array (65 x 129 core) | identical: 17,748 / 17,748 cells, same positions and orientations (`tests/test_array.py::test_matches_openram_1kb`) |
| KLayout `sky130A_mr` DRC, feol + beol + offgrid, SRAM rules on | **0** on 9x9, 17x33, 65x65, 65x129, 129x65 and on OpenRAM's array |
| Same deck, even sizes | 64x64: 931, 65x64: 611, 64x65: 334 errors, so sizes must be odd (ADR 0005) |
| Magic flat `drc(full)` (no SRAM rule set) | Engram 65x129: 1,252,918; OpenRAM's array: 1,253,175 (same 35 rule categories; Engram adds 516 mcon.1, see below) |
| Flat Magic extraction + netgen LVS | **unique match** on 3x3, 9x17 and 65x65 (26,070 devices, 80 s) |

What the LVS found. The cell library's GDS files reuse sub-cell names with different
geometry: the dummy-row cell's copy of `sram_sp_cell_opt1_ce` / `sram_sp_cell_metopt1` has
no bit-line contact. The first GDS writer merged cells by name and so removed the BL
contact from every core bitcell. KLayout DRC and the placement fingerprint both stayed
green; only LVS showed it (each core BL floating). The writer now keeps each file's own
geometry, and `tests/test_array_lvs.py` checks every placed cell against its source file.

Where Engram differs from OpenRAM. OpenRAM merges in the opposite order, so in its arrays
the dummy-row cell quietly receives the full contact. Engram uses the foundry dummy cell as
shipped, which leaves the neighbouring core row's half-contact unpaired: the 516 mcon.1
errors above (Magic only; the SRAM-aware KLayout deck accepts it), electrically connected
in extraction. How to handle the dummy row is an M2 decision.

LVS method notes (also in `engram/verify/array_lvs.py`):
- The GDS is flattened in gdstk before Magic reads it: the cells split shared contacts into
  half-cuts at cell edges, which must be merged before Magic converts cut layers.
- Devices whose drain and source are the same net (two gate-overlap structures per bitcell,
  one tied-off device per replica cell, one per column end) are dropped on both sides, and
  the layout count must equal the expected count exactly (8,910 on 65x65).
- The well (vpb) and substrate (vnb) are separate array ports: the array has no taps of its
  own, the macro ties them.
- OpenRAM's own 1 KB macro LVS reports "Netlists do not match" with equal device and net
  counts (M0). The naming clash above changes which cells carry contacts, which is one
  plausible cause; not yet confirmed.

## 2. Bitcell

Foundry cell `sram_sp_cell_opt1` sizes (W/L in um): pass 0.14/0.15, pull-down 0.21/0.15,
pull-up 0.14/0.15, VDD 1.8 V, bit lines precharged to VDD. Hold and read SNM by the
Seevinck butterfly method (open-loop half cells; the solver is checked against an ideal
step inverter, a linear inverter and a hand-searched piecewise case in
`tests/test_bitcell.py`). Write margin = BL voltage at which a stored 1 flips while BL is
swept down (higher = easier write). Read current = BL current with WL = BL = VDD, Q = 0.
Reproduce: `engram bitcell --corner tt` and `engram bitcell --corner tt --mc 300`.

### Corners (nominal devices, 1.8 V)

| corner | temp (C) | hold SNM (mV) | read SNM (mV) | write margin (V) | I_read (uA) |
|---|---|---|---|---|---|
| tt | -40 | 699 | 318 | 0.815 | 54.7 |
| tt | 27 | 690 | 297 | 0.820 | 47.7 |
| tt | 125 | 663 | 265 | 0.825 | 40.0 |
| ss | -40 | 704 | 344 | 0.730 | 35.9 |
| ss | 27 | 714 | 334 | 0.750 | 32.4 |
| ss | 125 | 715 | 311 | 0.770 | 28.4 |
| ff | -40 | 652 | 242 | 0.920 | 73.6 |
| ff | 27 | 627 | 216 | 0.915 | 62.0 |
| ff | 125 | 588 | 183 | 0.915 | 49.9 |
| sf | -40 | 544 | 202 | 1.070 | 76.8 |
| sf | 27 | 537 | 177 | 1.085 | 69.0 |
| sf | 125 | 517 | 137 | 1.110 | 59.7 |
| fs | -40 | 802 | 416 | 0.550 | 34.5 |
| fs | 27 | 768 | 402 | 0.540 | 29.2 |
| fs | 125 | 716 | 381 | 0.525 | 24.0 |

### Local mismatch Monte Carlo (300 samples each, 27 C, seeds 1-300)

| corner (mismatch) | metric | mean | sigma | mean - 3 sigma | min of n |
|---|---|---|---|---|---|
| tt_mm (n=300) | hold_snm (mV) | 674 | 18.6 | 618 | 616 |
| tt_mm (n=300) | read_snm (mV) | 273 | 21.6 | 208 | 208 |
| tt_mm (n=300) | write_margin (V) | 0.827 | 0.0438 | 0.696 | 0.685 |
| tt_mm (n=300) | read_current_ua (uA) | 47.5 | 2.4 | 40.3 | 40.9 |
| sf_mm (n=300) | hold_snm (mV) | 521 | 20.4 | 460 | 456 |
| sf_mm (n=300) | read_snm (mV) | 153 | 20.7 | 90.9 | 92.1 |
| sf_mm (n=300) | write_margin (V) | 1.07 | 0.0487 | 0.928 | 0.925 |
| sf_mm (n=300) | read_current_ua (uA) | 68.7 | 2.97 | 59.8 | 60.3 |
| fs_mm (n=300) | hold_snm (mV) | 751 | 13.3 | 711 | 693 |
| fs_mm (n=300) | read_snm (mV) | 378 | 22.6 | 311 | 311 |
| fs_mm (n=300) | write_margin (V) | 0.547 | 0.048 | 0.403 | 0.395 |
| fs_mm (n=300) | read_current_ua (uA) | 29.1 | 1.76 | 23.8 | 24.5 |

Reading the numbers:
- The cell holds and reads at every corner. The weakest read is the `sf` corner (in this
  model set the corner with the strongest n-devices, as its read current shows): 177 mV
  nominal at 27 C, 137 mV at 125 C, and 91 mV at mean - 3 sigma with mismatch at 27 C.
- The hardest write is `fs`: margin 0.54 V nominal, 0.40 V at mean - 3 sigma, still well
  above 0, so a full-swing write driver flips the cell at every sampled point.
- The `*_mm` corners shift the mean a little from the nominal corner (tt read SNM 273 vs
  297 mV) because the mismatch models also carry mean offsets.
- 300 samples resolve about 3 sigma. A 64 Kbit array needs about 5 to 6 sigma per cell;
  that needs importance sampling or a fitted tail and is planned with timing
  characterisation (M3). Until then these are cell-level, not array-yield, numbers.
- Read current sets bit-line discharge speed: 24-77 uA across corners. M3 sizes the sense
  timing (replica column) against the slow end.

Summary JSON (no samples): `docs/results/m1-bitcell.json`.

## 3. Carried to M2
- Dummy-row contact choice (ADR 0005, fact 3).
- Re-measure the M0 whole-macro flat Magic figure (suspect; the bare array gives more).
- Well and substrate ties for the array (vpb/vnb ports today).
- Test whether OpenRAM's own LVS mismatch is the sub-cell naming clash.

## 4. Verify
`pytest -q` (42 tests; `-m eda` ones need the toolchain), plus
`engram array 65x65 --drc --lvs` and `engram bitcell --corner tt --mc 300`.
