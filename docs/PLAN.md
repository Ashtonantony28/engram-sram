# Engram: an open SKY130 SRAM memory compiler you can sign off

**Status:** APPROVED 2026-12-08 with the recommendations in sec. 12 (D1-D7). **M0 done 2026-12-09** (local repo + `engram.bundle` here; results in the repo at `docs/results/m0-baselines.md`). GitHub repo not created yet. DFFRAM baseline blocked (sec. 9.1).
**Date:** 2026-12-07, revised 2026-12-08 after fact-check and spike
**Working name:** Engram (a memory trace in the brain; rename freely)

---

## 1. The one-paragraph pitch

Real chips get their memories from a **memory compiler**: you ask for "512 words x 64 bits", and a program supplied by the foundry or an IP vendor (TSMC, Arm Artisan, Synopsys, etc.) assembles a carefully tuned SRAM layout from hand-drawn leaf cells and hands back everything the digital flow needs: GDS layout, an abstract LEF for place-and-route, Liberty timing/power tables, a Verilog model and a datasheet. Those compilers are commercial and closed. Engram is an open compiler for the open SkyWater SKY130 PDK that does the same job end to end, and that is built around the part open efforts are weakest at: **proving the outputs are right**. Every generated macro is DRC- and LVS-clean in two independent decks, its Liberty file is checked against SPICE of the extracted layout, its Verilog model is checked against the same SPICE vectors, and it is dropped into a real OpenROAD/OpenLane flow and routed before it counts as done. The headline result is a 512 x 64 macro (4 KB) with a datasheet, plus an honest comparison against OpenRAM, DFFRAM and fakeram on the same sizes, and real macros fed back into MacroMind and a Vortex-V cache.

## 2. How a real memory compiler works (short primer)

```
  request: words=512, bits=64, mux=4, ports=1RW, wmask=8
                         |
   choose organisation:  rows = words / mux = 128,  columns = bits * mux = 256
                         |
   tile leaf cells:      bitcell array 128 x 256 (+ straps, taps, edge/dummy cells)
                         row decoder + wordline drivers      (left)
                         precharge, column mux, sense amps,
                         write drivers + byte mask            (bottom)
                         control: input flops, clock gen,
                         replica bitline -> sense-enable timing (corner)
                         |
   route + power:        channel routing between blocks, pins on the grid, power rings/straps
                         |
   outputs:              GDS, LEF, Liberty (per PVT corner), Verilog, SPICE/CDL, datasheet
```

The leaf cells are designed once by hand (that is the analog work); the compiler is the program that sizes, tiles, routes and characterises them for any requested size. The hard parts are the **sense amplifier and its self-timed control** (fire too early and you read the wrong value; too late and the macro is slow) and **characterisation** (turning hundreds of SPICE runs into trustworthy timing tables).

## 3. Prior art and where Engram fits

| Project | What it is | Outputs | Strengths | Gaps Engram targets |
|---|---|---|---|---|
| **OpenRAM** (VLSIDA, UCSC; BSD-3; v1.2.50 on GitHub/PyPI Oct 2026) | Full Python SRAM compiler; SKY130 + FreePDK45 + SCMOS | GDS, LEF, Liberty, Verilog, SPICE | Mature; silicon-verified 1 KB dual-port macro on SKY130; ships a ready 512 x 64 1RW SKY130 config (`sky130_sram_4kbyte_1rw_64x512_8`), so the flagship comparison is like for like | Large, generic code base; its first SKY130 test chip measured slower than simulation (partly slow test-chip I/O); pin access in OpenROAD was flagged as a risk in MacroMind's plan; no published Liberty-vs-SPICE error budget per macro |
| **bsg_fakeram / fakeram45** (Bespoke Silicon Group) | Black-box generator from a JSON spec, CACTI estimates | LEF + Liberty only, no layout | What ORFS and MacroMind use today on NanGate45; TILOS also uses it for SKY130HD | No real layout or transistor behaviour: area, pins and timing are guesses |
| **DFFRAM** (AUCOHL / Efabless) | Standard-cell RAM compiler (flip-flop or latch cells), OpenROAD-routed | GDS, LEF, timing, Verilog | Silicon-proven latch version on sky130A; robust, fully digital | Standard cells are several times less dense than a 6T bitcell; published configurations go up to 2,048 words of 32 bits |
| **SRAM22** (UC Berkeley, Substrate framework, Rust) | 6T SRAM generator for SKY130 | GDS, LEF, Liberty, Verilog | Clean generator architecture; used in Berkeley RISC-V chips | Verification and characterisation need proprietary tools / BWRC access; small community |
| Commercial (TSMC, Arm Artisan, Synopsys) | Foundry-tuned compilers | Everything, plus silicon data | Silicon-correlated | Closed, NDA, not available to students |

**Differentiated scope (what makes this more than "OpenRAM again"):**

1. **Sign-off loop as a feature.** Each compile ends with an automatic report: two-deck DRC (Magic + KLayout), netgen LVS, Liberty-vs-SPICE correlation (target: STA delay within 5% of extracted SPICE), Verilog-vs-SPICE vector equivalence, and a routed test design in OpenROAD with zero pin-access errors. OpenRAM does parts of this; nobody publishes it per macro.
2. **Yield-aware self-timing.** Monte Carlo of the bitcell read current and sense-amp offset sets the replica-bitline delay, so the datasheet states the timing margin and the assumed sigma, not just a typical delay.
3. **Place-and-route-friendly abstracts.** Pins on the routing grid on one or two layers, clean obstructions, power straps that line up with the OpenROAD PDN; tested by actually routing the macro (pin access was a listed risk in MacroMind's plan).
4. **fakeram-compatible drop-in.** Same pin names and JSON request format as bsg_fakeram, so any ORFS design (including MacroMind's) can swap a fake macro for a real one and measure the difference. That "how wrong is fakeram?" experiment is a result nobody has published for SKY130.
5. **Organisation explorer.** For one request (words x bits) it compiles the legal organisations (column mux 1/2/4/8, 1 or 2 banks) and prints the area / delay / energy Pareto, which is how real compiler datasheets are used.

## 4. Goals and non-goals

### Goals
- **G1** Single-port (1RW) synchronous 6T SRAM compiler for SKY130, words 16 to 4,096, bits 8 to 128, column mux 1/2/4/8, optional byte write mask. Flagship macro: **512 x 64**.
- **G2** Outputs per macro: GDS, abstract LEF, Liberty NLDM (tt/ss/ff corners at stated V and T), Verilog behavioural model + blackbox stub, SPICE/CDL netlist, JSON metadata, Markdown/HTML datasheet.
- **G3** Every generated macro in the regression sweep is DRC-clean (Magic and KLayout decks) and LVS-clean (netgen).
- **G4** Post-layout functional proof: march test in SPICE on small macros; critical-path read/write on the 512 x 64 using a validated reduced ("trimmed") netlist.
- **G5** Liberty validated against SPICE within a stated error budget; Verilog model validated against SPICE vectors.
- **G6** Integration: the macro is placed and routed inside an ORFS sky130hd and an OpenLane 2 design with zero DRC and pin-access errors, with OpenSTA using the Liberty.
- **G7** Honest benchmark report versus OpenRAM, DFFRAM and fakeram on the same sizes; MacroMind and Vortex-V case studies.

### Non-goals (v1)
- Multi-port memories (1R1W, 2RW), ROM, CAM, register-file compiler: stretch only.
- Other PDKs (GF180, IHP SG13G2): stretch, behind a tech-abstraction layer from day one.
- ECC, redundancy/repair, BIST: noted in the datasheet as missing.
- Silicon. All results are **modelled** (SPICE on extracted layout), never "measured", unless a tapeout happens (decision D5).

## 5. Architecture

```
engram/
  spec/         request schema (fakeram-compatible JSON + extras), sky130 tech file (layers, rules, grids)
  leaf/         hand-drawn leaf cells (Magic .mag -> GDS) + their SPICE netlists:
                bitcell (+ strap, tap, edge, dummy), precharge, column mux, sense amp,
                write driver + mask, wordline driver, decoder gates, replica column, control flops
  gen/          Python generators (gdstk geometry + netlist objects)
                  plan.py      organisation (rows, cols, mux, banks) + sizing (driver strength from load)
                  array.py     bitcell tiler with mirroring, straps, edge rings
                  periph.py    decoder, drivers, column periphery, control block
                  route.py     deterministic channel/river routing, pin placement on grid
                  power.py     rings + straps aligned to the OpenROAD PDN pitch
  views/        writers: GDS, LEF (abstract + OBS), Verilog, CDL/SPICE, Liberty, datasheet
  verify/       drc (magic, klayout), lvs (netgen), pex (magic ext2spice), spice (ngspice harness),
                trim (reduced netlist builder), vectors (Verilog <-> SPICE equivalence)
  char/         characterisation engine: arcs, bisection for setup/hold, slew x load tables,
                power/leakage, corners, cache + resume of missing points
  integ/        ORFS + OpenLane 2 test designs, fakeram swap scripts, memory mapper
  explore/      organisation sweep -> Pareto report
  baselines/    scripts that build OpenRAM, DFFRAM and fakeram macros for the same requests
```

**Key technical choices (each becomes an ADR):**
- **Bitcell:** SkyWater's foundry SRAM bitcell from `sky130_fd_bd_sram` (dense and silicon-proven, used by OpenRAM; pinned to the same VLSIDA fork commit OpenRAM uses, `fc63b12`) is drawn to foundry SRAM-specific rules. Magic's sky130A deck has SRAM-core rules (e.g. li.c1/li.c2, core diff/tap.2), but the 2026-12-08 spike showed the cell checked **on its own** reports violations in about 29 rule categories (well taps, latch-up distance, li width/spacing, licon overlaps), as expected for a cell that is only legal inside an array with its strap/edge cells. So the array must be checked in context, with an explicit, reviewed waiver list. Fallback: an Engram logic-rule 6T cell that passes the standard deck but is larger. Decision D2.
- **Periphery cells:** the same library also contains OpenRAM's SKY130 leaf cells (sense amp, write driver, DFF, decoder NANDs). Engram draws its own periphery (that is the design work), uses these as references and fallbacks, and credits them wherever reused.
- **Geometry engine:** leaf cells hand-drawn in Magic (the same tool Fulcrum OTA uses); assembly in Python with gdstk; final DRC/LVS/extraction in Magic, netgen and KLayout. No Cadence dependency.
- **Self-timing:** replica bitline sized from Monte Carlo (bitcell read current at -kσ, sense-amp offset at +kσ, k stated per corner).
- **Characterisation scale:** full-array SPICE of 32 Kbit post-layout is infeasible on 4 cores, so the "trimmed netlist" method (keep the accessed row/column and the replica, replace the rest with extracted RC loads) is used, and validated against full-netlist SPICE on a 64 x 16 macro (target: within 3%).

## 6. Verification plan (the core of the project)

| Layer | Check | Tool | Gate |
|---|---|---|---|
| Leaf cells | DRC, LVS, extraction | Magic, KLayout, netgen | 0 errors, both decks (foundry bitcell: checked in array context against a reviewed waiver list) |
| Bitcell | Hold/read static noise margin (butterfly), write margin, read current; 1,000-run Monte Carlo per corner | ngspice + sky130 mismatch models | Margins tabulated; read-disturb-free at ss/ff and -40/125 °C |
| Sense amp | Offset Monte Carlo, resolve time vs bitline swing | ngspice | Required swing at kσ sets replica timing |
| Generated macro | DRC (2 decks), LVS, PEX across a 12-config sweep incl. 512 x 64 | Magic, KLayout, netgen | All clean; CI runs the 3 smallest |
| Function | March C- in SPICE on 16 x 8 and 64 x 16 extracted; critical-path read/write on 512 x 64 trimmed | ngspice | Every read returns the written value at all corners |
| Trimmed vs full | Delay comparison on 64 x 16 | ngspice | Within 3% |
| Liberty | Setup, hold, clk-to-q, min pulse width, pin caps, leakage, read/write energy; 7 x 7 slew x load tables; `read_liberty` in OpenROAD/OpenSTA and Yosys | own char engine | STA path delay vs SPICE within 5%; libs parse cleanly |
| Verilog model | cocotb tests vs a Python golden memory; the same vector file replayed in SPICE (PWL stimulus) and compared bit by bit | cocotb, Icarus/Verilator, ngspice | Bit-exact on all vectors (the golden-model habit from Vortex-V) |
| Integration | ORFS sky130hd + OpenLane 2 wrapper with 1-4 macros: place, route, DRC, STA | OpenROAD, OpenLane 2 | 0 routing DRC, 0 pin-access errors, timing met at the stated clock |
| Baselines | Same requests built with OpenRAM, DFFRAM, fakeram; area, delay, energy | their own flows | Table with sources; differences explained, not tuned away |

## 7. Milestones

Durations assume part-time with Claude doing most implementation; rough.

| # | Milestone | Deliverable | Verify command (planned) | Exit gate | Est. |
|---|---|---|---|---|---|
| M0 | Repo, toolchain, baselines | Toolchain script (volare SKY130, Magic + netgen from source, ngspice, KLayout, OpenROAD/ORFS, OpenLane 2, OpenRAM from pip), CI, ADRs 0001-0004, request schema; OpenRAM + fakeram + DFFRAM reference macros for 512 x 64 (or nearest) | `make toolchain && pytest -q && make baselines` | Our DRC/LVS harness reproduces OpenRAM's clean result on its own macro | 1-2 wk |
| M1 | Bitcell + array | Bitcell analysis report (SNM, write margin, MC); array tiler with straps/edges | `make cell-report && engram gen-array 64x64 --check` | 64 x 64 array DRC/LVS clean | 2 wk |
| M2 | Column + row periphery | Precharge, mux, sense amp, write driver + mask, decoder, wordline driver; per-cell SPICE tests | `pytest -q tests/leaf` | Every leaf DRC/LVS clean; sense-amp offset MC report | 3 wk |
| M3 | Control + self-timing | Input flops, clock generator, replica bitline, sense enable; schematic-level SPICE of 16 x 8 and 512 x 64 | `engram sim --cfg 512x64 --schematic` | Correct read/write at all corners at schematic level | 2-3 wk |
| M4 | Assembly, routing, power, LEF | Full macro generator; abstract LEF writer | `engram compile 512x64 && engram check 512x64` | 12-config sweep DRC/LVS clean | 3 wk |
| M5 | Post-layout function | PEX, trimmed-netlist builder + validation, march test, Verilog model + cocotb + vector equivalence | `engram verify 512x64 --post` | Gates in sec. 6 rows "Function", "Trimmed", "Verilog" | 2-3 wk |
| M6 | Characterisation + Liberty + datasheet | Char engine with cache/resume, 3 corners, Liberty, datasheet | `engram char 512x64 --corners tt,ss,ff && engram libcheck 512x64` | STA vs SPICE within 5% | 3 wk |
| M7 | Flow integration | ORFS + OpenLane 2 test designs, fakeram-compatible swap, memory mapper (logical memory -> physical macros) | `make -C integ orfs CFG=512x64` | Routed, 0 DRC, 0 pin-access errors, timing met | 2 wk |
| M8 | Explorer + benchmarks + case studies | Pareto explorer; report vs OpenRAM/DFFRAM/fakeram; MacroMind SKY130 fakeram-vs-real experiment; **acceptance target A1 (below)** | `engram explore 512x64 && make report` | Every number regenerable from one command; A1 table published | 3 wk |
| M9 | Write-up + media | README, datasheet gallery, layout renders, study guide; stretch items below | `make docs` | Published docs + demo media | 1 wk |

Total: roughly 5 to 6 months part-time. **M0-M6 alone is a complete, credible compiler** (one size family, signed off); M7-M8 is where it plugs into your other projects.

**Acceptance target A1 (added 2026-12-09 from the cross-project links analysis).** Once signed-off macros exist (LEF, Liberty, GDS, Verilog; in this plan that is after M4-M6, not M2), generate Engram macros at the shapes the user's chips actually need, and swap them in through an Engram config switch:
- **Vortex-V on SKY130:** its 16 KiB RAM, today built from 16 OpenRAM 64 x 256 tiles, in the design being built by the thread "Harden Vortex-V on sky130 with MacroMind".
- **SpikeMesh:** its 8 KB of synapse weights, today 8 OpenRAM tiles, in MacroMind's SpikeMesh design.
- Deliverable: a table per design comparing OpenRAM vs Engram on macro count, die area, GRT wirelength, WNS and power, all from the MacroMind/ORFS harness, with the same flow settings and seeds. Fewer, larger Engram macros are allowed where the explorer shows they win; the table says which shapes were used.


**Scope extension E1-E4 (added 2026-12-09 at the user's request to raise the ambition; committed scope, not stretch).** These are features commercial memory compilers ship:
- **E1 Register-file mode with automatic crossover.** For small requests, generate a standard-cell (sky130_fd_sc_hd latch/flop) register file in the DFFRAM style, signed off with the same harness. `engram compile` picks SRAM or RF from a measured area/delay/energy crossover table, as vendors do. Lands with M7 (needs the flow), crossover table in M8.
- **E2 1R1W dual-port.** A separate read port (8T cell from logic-rule devices, ADR 0001 fallback path, or a time-multiplexed 6T double-pumped variant if 8T density is poor). Target users: Vortex-V's register file and SpikeMesh's concurrent spike/weight access. Lands after M6 as M6b.
- **E3 BIST and ECC.** Optional March C- memory BIST controller (RTL + hardened with the macro or beside it) and optional SECDED ECC (Hsiao code) that widens the array and adds encode/decode logic; Verilog model and cocotb tests cover error injection. Lands with M5 (Verilog/cocotb) and M7 (hardening).
- **E4 Array-level yield.** Extend M1's 3-sigma Monte Carlo to the ~5-6 sigma per cell a 64 Kbit array needs, using importance sampling (mean-shift) checked against brute-force MC at 3-4 sigma; report read/write failure probability and array yield vs VDD (minimum VDD). Lands with M3/M6.

**Stretch (after M8, each needs your OK):** a second PDK (GF180MCU or IHP SG13G2), a small macro on a Tiny Tapeout shuttle (D5).

## 8. Links to your other projects

- **MacroMind** (macro placement): today it uses fakeram45 on NanGate45, and sky130 was kept secondary partly because OpenRAM macro pin access was a listed risk. Engram gives it real, routable SKY130 macros in many sizes, and the M8 experiment answers how much placement and routed PPA change when fake macros become real ones. Its harness (ORFS runner + PPA JSON) is reused directly for M7.
- **Vortex-V** (RV64 OoO core): its RTL memories (caches and other large arrays) are mapped through the M7 memory mapper onto Engram macros, and a cache slice is hardened in ORFS sky130hd as an ASIC case study. RTL is untouched; the wrapper lives in Engram's repo unless you say otherwise.
- **Fulcrum OTA** (SKY130 analog layout): same Magic / netgen / ngspice / volare flow, same corner and Monte Carlo harness. The sense amplifier and replica timing are the analog heart of Engram, so this is the natural next step from Fulcrum.
- **NanoXL accelerator, SpikeMesh, Confluence SoC**: their weight/activation buffers and synapse memories become candidate macros for any future ASIC version; the explorer gives area/power numbers for those sizes.
- **OpenROAD PR #12395**: you already know the OpenROAD code base; any LEF/pin-access issues found in M7 could turn into upstream issues or PRs.

## 9. Tools and compute (cloud container only)

All open source, all in the container; nothing runs on your laptop.

| Need | Tool |
|---|---|
| PDK | SKY130A open_pdks build `0fe599b` from direct volare release tarballs (`common`, `sky130_fd_sc_hd`), because the GitHub API that `volare` calls is refused by the container proxy; Magic expects the symlink `~/.volare/volare/sky130/build/<hash> -> ~/pdk`. `sky130_fd_bd_sram` is not in those tarballs: clone it (OpenRAM's pinned fork) |
| Layout / DRC / extraction | Magic 8.3.711 (built from source in ~3 min; apt has 8.3.105, too old), KLayout 0.28.16 (apt; PDK ships `sky130A.lydrc` and `sky130A_mr.drc` decks), gdstk |
| LVS | netgen (built from source; apt 1.5.133 is old) |
| SPICE | ngspice 42 (apt; Xyce optional if parallel speed is needed) |
| Digital flow | OpenROAD / ORFS (MacroMind already extracts it from the mirror.gcr.io image), OpenLane 2, Yosys, OpenSTA |
| RTL verification | Icarus Verilog / Verilator, cocotb |
| Baselines | OpenRAM from a source checkout pinned to v1.2.50 (pip on Python 3.13 resolves only 1.2.48); its `make sky130-install` also wants one `skywater-pdk` std-cell file (`dlxtn_1`), shimmed from open_pdks. DFFRAM, bsg_fakeram |
| Language | Python 3.11+, pytest |

### 9.1 Feasibility spike (2026-12-08)

Done in the cloud container to check the plan before approval. Worked: PDK download (sec. 9 route), Magic 8.3.711 and netgen built from source, ngspice 42 and KLayout 0.28.16 from apt, OpenRAM v1.2.50 source with its SKY130 cell libraries installed (260+ cells each in gds/mag/sp/maglef), the foundry bitcell loaded and DRC-checked in Magic (result above in sec. 5). An OpenRAM compile was first paused by the container's safety check; after your approval (2026-12-09) M0 ran OpenRAM for 1 KB and 512 x 64. DFFRAM could not be built: its Nix flake downloads GitHub archives that the container proxy refuses. Disk and cores are fine (4 cores, ~60 GB free).

**Compute estimate:** the container has 4 cores and no GPU, which is fine: nothing here needs a GPU. Characterising one macro at 3 corners with 7 x 7 tables is several hundred trimmed-netlist transients at roughly 10-60 s each, so about 2-6 hours per macro; Monte Carlo runs are similar. Long jobs checkpoint and `--fill` only the missing points, because container restarts kill long sims (lesson from Fulcrum). Full-sweep characterisation runs overnight. No paid cloud is needed.

## 10. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Foundry bitcell's SRAM-specific rules clash with Magic or KLayout decks (confirmed on the standalone cell in the spike) | High | Medium | Settle it in M0/M1: check OpenRAM's own SKY130 array in context, then ours on a 64 x 64 array before any periphery; reviewed waiver list; logic-rule 6T fallback (D2) |
| Sense amp / self-timing is hard to get robust across corners | High | High | Monte Carlo-driven replica sizing; start at schematic level (M3) before layout; Fable 5.2 reserved for this debugging per your model policy |
| SPICE runtime on 4 cores | Medium | Medium | Trimmed netlists validated against full ones; cache + resume; overnight runs |
| LEF/pin access fails in OpenROAD | Medium | High | Pins on grid from the start; M7 routes a real design as a gate, not an afterthought |
| Looks derivative of OpenRAM | Medium | High | The differentiators in sec. 3; head-to-head numbers on the same requests; credit OpenRAM's leaf cells/ideas wherever reused |
| Characterisation numbers look precise but are unproven | Medium | Medium | Everything labelled "modelled from extracted SPICE"; error budget published; silicon only via D5 |
| Scope creep (dual-port, other PDKs, ECC) | Medium | Medium | Non-goals explicit; stretch items need your sign-off |
| Container tool rebuilds (Magic/netgen/PDK) each new session | High | Low | One idempotent `make toolchain` script plus a cached tarball in project files |
| Container safety checks pause running downloaded EDA code (seen with OpenRAM in the spike) | Medium | Low | Ask once for approval to run pinned third-party EDA tools; pin versions and checksums |

## 11. Repo layout (proposed)

```
engram-sram/
  engram/        spec/ leaf/ gen/ views/ verify/ char/ integ/ explore/
  leaf_cells/    Magic .mag sources + SPICE netlists
  baselines/     OpenRAM / DFFRAM / fakeram build scripts (outputs not committed)
  macros/        a small set of committed reference macros (16x8, 64x16, 512x64) + datasheets
  integ/         ORFS + OpenLane 2 configs and wrapper RTL
  docs/          PLAN.md, ADRs, primer, reports, datasheets
  tests/
```

Same discipline as your other repos: CLAUDE.md, ADRs for hard choices, a Verify command per PR, committed fixtures regenerated only as reviewed changes, red CI never merges.

## 12. Decisions for you

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | What kind of compiler | (a) Full custom 6T compiler with the sign-off loop (this plan); (b) a verification/characterisation/integration layer on top of OpenRAM-generated macros (lower risk, less design work); (c) a standard-cell RAM compiler like DFFRAM | **(a)**: it is the real "how chips get memories" skill and the most interview-worthy; (b) remains the fallback if the sense amp stalls |
| D2 | Bitcell | (a) SkyWater foundry SRAM bitcell (dense, silicon-proven, special rules); (b) own logic-rule 6T cell (clean with standard decks, larger) | **(a)**, with (b) as the fallback if M1 shows deck problems we cannot resolve cleanly |
| D3 | Port types for v1 | (a) 1RW only; (b) 1RW + 1R1W | **(a)**; dual-port is a stretch |
| D4 | Size range for v1 | (a) 16-4,096 words x 8-128 bits, mux 1/2/4/8, flagship 512 x 64; (b) only 512 x 64 | **(a)**; a compiler that makes one size is a layout, not a compiler |
| D5 | Silicon | (a) Simulation only; (b) later put a small macro (e.g. 64 x 16 plus a test wrapper) on a Tiny Tapeout SKY130 shuttle (roughly €70 per tile plus a dev kit, check the live calculator) | **(a)** for now; revisit after M6, since real silicon would turn "modelled" into "measured" |
| D6 | Repo | New public repo, e.g. `engram-sram`, that you create (`gh repo create Ashtonantony28/engram-sram --public`); until then work lives in the container with a bundle backup here | **New public repo** |
| D7 | Cadence cross-check | Optional: at the Queen's lab (CMC licence), run the sense amp and bitcell in Spectre and compare with ngspice, as Fulcrum's lab guide does | **Optional, after M3**; nice for the résumé, not required |

## 13. First steps after approval

1. You create the repo (D6); M0 needs your OK to run third-party EDA tools (OpenRAM etc.) in the container. Until then: container repo + `/mnt/project-files/project-plans/memory-compiler/engram.bundle` backup.
2. M0 in one thread: toolchain script, baselines, ADR 0001 (bitcell), 0002 (geometry engine), 0003 (pin/LEF conventions), 0004 (characterisation method).
3. M1-M3 sequentially (analog-heavy, one thread); M4-M6 next; M7-M8 can run alongside the MacroMind and Vortex-V threads.

## 14. Key references

- Guthaus et al., "OpenRAM: An Open-Source Memory Compiler", ICCAD 2016; OpenRAM docs and SKY130 test-chip results (ISCAS 2023, DOI 10.1109/iscas46773.2023.10181379); github.com/VLSIDA/OpenRAM.
- SkyWater `sky130_fd_bd_sram` cell library (github.com/google/skywater-pdk-libs-sky130_fd_bd_sram).
- DFFRAM: github.com/AUCOHL/DFFRAM.
- bsg_fakeram: github.com/bespoke-silicon-group/bsg_fakeram; TILOS MacroPlacement SKY130HD FakeStack enablement.
- R. Kumar, "A Composable Mixed-Signal Generator Framework with Applications to an SRAM Compiler" (Substrate / SRAM22), UC Berkeley EECS-2023-137.
- Amrutur and Horowitz, "A Replica Technique for Wordline and Sense Control in Low-Power SRAMs", JSSC 1998.
- Seevinck, List, Lohstroh, "Static-Noise Margin Analysis of MOS SRAM Cells", JSSC 1987.
- Rabaey, Chandrakasan, Nikolić, *Digital Integrated Circuits*, ch. 12 (memories); Weste and Harris, *CMOS VLSI Design*, ch. 12.
- Tiny Tapeout shuttle and pricing pages (tinytapeout.com).
