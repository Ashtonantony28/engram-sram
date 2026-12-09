# CLAUDE.md: conventions for Engram

This file is the contract for anyone (human or agent) touching this repository. The plan is
`docs/PLAN.md`; decisions are ADRs in `docs/adr/`.

## Prime directives

1. **Every change ships with a Verify command** in its PR description (a `pytest` selection,
   `engram drc ...`, `engram lvs ...`, a characterisation run). If something cannot be verified
   yet, say so and name the milestone that will make it verifiable.
2. **Sign-off or it does not count.** A generated macro is "done" only when it is DRC-clean in
   Magic `drc(full)` (and the KLayout deck from M4), LVS-clean in netgen, and its Liberty and
   Verilog views agree with SPICE of the extracted layout within the ADR 0004 budget.
   Waivers (foundry bitcell rules, ADR 0001) are listed in `waivers/` and reviewed like code.
3. **Modelled, not measured.** There is no silicon. Every reported number says it comes from
   SPICE on extracted layout, at which corner, and with which model files.
4. **Baselines are honest.** OpenRAM, DFFRAM and fakeram results are built by committed
   scripts on the same requests and checked with the same harness. Never tune to win a table.
5. **Deterministic outputs.** Same request + same tool versions = byte-identical GDS/LEF/Liberty.
   Reference macros under `macros/` are committed; regenerating one is a reviewed change.
6. **Credit prior art.** Where an idea or cell comes from OpenRAM, SRAM22, DFFRAM or the
   SkyWater library, the code comment and the docs say so.

## Code standards

- Python 3.11+, `pytest -q` from the repo root. Tests that need Magic/netgen/the PDK are marked
  `eda` and skip when `engram env` reports a missing tool (`scripts/toolchain.sh` installs them).
- No magic numbers in generators: geometry comes from `engram/tech/sky130A.json` and leaf-cell
  data, pins sit on the routing grid of their layer (ADR 0003).
- Units: micrometres for geometry, seconds/farads/volts in characterisation internals; Liberty
  views state their own units.

## Branch / PR discipline

- Never commit directly to `main`. One milestone or one logical change per PR.
- PR description: what changed, **Verify command**, ADRs touched, milestone (docs/PLAN.md sec. 7).
- Red CI never merges. Commit messages explain *why*.
