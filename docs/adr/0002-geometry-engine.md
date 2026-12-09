# 0002: Leaf cells in Magic, assembly in Python (gdstk), sign-off in Magic/netgen/KLayout

- Status: Accepted
- Date: 2026-12-09

## Context
The compiler must tile, route and power leaf cells for any request, and every result must be
checkable with open tools in a 4-core cloud container. Fulcrum OTA already uses Magic + netgen
+ ngspice on SKY130 in this environment.

## Decision
Hand-drawn leaf cells live as Magic `.mag` sources (exported to GDS) with SPICE netlists.
Assembly (placement, routing, pins, power) is Python writing GDS through gdstk, plus the
netlist objects needed for LVS. Sign-off: Magic `drc(full)`, the PDK KLayout deck (from M4),
netgen LVS, Magic extraction for PEX. No Cadence dependency (an optional Spectre cross-check
is plan decision D7).

## Consequences
- One Python process owns geometry and connectivity, so the schematic netlist for LVS is
  generated from the same objects as the layout.
- Magic remains the reference reader of our GDS; anything Magic cannot read cleanly is a bug.

## Alternatives considered
- Extending OpenRAM's generator: large inherited code base, harder to make a differentiated
  claim. - KLayout Python as the primary engine: workable, but Magic is the SKY130 reference
  for DRC/extraction and the leaf cells are drawn there.
