"""Fingerprint the foundry-cell placement of an OpenRAM-generated array GDS.

Usage: python scripts/openram_array_fingerprint.py ARRAY.gds TOPCELL ROWS COLS > fixture.json
(ROWS x COLS is the equivalent Engram core size, recorded for the test.) The committed
fixture tests/fixtures/openram_1kb_array.json came from OpenRAM v1.2.50's
sky130_sram_1kbytes_1rw_32x256_8 capped_replica_bitcell_array (64x128 data + spare row and
column = 65x129)."""

import json
import sys

import gdstk

from engram.gen.fingerprint import fingerprint, gds_items

gds, top, rows, cols = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
lib = gdstk.read_gds(gds)
cell = next(c for c in lib.cells if c.name == top)
fp = fingerprint(gds_items(cell))
fp.update(source=f"OpenRAM v1.2.50 {top}", rows=rows, cols=cols)
print(json.dumps(fp, indent=1))
