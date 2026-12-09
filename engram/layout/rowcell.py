"""Row-based leaf-cell builder: device rows plus a fixed two-layer routing scheme.

Used for the logic-like periphery cells (sense amplifier, write driver, wordline driver).
Layout, bottom to top: p-tap row (gnd), then for each device row a routing channel below
it and the row itself, then a final channel and an n-tap row (vdd).

Routing is deliberately simple so it is correct by construction:
  * every source/drain contact drops on a met1 stub to a met2 track in the channel BELOW
    its row; every gate pad (always on top) rises on a met1 stub to a track in the channel
    ABOVE its row. Within a channel the gate tracks of the row below sit in the lower half
    and the source/drain tracks of the row above in the upper half, so stubs from the two
    sides never overlap;
  * each (channel, net) gets its own met2 track (0.32 um tall, 0.5 um pitch);
  * a net that has tracks in several channels, or touches a tap, is joined by a met1
    column in the left margin, which no device occupies.
DRC and LVS of every generated cell are still checked (tests/test_leaf.py)."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import rules as R
from .cell import Cell, Rect
from .contacts import mcon, tap, via1
from .mos import mos

TRACK_H = 0.32
TRACK_PITCH = 0.5
COL_PITCH_M = 0.5  # margin column pitch


@dataclass
class Dev:
    kind: str  # "n" or "p"
    w: float
    l: float = 0.15  # noqa: E741
    nf: int = 1
    sd: list[str] = field(default_factory=list)
    g: str | list[str] = "g"
    gap_after: float = 0.0  # extra space to the next device


def _merge_npc(c: Cell, first: int) -> None:
    """Merge npc rectangles added since index `first` when closer than npc spacing."""
    idx = [i for i in range(first, len(c.rects)) if c.rects[i].layer == "npc"]
    if len(idx) < 2:
        return
    rs = [c.rects[i] for i in idx]
    for i in sorted(idx, reverse=True):
        del c.rects[i]
    rs.sort(key=lambda r: r.x0)
    cur = rs[0]
    for r in rs[1:]:
        if r.x0 - cur.x1 < R.NPC_W and abs(r.cy - cur.cy) < 1e-6:
            cur = Rect("npc", cur.x0, min(cur.y0, r.y0), max(cur.x1, r.x1), max(cur.y1, r.y1))
        else:
            c.rects.append(cur)
            cur = r
    c.rects.append(cur)


def rowcell(name: str, rows: list[list[Dev]], width: float, ports: list[str],
            margin_nets: int | None = None) -> Cell:
    c = Cell(name)
    # which nets appear where -------------------------------------------------------
    n_rows = len(rows)
    sd_nets = [sorted({n for d in row for n in d.sd}) for row in rows]
    g_nets = [sorted({n for d in row for n in ([d.g] if isinstance(d.g, str) else d.g)})
              for row in rows]
    # channel k sits below row k; channel n_rows is above the last row
    chan_lo = [g_nets[k - 1] if k > 0 else [] for k in range(n_rows + 1)]
    p_first = next((k for k, row in enumerate(rows) if row[0].kind == "p"), None)
    direct = {(0, "gnd")} | ({(p_first, "vdd")} if p_first is not None else set())
    chan_hi = [[n for n in sd_nets[k] if (k, n) not in direct] if k < n_rows else []
               for k in range(n_rows + 1)]
    count: dict[str, int] = {}
    for k in range(n_rows + 1):  # tracks per net: one per (channel, half) it appears in
        for n in chan_lo[k] + chan_hi[k]:
            count[n] = count.get(n, 0) + 1
    need_col = sorted(n for n, v in count.items() if v > 1 or n in ("vdd", "gnd"))
    supply_li: dict[str, Rect] = {}
    col_x = {n: R.snap(0.35 + COL_PITCH_M * i) for i, n in enumerate(need_col)}
    x_dev0 = R.snap(0.35 + COL_PITCH_M * len(need_col) + 0.3)

    # bottom p-tap ------------------------------------------------------------------
    gnd_li = tap("p", 0.20, 0.30, width - 0.20, 0.64, c)
    c.add("li1", 0, gnd_li.y0, width, gnd_li.y1)
    supply_li["gnd"] = gnd_li
    y = 0.64 + 0.30
    tracks: dict[tuple[int, str], float] = {}
    stubs: list[tuple[str, float, float, int]] = []  # (net, x, y_from, channel)
    row_y: list[float] = []
    x_extent = [width, 0.0]

    def place_channel(k: int, y0: float, pad_top: float) -> float:
        """Allocate tracks of channel k starting above y0 (and above gate pads)."""
        yy = max(y0, pad_top + 0.25)
        for half, nets in (("lo", chan_lo[k]), ("hi", chan_hi[k])):
            for n in nets:  # a net in both halves gets two tracks, joined by its column
                tracks[(k, n, half)] = R.snap(yy + TRACK_H / 2)
                yy += TRACK_PITCH
        return yy

    pad_top = y
    for k, row in enumerate(rows):
        y = place_channel(k, y, pad_top)
        kind = row[0].kind
        if k == p_first:  # n-tap row just below the first p row; vdd stubs land on it
            if row_y:
                y = max(y, row_y[-1] + max(d.w for d in rows[k - 1]) + 0.75)
            ntap_y0 = R.snap(y + 0.25)
            vli = tap("n", 0.20, ntap_y0, width - 0.20, ntap_y0 + 0.34, c)
            c.add("li1", 0, vli.y0, width, vli.y1)
            supply_li["vdd"] = vli
            nwell_y0 = R.snap(ntap_y0 - R.NWELL_ENC_NTAP)
            y = R.snap(ntap_y0 + 0.34 + 0.25)
        yd = R.snap(y + 0.30)
        row_y.append(yd)
        x = x_dev0
        pad_top = yd
        row_first = len(c.rects)
        for di, d in enumerate(row):
            first = len(c.rects)
            gate = ["top"] * d.nf if isinstance(d.g, list) else "top"
            m = mos(d.kind, d.w, d.l, d.nf, sd=d.sd, g=d.g, b="gnd" if d.kind == "n" else "vdd",
                    gate=gate, name=f"d{k}_{di}")
            keep = {n: n for n in set(d.sd) | set([d.g] if isinstance(d.g, str) else d.g)}
            keep.update({"gnd": "gnd", "vdd": "vdd"})
            c.merge(m, x, yd, rename=keep, prefix=f"r{k}d{di}_")
            _merge_npc(c, first)
            # stubs
            for i, n in enumerate(d.sd):
                t = c.terminals.get(f"r{k}d{di}_sd{i}")
                if t is None:
                    continue
                if (k, n) in direct:
                    p = mcon(c, t.cx, R.snap(yd + d.w / 2), horiz=False)
                    sl = supply_li[n]
                    lp = mcon(c, t.cx, sl.cy, horiz=False)
                    c.add("met1", t.cx - 0.07, min(p.y0, lp.y0), t.cx + 0.07, max(p.y1, lp.y1))
                else:
                    stubs.append((n, t.cx, R.snap(yd + d.w / 2), (k, "hi")))
            if isinstance(d.g, str):
                t = c.terminals[f"r{k}d{di}_g"]
                stubs.append((d.g, t.cx, t.cy, (k + 1, "lo")))
                pad_top = max(pad_top, t.y1)
            else:
                for f, n in enumerate(d.g):
                    t = c.terminals[f"r{k}d{di}_g{f}"]
                    stubs.append((n, t.cx, t.cy, (k + 1, "lo")))
                    pad_top = max(pad_top, t.y1)
            bb = m.bbox(("diff",))
            x_extent[0] = min(x_extent[0], x)
            x_extent[1] = max(x_extent[1], x + bb[2])
            x = R.snap(x + bb[2] + R.DIFF_S + 0.05 + d.gap_after)
        # one implant per row (per-device implants would violate nsdm/psdm spacing)
        imp = "nsdm" if kind == "n" else "psdm"
        ir = [r for r in c.rects[row_first:] if r.layer == imp]
        c.rects[row_first:] = [r for r in c.rects[row_first:] if r.layer != imp]
        c.add(imp, min(r.x0 for r in ir), min(r.y0 for r in ir), max(r.x1 for r in ir),
              max(r.y1 for r in ir))
        if x > width - 0.2:
            raise ValueError(f"row {k} needs {x:.2f} um, cell is {width} um wide")
        y = R.snap(yd + max(d.w for d in row))
        pad_top = max(pad_top, y)
    y = place_channel(n_rows, y, pad_top)
    top = R.snap(y + 0.3)
    if p_first is not None:  # n-well from the n-tap over every row above it
        c.add("nwell", 0, nwell_y0, width, top)
    vdd_li = supply_li.get("vdd")

    # tracks: met2 from the leftmost user (margin column or stub) to the rightmost
    users: dict[tuple, list[float]] = {}
    for n, x, _, (k, half) in stubs:
        users.setdefault((k, n, half), []).append(x)
    for (k, n, half), ty in tracks.items():
        xs = users.get((k, n, half), [])
        if n in col_x:
            xs = xs + [col_x[n]]
        if not xs:
            continue
        x0, x1 = min(xs) - 0.16, max(xs) + 0.16
        r = c.add("met2", x0, ty - TRACK_H / 2, x1, ty + TRACK_H / 2)
        c.terminals[f"track_{k}{half}_{n}"] = r
    # stubs: mcon at the contact, met1 to the track, via1 (one via per cluster of stubs
    # closer than a via pitch on the same track; the others join it on met1)
    vias: dict[tuple, list[float]] = {}
    for n, x, ys, (k, half) in stubs:
        k = (k, n, half)  # noqa: PLW2901 - key of this stub's track
        ty = tracks[k]
        p = mcon(c, x, ys, horiz=False)
        near = [vx for vx in vias.get(k, []) if abs(vx - x) < 0.45]
        if near:
            vx = near[0]
            c.add("met1", min(x, vx) - 0.13, ty - 0.16, max(x, vx) + 0.13, ty + 0.16)
            lo, hi = min(p.y0, ty - 0.16), max(p.y1, ty + 0.16)
        else:
            v, _ = via1(c, x, ty, horiz=False)
            vias.setdefault(k, []).append(x)
            lo, hi = min(p.y0, v.y0), max(p.y1, v.y1)
        c.add("met1", x - 0.07, lo, x + 0.07, hi)
    # margin columns
    for n, x in col_x.items():
        ys: list = []
        pts = []
        for (k, nn, half), ty in tracks.items():
            if nn == n and f"track_{k}{half}_{nn}" in c.terminals:
                via1(c, x, ty, horiz=False)
                pts += [ty - 0.16, ty + 0.16]
        if n == "gnd":
            p = mcon(c, x, gnd_li.cy, horiz=False)
            pts += [p.y0, p.y1]
        if n == "vdd" and vdd_li is not None:
            p = mcon(c, x, vdd_li.cy, horiz=False)
            pts += [p.y0, p.y1]
        del ys
        if pts:
            c.add("met1", x - 0.07, min(pts), x + 0.07, max(pts))
    # ports
    for n in ports:
        if n == "gnd":
            c.pin("gnd", gnd_li)
        elif n == "vdd":
            c.pin("vdd", vdd_li)
        else:
            t = next((r for kk, r in c.terminals.items() if kk.startswith("track_")
                      and kk.endswith("_" + n)), None)
            if t is None:
                raise KeyError(f"port {n} has no track")
            c.pin(n, t)
    c.add("prBoundary", 0, 0, width, top)
    c.debug = {"stubs": stubs, "tracks": tracks, "cols": col_x}  # type: ignore[attr-defined]
    return c
