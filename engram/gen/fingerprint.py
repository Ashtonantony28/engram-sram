"""Order- and origin-independent fingerprint of a foundry-cell placement.

Used to prove that Engram's tiler places the same cells, at the same relative positions
and orientations, as OpenRAM v1.2.50 (tests/test_array.py). Each placed cell is reduced to
(name, origin relative to the lowest origin, image of the x and y unit vectors)."""

from __future__ import annotations

import hashlib
import math
from collections import Counter

from .array import ArrayPlan, P

Item = tuple[str, tuple[float, float], tuple[int, int], tuple[int, int]]


def _lines(items: list[Item]) -> list[str]:
    mnx = min(o[0] for _, o, _, _ in items)
    mny = min(o[1] for _, o, _, _ in items)
    return sorted(f"{n} {o[0] - mnx:.3f} {o[1] - mny:.3f} {ax} {ay}" for n, o, ax, ay in items)


def plan_items(plan: ArrayPlan) -> list[Item]:
    out: list[Item] = []
    for p in plan.placements:
        r = math.radians(p.rot)
        s = -1 if p.mx else 1
        ax = (round(math.cos(r)), round(math.sin(r)))
        ay = (round(-math.sin(r) * s), round(math.cos(r) * s))
        out.append((p.cell, (p.x, p.y), ax, ay))
    return out


def gds_items(top) -> list[Item]:
    """Flatten a gdstk cell down to the foundry cells (names starting with the prefix)."""
    out: list[Item] = []

    def walk(cell, tf):
        for r in cell.references:
            rot, mx, (ox, oy) = r.rotation or 0.0, r.x_reflection, r.origin

            def f(x, y, rot=rot, mx=mx, ox=ox, oy=oy):
                if mx:
                    y = -y
                c, s = math.cos(rot), math.sin(rot)
                return tf(x * c - y * s + ox, x * s + y * c + oy)

            if r.cell.name.startswith(P):
                o, px, py = f(0, 0), f(1, 0), f(0, 1)
                out.append((r.cell.name, o, (round(px[0] - o[0]), round(px[1] - o[1])),
                            (round(py[0] - o[0]), round(py[1] - o[1]))))
            else:
                walk(r.cell, f)

    walk(top, lambda x, y: (x, y))
    return out


def fingerprint(items: list[Item]) -> dict:
    lines = _lines(items)
    return {
        "cells": len(lines),
        "counts": dict(sorted(Counter(i[0].removeprefix(P) for i in items).items())),
        "sha256": hashlib.sha256("\n".join(lines).encode()).hexdigest(),
    }
