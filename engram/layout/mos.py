"""Parametric multi-finger MOSFET for SKY130 (Engram's own generator).

Diffusion runs horizontally, gates vertically. Source/drain contacts sit between gates as
columns of licons under a vertical li1 strip (terminal names sd0..sdN). With gate="top" or
"bottom" a horizontal poly bar ties all fingers and carries poly licons under an li1 strip
(terminal "g"). Geometry follows engram.layout.rules; DRC/LVS checked in tests/leaf."""

from __future__ import annotations

import math

from . import rules as R
from .cell import Cell, Device

MODELS = {"n": "sky130_fd_pr__nfet_01v8", "p": "sky130_fd_pr__pfet_01v8"}

END = R.snap(R.DIFF_ENC_LICON_1 + R.LICON + R.LICON_GATE_S)  # 0.285, >= DIFF_EXT
MID = R.snap(2 * R.LICON_GATE_S + R.LICON)                    # 0.28 between gates


def _licon_rows(y0: float, y1: float, enc: float) -> list[float]:
    """Bottom y of each licon fitting in [y0 + enc, y1 - enc], centred, at min pitch."""
    span = y1 - y0 - 2 * enc
    n = int(math.floor((span - R.LICON) / (R.LICON + R.LICON_S) + 1e-9)) + 1
    if n < 1:
        raise ValueError(f"no room for a contact in {y1 - y0:.3f} um")
    used = n * R.LICON + (n - 1) * R.LICON_S
    start = R.snap(y0 + (y1 - y0 - used) / 2)
    return [R.snap(start + i * (R.LICON + R.LICON_S)) for i in range(n)]


def mos(kind: str, w: float, l: float = 0.15, nf: int = 1, *,  # noqa: E741
        sd: list[str] | None = None, g: str | list[str] = "g", b: str | None = None,
        gate: str | list[str] = "top", contacts: list[bool] | None = None,
        name: str = "mos") -> Cell:
    """kind 'n' or 'p'; w is the width of one finger. sd lists the net of each of the nf+1
    source/drain regions (default alternating s/d). contacts[i] False leaves region i
    uncontacted (a series-stack internal node shared by two gates)."""
    if kind not in MODELS:
        raise ValueError(kind)
    w, l = R.snap(w), R.snap(l)  # noqa: E741
    if w < 0.36 or l < 0.15:
        raise ValueError("minimum device is W=0.36 L=0.15 um")
    sd = sd or [("s", "d")[i % 2] for i in range(nf + 1)]
    contacts = contacts or [True] * (nf + 1)
    b = b or ("vnb" if kind == "n" else "vpb")
    c = Cell(name)

    # x positions: region i spans [xs[i], xe[i]], gate k spans [gx[k], gx[k] + l]
    gx, xs, xe = [], [0.0], []
    x = 0.0
    for k in range(nf):
        reg = END if k == 0 else (MID if contacts[k] else R.snap(R.POLY_S))
        gx.append(R.snap(x + reg))
        xe.append(gx[-1])
        xs.append(R.snap(gx[-1] + l))
        x = gx[-1] + l
    width = R.snap(x + END)
    xe.append(width)
    c.add("diff", 0, 0, width, w)

    # source/drain contacts
    rows = _licon_rows(0, w, R.DIFF_ENC_LICON)
    for i in range(nf + 1):
        if not contacts[i]:
            continue
        if i == 0:
            lx = R.DIFF_ENC_LICON_1
        else:
            lx = R.snap(xs[i] + R.LICON_GATE_S)
        for y in rows:
            c.add("licon1", lx, y, lx + R.LICON, y + R.LICON)
        ly0 = R.snap(min(rows[0] - R.LI_ENC_LICON_1, 0.0))
        ly1 = R.snap(max(rows[-1] + R.LICON + R.LI_ENC_LICON_1, w))
        c.terminals[f"sd{i}"] = c.add("li1", lx, ly0, lx + R.LICON, ly1)

    # gates
    sd_li_top = max(r.y1 for k, r in c.terminals.items() if k.startswith("sd"))
    sp = R.PLICON_PDIFF_S if kind == "p" else R.PLICON_DIFF_S
    y_lic_top = max(R.snap(sd_li_top + R.LI_S), R.snap(w + sp))

    def pad(x0: float, x1: float, side: str) -> tuple[float, float, object]:
        """Poly bar + licons + npc + li over [x0, x1] on `side`; returns poly y-span."""
        y_lic = y_lic_top
        bar0 = R.snap(y_lic - R.POLY_ENC_LICON_1)
        bar1 = R.snap(y_lic + R.LICON + R.POLY_ENC_LICON_1)
        need = R.LICON + 2 * R.POLY_ENC_LICON
        if x1 - x0 < need:
            mid = (x0 + x1) / 2
            x0, x1 = R.snap(mid - need / 2), R.snap(mid + need / 2)
        lic_x = _licon_rows(x0, x1, R.POLY_ENC_LICON)
        if side == "bottom":  # mirror below the diffusion
            bar0, bar1 = R.snap(w - bar1), R.snap(w - bar0)
            y_lic = R.snap(w - y_lic - R.LICON)
        c.add("poly", x0, bar0, x1, bar1)
        for xx in lic_x:
            c.add("licon1", xx, y_lic, xx + R.LICON, y_lic + R.LICON)
        c.add("npc", R.snap(lic_x[0] - R.NPC_ENC_PLICON), R.snap(y_lic - R.NPC_ENC_PLICON),
              R.snap(lic_x[-1] + R.LICON + R.NPC_ENC_PLICON),
              R.snap(y_lic + R.LICON + R.NPC_ENC_PLICON))
        li = c.add("li1", R.snap(lic_x[0] - R.LI_ENC_LICON_1), y_lic,
                   R.snap(lic_x[-1] + R.LICON + R.LI_ENC_LICON_1), y_lic + R.LICON)
        return bar0, bar1, li

    sides = gate if isinstance(gate, list) else [gate] * nf
    gnets = g if isinstance(g, list) else [g] * nf
    ext = [[-R.POLY_EXT, w + R.POLY_EXT] for _ in range(nf)]
    if isinstance(gate, list):  # one pad per finger
        for k in range(nf):
            if sides[k] in ("top", "bottom"):
                b0, b1, li = pad(gx[k], gx[k] + l, sides[k])
                c.terminals[f"g{k}"] = li
                ext[k][0 if sides[k] == "bottom" else 1] = b0 if sides[k] == "bottom" else b1
    elif gate in ("top", "bottom"):
        b0, b1, li = pad(gx[0], gx[-1] + l, gate)
        c.terminals["g"] = li
        for k in range(nf):
            ext[k][0 if gate == "bottom" else 1] = b0 if gate == "bottom" else b1
    for k in range(nf):
        c.add("poly", gx[k], ext[k][0], gx[k] + l, ext[k][1])
        c.terminals[f"gate{k}"] = c.rects[-1]

    # implant and well
    imp = "nsdm" if kind == "n" else "psdm"
    e = R.SDM_ENC_DIFF
    c.add(imp, -e, -e, width + e, w + e)
    if kind == "p":
        e = R.NWELL_ENC_PDIFF
        c.add("nwell", -e, -e, width + e, w + e)

    for k in range(nf):
        c.devices.append(Device(MODELS[kind], sd[k + 1], gnets[k], sd[k], b, w, l))
    c.terminals["diff"] = c.rects[0]
    return c
