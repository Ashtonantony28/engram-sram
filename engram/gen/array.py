"""Bitcell array tiler for the SkyWater single-port SRAM cells (ADR 0001).

The array is the "capped" structure the foundry cells are designed for:

    corner  colend/cent cap row (top)                         corner
    rowend  core rows (bitcells + wordline straps between columns)  rowend
    rowend  ...                                                rowend
    rowenda dummy row (no bitline contact)                     rowenda
    cornera colenda/cent cap row (bottom)                      cornera

with a replica column on the left of the core (used for self-timing from M3). The
placement rules (cell choice, rotation, mirroring, pitch) were derived from the cell
library and checked against OpenRAM v1.2.50's generated SKY130 arrays: for the same size
this module reproduces OpenRAM's foundry-cell placement exactly
(tests/test_array.py::test_matches_openram_1kb). The code is Engram's own.

Coordinates are micrometres, origin at the bottom-left of the bottom-left corner cell.
Transforms follow GDS order: optional mirror about the x-axis (mx), then rotation.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace

P = "sky130_fd_bd_sram__"

CELL_W = 1.2  # bitcell width
STRAP_W = 1.3  # wordline strap / row-end width
ROW_H = 1.58  # bitcell height
CAP_H = 2.055  # column-end / corner height
COL_PITCH = CELL_W + STRAP_W  # 2.5: one cell + the strap to its right


@dataclass(frozen=True, order=True)
class Placement:
    cell: str
    x: float
    y: float
    rot: int = 0  # degrees, 0 or 180
    mx: bool = False
    g: int = field(default=-1, compare=False)  # column index (0 = replica), -1 = row cap
    h: int = field(default=-1, compare=False)  # row index (0 = dummy), -1 = column cap

    def key(self, nd: int = 3) -> tuple:
        return (self.cell, round(self.x, nd), round(self.y, nd), self.rot, self.mx)


@dataclass(frozen=True)
class ArrayPlan:
    rows: int  # core rows (wordlines)
    cols: int  # core columns (bitline pairs)
    placements: tuple[Placement, ...]
    width: float
    height: float
    core_x0: float  # left edge of core column 0
    core_y0: float  # bottom edge of core row 0

    def counts(self) -> Counter:
        return Counter(p.cell.removeprefix(P) for p in self.placements)

    def core_cell_origin(self, r: int, c: int) -> tuple[float, float]:
        """Bottom-left corner of core bitcell (r, c)."""
        return self.core_x0 + COL_PITCH * c, self.core_y0 + ROW_H * r


def _cell(kind: str, x_left: float, y_bot: float, h: float, flip_x: bool,
          flip_y: bool, gi: int = -1, hi: int = -1) -> Placement:
    return replace(_cell0(kind, x_left, y_bot, h, flip_x, flip_y), g=gi, h=hi)


def _cell0(kind: str, x_left: float, y_bot: float, h: float, flip_x: bool,
           flip_y: bool) -> Placement:
    """Place a cell whose bounding box is (x_left, y_bot) + (w, h), with optional mirrors.

    flip_x mirrors left-right, flip_y mirrors top-bottom. Expressed as GDS (mx, rot):
    none -> (F, 0); flip_y -> (T, 0); flip_x and flip_y -> (F, 180); flip_x -> (T, 180).
    """
    w = CELL_W if kind_width(kind) == "cell" else STRAP_W
    x = round(x_left + (w if flip_x else 0.0), 4)  # keep on the 5 nm manufacturing grid
    y = round(y_bot + (h if flip_y else 0.0), 4)
    if flip_x and flip_y:
        return Placement(P + kind, x, y, 180, False)
    if flip_x:
        return Placement(P + kind, x, y, 180, True)
    if flip_y:
        return Placement(P + kind, x, y, 0, True)
    return Placement(P + kind, x, y, 0, False)


def kind_width(kind: str) -> str:
    if kind.endswith(("_cent", "_p_cent")) or "wlstrap" in kind or "rowend" in kind \
            or "corner" in kind:
        return "strap"
    return "cell"


def odd_dims(rows: int, cols: int) -> tuple[int, int]:
    """Smallest legal core size holding rows x cols data cells.

    The foundry cells alternate (cell variants, straps, caps) with a period of two, and the
    pattern only closes cleanly at the far edges for an odd number of core rows and core
    columns. With even counts the SRAM-aware KLayout deck reports nwell.2a, via.1a, m2.4,
    psdm and m2.2 errors at the right edge (even columns) and m1.1/m1.2 at the top edge
    (even rows): 931 errors for 64x64, 0 for 65x65 (docs/results/m1-array.md). OpenRAM
    pads its SKY130 arrays the same way. The extra row/column is a spare.
    """
    return rows | 1, cols | 1


def plan_array(rows: int, cols: int, *, allow_even: bool = False) -> ArrayPlan:
    """Placement of a rows x cols core with replica column, dummy row and caps.

    rows and cols must be odd (see odd_dims); allow_even exists only so tests and the
    results doc can reproduce the even-size DRC failure."""
    if rows < 3 or cols < 3:
        raise ValueError("array needs at least 3 rows and 3 columns")
    if not allow_even and (rows % 2 == 0 or cols % 2 == 0):
        raise ValueError(f"core {rows}x{cols}: rows and cols must be odd; use odd_dims() "
                         f"-> {odd_dims(rows, cols)}")
    pl: list[Placement] = []
    G = cols + 1  # replica column + core columns
    H = rows + 1  # dummy row + core rows
    x0, y0 = STRAP_W, CAP_H  # bottom-left of the column/row area (dummy row, replica col)
    width = 2 * STRAP_W + COL_PITCH * G - STRAP_W
    height = 2 * CAP_H + ROW_H * H

    for h in range(H):  # h = 0 dummy row, h = r + 1 core row r
        yb = y0 + ROW_H * h
        a_row = h % 2 == 0  # dummy row and odd core rows use the "a" cell variants
        for g in range(G):  # g = 0 replica column, g = c + 1 core column c
            xl = x0 + COL_PITCH * g
            flip_x = g % 2 == 0  # columns alternate; the replica column is mirrored
            flip_y = not a_row
            if g == 0:
                kind = "openram_sp_cell_opt1a_replica" if a_row else "openram_sp_cell_opt1_replica"
            elif h == 0:
                kind = "openram_sp_cell_opt1a_noblcon"
            else:
                kind = "sram_sp_cell_opt1a" if a_row else "sram_sp_cell_opt1"
            pl.append(_cell(kind, xl, yb, ROW_H, flip_x, flip_y, g, h))
            if g < G - 1:  # wordline strap to the right of this column
                if g == 0:
                    strap = "sram_sp_wlstrap_p"
                elif g % 2 == 1:
                    strap = "sram_sp_wlstrapa" if h == 0 else "sram_sp_wlstrap"
                else:
                    strap = "sram_sp_wlstrapa_p" if a_row else "sram_sp_wlstrap_p"
                pl.append(_cell(strap, xl + CELL_W, yb, ROW_H, False, flip_y, g, h))

    for top in (False, True):  # column caps, bottom ("a" variants, mirrored) and top
        yb = height - CAP_H if top else 0.0
        sfx = "" if top else "a"
        for g in range(G):
            xl = x0 + COL_PITCH * g
            pl.append(_cell(f"sram_sp_colend{sfx}", xl, yb, CAP_H, g % 2 == 1, not top, g))
            if g < G - 1:
                cent = f"sram_sp_colend{sfx}_p_cent" if g % 2 == 0 else f"sram_sp_colend{sfx}_cent"
                pl.append(_cell(cent, xl + CELL_W, yb, CAP_H, False, not top, g))

    for right in (False, True):  # row caps with corners
        xl = width - STRAP_W if right else 0.0
        flip_x = not right
        pl.append(_cell("sram_sp_cornera", xl, 0.0, CAP_H, flip_x, True))
        for h in range(H):
            yb = y0 + ROW_H * h
            if h % 2 == 0:
                pl.append(_cell("sram_sp_rowenda", xl, yb, ROW_H, flip_x, False, -1, h))
            else:
                pl.append(_cell("sram_sp_rowend", xl, yb, ROW_H, flip_x, True, -1, h))
        pl.append(_cell("sram_sp_cornerb" if right else "sram_sp_corner",
                        xl, height - CAP_H, CAP_H, flip_x, False))

    return ArrayPlan(rows, cols, tuple(pl), round(width, 4), round(height, 4),
                     core_x0=round(x0 + COL_PITCH, 4), core_y0=round(y0 + ROW_H, 4))
