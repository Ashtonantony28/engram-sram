"""Taps and via stacks for leaf cells (sky130, engram.layout.rules)."""

from __future__ import annotations

from . import rules as R
from .cell import Cell, Rect
from .mos import _licon_rows


def tap(kind: str, x0: float, y0: float, x1: float, y1: float, cell: Cell,
        net: str | None = None) -> Rect:
    """Substrate ("p", p+ tap in p-well) or well ("n", n+ tap, add an nwell around it)
    tap filling the given box with licons along its long side; returns its li1 strip."""
    cell.add("tap", x0, y0, x1, y1)
    horiz = (x1 - x0) >= (y1 - y0)
    if horiz:
        xs = _licon_rows(x0, x1, R.TAP_ENC_LICON_1)
        ly = R.snap((y0 + y1) / 2 - R.LICON / 2)
        for x in xs:
            cell.add("licon1", x, ly, x + R.LICON, ly + R.LICON)
        li = cell.add("li1", R.snap(xs[0] - R.LI_ENC_LICON_1), ly,
                      R.snap(xs[-1] + R.LICON + R.LI_ENC_LICON_1), ly + R.LICON)
    else:
        ys = _licon_rows(y0, y1, R.TAP_ENC_LICON_1)
        lx = R.snap((x0 + x1) / 2 - R.LICON / 2)
        for y in ys:
            cell.add("licon1", lx, y, lx + R.LICON, y + R.LICON)
        li = cell.add("li1", lx, R.snap(ys[0] - R.LI_ENC_LICON_1), lx + R.LICON,
                      R.snap(ys[-1] + R.LICON + R.LI_ENC_LICON_1))
    e = R.SDM_ENC_DIFF
    cell.add("psdm" if kind == "p" else "nsdm", x0 - e, y0 - e, x1 + e, y1 + e)
    if kind == "n":
        e = R.NWELL_ENC_NTAP
        cell.add("nwell", x0 - e, y0 - e, x1 + e, y1 + e)
    if net:
        cell.pin(net, li)
    return li


def mcon(cell: Cell, cx: float, cy: float, horiz: bool = True) -> Rect:
    """li1 -> met1 contact centred at (cx, cy). Returns the met1 pad."""
    h = R.MCON / 2
    cell.add("mcon", cx - h, cy - h, cx + h, cy + h)
    e1, e0 = R.M1_ENC_MCON_1, R.M1_ENC_MCON
    if horiz:
        return cell.add("met1", cx - h - e1, cy - h - e0, cx + h + e1, cy + h + e0)
    return cell.add("met1", cx - h - e0, cy - h - e1, cx + h + e0, cy + h + e1)


def via1(cell: Cell, cx: float, cy: float, horiz: bool = True) -> tuple[Rect, Rect]:
    """met1 -> met2 via centred at (cx, cy). Returns (met1 pad, met2 pad)."""
    h = R.VIA / 2
    cell.add("via", cx - h, cy - h, cx + h, cy + h)
    a, b = (R.M1_ENC_VIA_1, R.M1_ENC_VIA) if horiz else (R.M1_ENC_VIA, R.M1_ENC_VIA_1)
    m1 = cell.add("met1", cx - h - a, cy - h - b, cx + h + a, cy + h + b)
    a, b = (R.M2_ENC_VIA_1, R.M2_ENC_VIA) if horiz else (R.M2_ENC_VIA, R.M2_ENC_VIA_1)
    m2 = cell.add("met2", cx - h - a, cy - h - b, cx + h + a, cy + h + b)
    return m1, m2
