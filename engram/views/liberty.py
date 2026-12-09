"""Minimal Liberty reader for baseline comparison: cell area and the range of
clock-to-output (cell_rise/cell_fall) values on output pins. Not a general parser; the
characterisation engine (M6) writes and checks Liberty with its own model."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class LibSummary:
    cell: str
    area: float | None
    time_unit: str
    clk_to_q_min: float | None
    clk_to_q_max: float | None
    corner: str


def read_liberty(path: str | Path) -> LibSummary:
    text = Path(path).read_text()
    cell = re.search(r"\bcell\s*\(\s*\"?([A-Za-z0-9_]+)", text)
    area = re.search(r"\barea\s*:\s*([0-9.eE+-]+)", text)
    unit = re.search(r"time_unit\s*:\s*\"?([0-9a-z]+)", text)
    corner = re.search(r"\blibrary\s*\(\s*\"?([A-Za-z0-9_]+)", text)
    vals: list[float] = []
    # pins whose direction is output; take cell_rise/cell_fall value tables inside them
    for blk in re.finditer(r"(?:pin|bus)\s*\(\s*\"?([A-Za-z0-9_\[\]]+)\"?\s*\)\s*\{", text):
        start = blk.end()
        depth, j = 1, start
        while depth and j < len(text):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        body = text[start:j]
        if not re.search(r"direction\s*:\s*\"?output", body):
            continue
        for t in re.finditer(r"cell_(?:rise|fall)\s*\([^)]*\)\s*\{(.*?)\}", body, re.DOTALL):
            v = re.search(r"values\s*\((.*?)\)\s*;", t.group(1), re.DOTALL)
            if v:
                vals += [float(x) for x in re.findall(r"[0-9.]+(?:[eE][+-]?\d+)?", v.group(1))]
    return LibSummary(
        cell=cell.group(1) if cell else "",
        area=float(area.group(1)) if area else None,
        time_unit=unit.group(1) if unit else "",
        clk_to_q_min=min(vals) if vals else None,
        clk_to_q_max=max(vals) if vals else None,
        corner=corner.group(1) if corner else "",
    )
