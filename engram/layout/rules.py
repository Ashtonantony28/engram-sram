"""SKY130 layout rules used by Engram's own leaf-cell generators (micrometres).

Values are the SkyWater periphery design rules (skywater-pdk docs, "Periphery Rules"),
the same ones Magic's sky130A.tech drc(full) encodes; rule names are given so a reader can
look each up. Leaf cells are signed off by Magic drc(full) and KLayout, so a wrong value
here shows up as a DRC error, never silently."""

GRID = 0.005

DIFF_W = 0.15        # difftap.1
DIFF_S = 0.27        # difftap.3
TAP_ENC_LICON_1 = 0.12  # licon.7 tap enclosure of licon, one direction
POLY_W = 0.15        # poly.1a
POLY_S = 0.21        # poly.2
POLY_DIFF_S = 0.075  # poly.4  poly (not gate) to diff
DIFF_EXT = 0.25      # poly.7  diff extension beyond gate
POLY_EXT = 0.13      # poly.8  gate extension beyond diff
LICON = 0.17         # licon.1
LICON_S = 0.17       # licon.2
DIFF_ENC_LICON = 0.04    # licon.5a
DIFF_ENC_LICON_1 = 0.06  # licon.5c (one direction)
POLY_ENC_LICON = 0.05    # licon.8
POLY_ENC_LICON_1 = 0.08  # licon.8a (one direction)
LICON_GATE_S = 0.055     # licon.11 diff licon to gate
PLICON_DIFF_S = 0.19     # licon.14 poly licon to diff
PLICON_PDIFF_S = 0.235   # licon.9 + psdm.5a: poly licon to p-diff (psdm spacing)
NPC_ENC_PLICON = 0.10    # licon.15
NPC_W = 0.27             # npc.1
LI_W = 0.17          # li.1
LI_S = 0.17          # li.3
LI_ENC_LICON_1 = 0.08    # li.5 (one direction)
LI_AREA = 0.0561     # li.6
MCON = 0.17          # ct.1
MCON_S = 0.19        # ct.2
M1_W = 0.14          # m1.1
M1_S = 0.14          # m1.2
M1_ENC_MCON = 0.03       # m1.4
M1_ENC_MCON_1 = 0.06     # m1.5 (one direction)
M1_AREA = 0.083      # m1.6
VIA = 0.15           # via.1a
VIA_S = 0.17         # via.2
M1_ENC_VIA = 0.055       # via.4a
M1_ENC_VIA_1 = 0.085     # via.5a
M2_W = 0.14          # m2.1
M2_S = 0.14          # m2.2
M2_ENC_VIA = 0.055       # m2.4
M2_ENC_VIA_1 = 0.085     # m2.5
M2_AREA = 0.0676     # m2.6
NWELL_W = 0.84       # nwell.1
NWELL_S = 1.27       # nwell.2a
NWELL_ENC_PDIFF = 0.18   # difftap.8
NWELL_NDIFF_S = 0.34     # difftap.9
NWELL_ENC_NTAP = 0.18    # difftap.10
SDM_ENC_DIFF = 0.125     # nsd.5a / psd.5a
SDM_W = 0.38         # nsd.1 / psd.1
SDM_S = 0.38         # nsd.2 / psd.2


def snap(v: float) -> float:
    """Round to the 5 nm manufacturing grid."""
    return round(round(v / GRID) * GRID, 4)


def snap_up(v: float) -> float:
    import math

    return round(math.ceil(v / GRID - 1e-9) * GRID, 4)
