"""Row decoder + wordline driver slice, pitch-matched to one bitcell row (1.58 um).

One cell per array row: a NAND2 of two predecoded lines followed by a wide inverter that
drives the wordline (wl = a & b). The wordline enable is folded into one of the
predecoders (all its outputs low when wl_en is low), so a NAND2 per row covers up to
two 4-to-16 predecoders, i.e. 256 rows per bank. The topology is the textbook one used by
OpenRAM's wordline driver (pnand2 + pinv); the layout is Engram's.

Drawn in an upright frame where the slice is ROW_H wide (x) and as tall as it needs (y):
like a standard cell turned on its side, the gates' poly runs along y through both device
types, so every device stays 1.15 um wide whatever its W (W grows along y). The assembler
rotates the slice by 90 degrees so y becomes the row direction, and mirrors every other
copy exactly as the bitcell rows are mirrored (ADR 0005). Everything keeps half the
relevant spacing from the x = 0 and x = ROW_H edges, so mirrored neighbours are DRC-clean.

Bottom to top (upright frame):
  gnd rail (p-tap, met1) | NAND nmos (series) | gate pads a, b | NAND pmos (parallel) |
  vdd rail (n-tap, met1) | INV pmos | gate pad z | INV nmos | gnd rail (p-tap, met1)
Inputs a and b enter at the bottom edge on met2; wl leaves at the top edge on met2; the two
gnd rails are joined by a met2 strap at the left so the cell has one gnd net.
"""

from __future__ import annotations

from engram.gen.array import ROW_H

from . import rules as R
from .cell import Cell, Rect
from .contacts import mcon, tap, via1
from .mos import mos

DEV_W = R.snap(2 * 0.285 + 2 * 0.15 + 0.28)  # nf=2 device, all regions contacted: 1.15
OX = R.snap((ROW_H - DEV_W) / 2)               # device x origin (centred)
# met2 columns (x centres): gnd strap, input a, wordline, input b, NAND output z
X_GND, X_A, X_WL, X_B, X_Z = 0.20, 0.59, 0.79, 0.99, 1.38
TAP_H = 0.34
RAIL_X0, RAIL_X1 = 0.0, ROW_H


def _rail(c: Cell, y0: float, kind: str, net: str) -> tuple[float, object]:
    """Tap row + full-width met1 rail; returns (top y, tap li strip)."""
    y1 = R.snap(y0 + TAP_H)
    tx0, tx1 = R.NWELL_ENC_NTAP, R.snap(ROW_H - R.NWELL_ENC_NTAP)
    tap(kind, tx0, y0, tx1, y1, c)
    li = c.add("li1", tx0, R.snap((y0 + y1) / 2 - R.LICON / 2), tx1,
               R.snap((y0 + y1) / 2 + R.LICON / 2))  # full-width strip: no li notches
    rail = c.add("met1", RAIL_X0, y0, RAIL_X1, y1)
    for x in (0.40, 0.79, 1.18):
        mcon(c, x, li.cy)
    c.pin(net, rail)
    return y1, li


def wl_driver(w_nand_n: float = 1.5, w_nand_p: float = 1.5, w_inv_n: float = 3.0,
              w_inv_p: float = 6.0, name: str = "engram_wl_driver") -> Cell:
    """Inverter W is per finger (two fingers): defaults give Wn = 6 um, Wp = 12 um,
    sized for 256 columns (docs/results/m2-periphery.md)."""
    c = Cell(name)
    sp = R.DIFF_S  # diff to opposite-type tap

    # ---- bottom gnd rail ---------------------------------------------------------
    y = 0.10
    y, gli0 = _rail(c, y, "p", "gnd")


    # ---- NAND2 nmos: gnd -a- n1 -b- z ---------------------------------------------
    yn0 = R.snap(y + sp)
    nn = mos("n", w_nand_n, nf=2, sd=["gnd", "n1", "z"], g=["a", "b"], b="gnd", gate="none")
    c.merge(nn, OX, yn0, rename={"gnd": "gnd", "n1": "n1", "z": "z", "a": "a", "b": "b"},
            prefix="nn_")
    yn1 = R.snap(yn0 + w_nand_n)
    s0 = c.terminals["nn_sd0"]
    c.add("li1", s0.x0, gli0.y1 - 0.01, s0.x1, s0.y0 + 0.01)  # source to the tap

    # ---- gate pads a (low) and b (high) in the gap --------------------------------
    pad = {}
    lic_a = R.snap(yn1 + R.DIFF_ENC_LICON + R.LI_S)  # pad li clears the sd li tops
    lic_b = R.snap(lic_a + R.LICON + 2 * R.POLY_ENC_LICON_1 + 0.15)
    for k, (net, ly) in enumerate((("a", lic_a), ("b", lic_b))):
        g = c.terminals[f"nn_gate{k}"]
        gx = R.snap((g.x0 + g.x1) / 2)
        lx0 = R.snap(gx - R.LICON / 2)
        c.add("poly", R.snap(lx0 - R.POLY_ENC_LICON), R.snap(ly - R.POLY_ENC_LICON_1),
              R.snap(lx0 + R.LICON + R.POLY_ENC_LICON),
              R.snap(ly + R.LICON + R.POLY_ENC_LICON_1))
        c.add("licon1", lx0, ly, lx0 + R.LICON, ly + R.LICON)
        pad[net] = c.add("li1", R.snap(lx0 - R.LI_ENC_LICON_1), ly,
                         R.snap(lx0 + R.LICON + R.LI_ENC_LICON_1), ly + R.LICON)
    c.add("npc", R.snap(pad["a"].x0 + R.LI_ENC_LICON_1 - R.NPC_ENC_PLICON),
          R.snap(lic_a - R.NPC_ENC_PLICON),
          R.snap(pad["b"].x1 - R.LI_ENC_LICON_1 + R.NPC_ENC_PLICON),
          R.snap(lic_b + R.LICON + R.NPC_ENC_PLICON))

    # ---- NAND2 pmos: vdd -a- z -b- vdd ---------------------------------------------
    yp0 = R.snap(lic_b + R.LICON + R.PLICON_PDIFF_S)
    pp = mos("p", w_nand_p, nf=2, sd=["vdd", "z", "vdd"], g=["a", "b"], b="vdd",
             gate="none")
    c.merge(pp, OX, yp0, rename={"vdd": "vdd", "z": "z", "a": "a", "b": "b"}, prefix="np_")
    yp1 = R.snap(yp0 + w_nand_p)
    for k in range(2):  # shared gate poly through the gap
        gn, gp = c.terminals[f"nn_gate{k}"], c.terminals[f"np_gate{k}"]
        c.add("poly", gn.x0, gn.y1 - 0.01, gn.x1, gp.y0 + 0.01)
    nw0 = R.snap(yp0 - R.NWELL_ENC_PDIFF)

    # ---- vdd rail -------------------------------------------------------------------
    yt0 = R.snap(yp1 + sp)
    yt1, vli = _rail(c, yt0, "n", "vdd")
    for k in ("np_sd0", "np_sd2"):
        s = c.terminals[k]
        c.add("li1", s.x0, s.y1 - 0.01, s.x1, vli.y0 + 0.01)

    # ---- INV pmos: vdd -z- wl -z- vdd -------------------------------------------------
    yip0 = R.snap(yt1 + sp)
    ip = mos("p", w_inv_p, nf=2, sd=["vdd", "wl", "vdd"], g="z", b="vdd", gate="none")
    c.merge(ip, OX, yip0, rename={"vdd": "vdd", "wl": "wl", "z": "z"}, prefix="ip_")
    yip1 = R.snap(yip0 + w_inv_p)
    for k in ("ip_sd0", "ip_sd2"):
        s = c.terminals[k]
        c.add("li1", s.x0, vli.y1 - 0.01, s.x1, s.y0 + 0.01)
    nw1 = R.snap(yip1 + R.NWELL_ENC_PDIFF)
    c.add("nwell", 0, nw0, ROW_H, nw1)

    # ---- INV gate pad (both fingers), wide enough for a met1 landing right of wl ------
    lic_z = R.snap(yip1 + R.PLICON_PDIFF_S)
    g0 = c.terminals["ip_gate0"]
    px0, px1 = R.snap(g0.x0 - 0.06), 1.39
    c.add("poly", px0, R.snap(lic_z - R.POLY_ENC_LICON_1), px1,
          R.snap(lic_z + R.LICON + R.POLY_ENC_LICON_1))
    lxs = [0.49, 0.83, 1.17]
    for lx in lxs:
        c.add("licon1", lx, lic_z, lx + R.LICON, lic_z + R.LICON)
    zpad = c.add("li1", R.snap(lxs[0] - R.LI_ENC_LICON_1), lic_z,
                 R.snap(lxs[-1] + R.LICON + R.LI_ENC_LICON_1), lic_z + R.LICON)
    c.add("npc", R.snap(lxs[0] - R.NPC_ENC_PLICON), R.snap(lic_z - R.NPC_ENC_PLICON),
          R.snap(lxs[-1] + R.LICON + R.NPC_ENC_PLICON),
          R.snap(lic_z + R.LICON + R.NPC_ENC_PLICON))

    # ---- INV nmos: gnd -z- wl -z- gnd ---------------------------------------------------
    yin0 = R.snap(max(lic_z + R.LICON + R.PLICON_DIFF_S,
                      zpad.y1 + R.LI_S + R.DIFF_ENC_LICON,
                      nw1 + R.NWELL_NDIFF_S))
    inn = mos("n", w_inv_n, nf=2, sd=["gnd", "wl", "gnd"], g="z", b="gnd", gate="none")
    c.merge(inn, OX, yin0, rename={"gnd": "gnd", "wl": "wl", "z": "z"}, prefix="in_")
    yin1 = R.snap(yin0 + w_inv_n)
    for k in range(2):
        gp, gn = c.terminals[f"ip_gate{k}"], c.terminals[f"in_gate{k}"]
        c.add("poly", gp.x0, gp.y1 - 0.01, gp.x1, gn.y0 + 0.01)

    # ---- top gnd rail -------------------------------------------------------------------
    ytt0 = R.snap(yin1 + sp)
    ytt1, gli1 = _rail(c, ytt0, "p", "gnd")
    for k in ("in_sd0", "in_sd2"):
        s = c.terminals[k]
        c.add("li1", s.x0, s.y1 - 0.01, s.x1, gli1.y0 + 0.01)
    top = R.snap(ytt1 + 0.10)

    # ---- metal routing ------------------------------------------------------------------
    # inputs: pad li -> mcon -> via1 -> met2 down to the bottom edge
    for net, xc in (("a", X_A), ("b", X_B)):
        p = pad[net]
        mcon(c, xc, p.cy, horiz=True)
        _, m2 = via1(c, xc, p.cy, horiz=False)
        line = c.add("met2", R.snap(xc - R.M2_W / 2), 0, R.snap(xc + R.M2_W / 2), m2.y1)
        c.pin(net, c.add("met2", line.x0, 0, line.x1, 0.30))

    # NAND output z: nmos sd2 and pmos sd1 -> met1 -> via1 -> met2 column X_Z -> INV pad
    s2 = c.terminals["nn_sd2"]
    ym = R.snap((yn0 + yn1) / 2)
    m1a = mcon(c, R.snap((s2.x0 + s2.x1) / 2), ym, horiz=False)
    _, za = via1(c, X_Z, ym, horiz=False)
    c.add("met1", m1a.x0, m1a.y0, X_Z, m1a.y1)
    s1 = c.terminals["np_sd1"]
    ymp = R.snap((yp0 + yp1) / 2)
    m1b = mcon(c, R.snap((s1.x0 + s1.x1) / 2), ymp, horiz=False)
    via1(c, X_Z, ymp, horiz=False)
    c.add("met1", m1b.x0, R.snap(ymp - R.M1_W / 2 - 0.03), X_Z, R.snap(ymp + R.M1_W / 2 + 0.03))
    mz = mcon(c, 1.20, zpad.cy, horiz=False)
    _, zb = via1(c, X_Z, zpad.cy, horiz=False)
    c.add("met1", mz.x0, mz.y0, X_Z, mz.y1)
    c.add("met2", R.snap(X_Z - R.M2_W / 2), za.y0, R.snap(X_Z + R.M2_W / 2), zb.y1)

    # wordline: INV pmos sd1 and nmos sd1 joined on met1 over the gate pad, met2 to the top
    w_p, w_n = c.terminals["ip_sd1"], c.terminals["in_sd1"]
    yw_p = R.snap((yip0 + yip1) / 2)
    yw_n = R.snap((yin0 + yin1) / 2)
    mcon(c, X_WL, yw_p, horiz=False)
    mcon(c, X_WL, yw_n, horiz=False)
    c.add("met1", R.snap(X_WL - R.M1_W / 2), yw_p, R.snap(X_WL + R.M1_W / 2), yw_n)
    via1(c, X_WL, yw_n, horiz=False)
    line = c.add("met2", R.snap(X_WL - R.M2_W / 2), yw_n, R.snap(X_WL + R.M2_W / 2), top)
    c.pin("wl", c.add("met2", line.x0, R.snap(top - 0.30), line.x1, top))
    assert w_p.x0 <= X_WL <= w_p.x1 and w_n.x0 <= X_WL <= w_n.x1

    # gnd strap joining the two gnd rails
    for yc in (gli0.cy, gli1.cy):
        via1(c, X_GND, yc, horiz=False)
    c.add("met2", R.snap(X_GND - R.M2_W / 2), gli0.cy, R.snap(X_GND + R.M2_W / 2), gli1.cy)

    # implants run edge to edge so mirrored neighbours merge instead of leaving slivers
    c.rects = [Rect(r.layer, 0.0, r.y0, ROW_H, r.y1) if r.layer in ("nsdm", "psdm") else r
               for r in c.rects]
    if "prBoundary" in _layers():
        c.add("prBoundary", 0, 0, ROW_H, top)
    c.ports = ["a", "b", "wl", "vdd", "gnd"]
    c.size = (ROW_H, top)  # type: ignore[attr-defined]
    return c


def _layers() -> dict:
    from .cell import LAYERS

    return LAYERS


def wl_driver_strip(n: int, name: str = "engram_wl_strip", **kw) -> Cell:
    """n slices side by side, every other one mirrored (as the array rows are), in the
    upright frame. Used to check abutment: DRC-clean and LVS-clean as a whole."""
    s = wl_driver(**kw)
    c = Cell(name)
    for i in range(n):
        mirror = i % 2 == 1
        dx = (i + 1) * ROW_H if mirror else i * ROW_H
        ren = {"a": f"a{i}", "b": f"b{i}", "wl": f"wl{i}", "vdd": "vdd", "gnd": "gnd"}
        c.merge(s, dx, 0, mx=mirror, rename=ren, prefix=f"r{i}_")
    c.ports = [p for i in range(n) for p in (f"a{i}", f"b{i}", f"wl{i}")] + ["vdd", "gnd"]
    return c
