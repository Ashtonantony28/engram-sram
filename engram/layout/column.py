"""Column periphery leaf cells, pitch-matched to one array column (2.5 um, ADR 0005).

Cell x origin is the left edge of the column's bitcell. In an unflipped column the bit
lines leave the bottom column cap on met1 tracks T0 (x 0.30-0.44, BL) and T1 (x 0.76-0.90,
BR); a flipped column has the same tracks with BL and BR swapped, so every column cell here
is symmetric in its two tracks and the caller names the nets. Track positions come from
the cap cell (sky130_fd_bd_sram__sram_sp_colenda met1 at 0.31-0.49 / 0.66-0.90 mirrored),
narrowed to 0.14 um so they keep periphery met1 spacing.

Precharge topology after OpenRAM's (and the textbook) precharge: two pull-ups to VDD and an
equaliser between the bit lines, all gated by en_b (active low). The layout is Engram's.
"""

from __future__ import annotations

from . import rules as R
from .cell import Cell
from .contacts import mcon, tap
from .mos import mos

COL_PITCH = 2.5
T0 = (0.30, 0.44)
T1 = (0.76, 0.90)


def _track_x(t: tuple[float, float]) -> float:
    return round((t[0] + t[1]) / 2, 4)


def precharge(w: float = 0.84, name: str = "engram_precharge") -> Cell:
    c = Cell(name)
    dx = R.snap(_track_x(T0) - (R.DIFF_ENC_LICON_1 + R.LICON / 2))  # region 0 under T0
    # n-tap row (VDD) at the bottom
    tap_y0, tap_y1 = 0.30, 0.64
    vdd_li = tap("n", 0.20, tap_y0, COL_PITCH - 0.20, tap_y1, c)
    c.add("li1", 0, vdd_li.y0, COL_PITCH, vdd_li.y1)  # runs to both edges: abuts neighbours
    # pull-ups: regions [t0] g [vdd] g [t1]
    ya = R.snap(tap_y1 + R.SDM_ENC_DIFF * 2 + 0.05)
    a = mos("p", w, nf=2, sd=["t0", "vdd", "t1"], g="en_b", b="vdd", gate="top")
    c.merge(a, dx, ya, rename={"t0": "t0", "t1": "t1", "vdd": "vdd", "en_b": "en_b"},
            prefix="a_")
    vdd_sd = c.terminals["a_sd1"]
    c.add("li1", vdd_sd.x0, vdd_li.y1 - 0.01, vdd_sd.x1, vdd_sd.y0 + 0.01)
    gli = c.terminals["a_g"]
    g = c.add("li1", 0, gli.y0, COL_PITCH, gli.y1)  # en_b runs to both edges
    bar = next(r for r in c.rects if r.layer == "poly" and r.y0 > ya + w)
    # equaliser above the bar: regions [t0] g [t1]; its gate reaches down into the bar
    yb = R.snap(gli.y1 + R.LI_S + R.LI_ENC_LICON_1 + R.DIFF_ENC_LICON - 0.0)
    yb = max(yb, R.snap(bar.y1 + R.POLY_DIFF_S))
    b = mos("p", w, nf=1, sd=["t0", "t1"], g="en_b", b="vdd", gate="none")
    c.merge(b, dx, yb, rename={"t0": "t0", "t1": "t1", "en_b": "en_b", "vdd": "vdd"},
            prefix="b_")
    gb = c.terminals["b_gate0"]
    c.add("poly", gb.x0, bar.y0, gb.x1, gb.y0 + 0.01)
    top = R.snap(yb + w + 0.45)
    # met1 bit-line tracks, full height
    t0 = c.add("met1", T0[0], 0, T0[1], top)
    t1 = c.add("met1", T1[0], 0, T1[1], top)
    for k in ("a_sd0", "b_sd0"):
        r = c.terminals[k]
        mcon(c, r.cx, r.cy, horiz=False)
    rb = c.terminals["b_sd1"]
    mcon(c, rb.cx, rb.cy, horiz=False)
    ra = c.terminals["a_sd2"]  # right of T1: jog on met1 back to the track
    m = mcon(c, ra.cx, ra.cy, horiz=False)
    c.add("met1", T1[0], m.y0, m.x1, m.y1)
    # one nwell over the whole cell so neighbours merge
    c.add("nwell", 0, 0, COL_PITCH, top)
    c.pin("t0", t0)
    c.pin("t1", t1)
    c.pin("en_b", g)
    c.pin("vdd", vdd_li)
    c.add("prBoundary", 0, 0, COL_PITCH, top)
    return c


def column_mux(mux: int, sel: int, swap: bool = False, cut_right: bool = False,
               w: float = 0.84, name: str | None = None) -> Cell:
    """One column of a mux-to-1 column multiplexer (two NMOS pass gates).

    Inputs t0/t1 arrive on the met1 tracks from above; outputs drop to two horizontal met2
    buses (o_bl, o_br) shared by the `mux` columns of a group, and the gate takes select
    line sel_<sel> from `mux` horizontal met2 select lines below the buses. swap=True for a
    flipped column (t0 carries BR). cut_right=True on the last column of a group stops the
    output buses short of the right edge so groups stay separate. Buses and select lines
    are on the met2 routing pitch (0.46 um)."""
    name = name or f"engram_colmux{mux}_s{sel}{'_x' if swap else ''}{'_c' if cut_right else ''}"
    c = Cell(name)
    pitch = 0.46
    # rails from the bottom: p-tap (gnd), select lines, output buses, then the devices
    ptap_li = tap("p", 0.20, 0.30, COL_PITCH - 0.20, 0.64, c)
    c.add("li1", 0, ptap_li.y0, COL_PITCH, ptap_li.y1)
    y_sel = [R.snap(1.0 + pitch * k) for k in range(mux)]
    y_bus = [R.snap(1.0 + pitch * (mux + k)) for k in range(2)]  # o0 line, o1 line
    hw = R.M2_W / 2 + 0.01  # 0.16 wide lines
    sels = []
    for y in y_sel:
        sels.append(c.add("met2", 0, y - hw, COL_PITCH, y + hw))
    x_end = COL_PITCH - (R.M2_S / 2 + 0.01) if cut_right else COL_PITCH
    buses = [c.add("met2", 0, y - hw, x_end, y + hw) for y in y_bus]
    dx = R.snap(_track_x(T0) - (R.DIFF_ENC_LICON_1 + R.LICON / 2))
    ya = R.snap(y_bus[1] + 0.6)
    a = mos("n", w, nf=1, sd=["t0", "o0"], g="sel", b="gnd", gate="top")
    c.merge(a, dx, ya, rename={"t0": "t0", "o0": "o0", "sel": "sel", "gnd": "gnd"},
            prefix="a_")
    gli = c.terminals["a_g"]
    bar = next(r for r in c.rects if r.layer == "poly" and r.y0 > ya + w)
    dxb = R.snap(dx + _track_x(T1) - _track_x(T0))
    yb = max(R.snap(gli.y1 + R.LI_S + R.LI_ENC_LICON_1 + R.DIFF_ENC_LICON),
             R.snap(bar.y1 + R.POLY_DIFF_S))
    b = mos("n", w, nf=1, sd=["t1", "o1"], g="sel", b="gnd", gate="none")
    c.merge(b, dxb, yb, rename={"t1": "t1", "o1": "o1", "sel": "sel", "gnd": "gnd"},
            prefix="b_")
    gb = c.terminals["b_gate0"]
    c.add("poly", bar.x0, bar.y0, gb.x1, bar.y1)
    c.add("poly", gb.x0, bar.y0, gb.x1, gb.y0 + 0.01)
    top = R.snap(yb + w + 0.45)
    # select: gate li runs right into the strap area, then met1 down to sel_<sel>
    xs = 1.95
    c.add("li1", gli.x0, gli.y0, xs + 0.2, gli.y1)
    m = mcon(c, xs, gli.cy, horiz=False)
    from .contacts import via1
    v1, _ = via1(c, xs, y_sel[sel], horiz=False)
    c.add("met1", xs - 0.07, v1.y0, xs + 0.07, m.y1)
    # inputs from the tracks
    t0 = c.add("met1", T0[0], c.terminals["a_sd0"].y0, T0[1], top)
    t1 = c.add("met1", T1[0], c.terminals["b_sd0"].y0, T1[1], top)
    for k in ("a_sd0", "b_sd0"):
        r = c.terminals[k]
        mcon(c, r.cx, r.cy, horiz=False)
    # outputs down to the buses
    for term, line in (("a_sd1", 1 if swap else 0), ("b_sd1", 0 if swap else 1)):
        r = c.terminals[term]
        mm = mcon(c, r.cx, r.cy, horiz=False)
        vv, _ = via1(c, r.cx, y_bus[line], horiz=False)
        c.add("met1", r.cx - 0.07, vv.y0, r.cx + 0.07, mm.y1)
    c.pin("t0", t0)
    c.pin("t1", t1)
    c.pin("gnd", ptap_li)
    c.pin(f"sel_{sel}", sels[sel])
    for k, r in enumerate(sels):
        if k != sel:
            c.pin(f"sel_{k}", r)
    o_names = ("o_bl", "o_br")
    c.pin(o_names[0], buses[0])
    c.pin(o_names[1], buses[1])
    # nets: device outputs o0/o1 land on bus lines per swap
    ren = {"o0": o_names[1] if swap else o_names[0], "o1": o_names[0] if swap else o_names[1],
           "sel": f"sel_{sel}"}
    from .cell import Device
    c.devices = [Device(d.model, ren.get(d.d, d.d), ren.get(d.g, d.g), ren.get(d.s, d.s),
                        d.b, d.w, d.l) for d in c.devices]
    c.add("prBoundary", 0, 0, COL_PITCH, top)
    return c
