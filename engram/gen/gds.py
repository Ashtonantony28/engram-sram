"""Write an ArrayPlan to GDS with gdstk, referencing the foundry cells by name.

The foundry cell geometry is copied from the cell library GDS files (one file per cell,
as installed by OpenRAM's `make sky130-install` into technology/sky130/gds_lib)."""

from __future__ import annotations

import math
import os
from pathlib import Path

import gdstk

from .array import ArrayPlan

GDS_LIB = Path(os.environ.get("ENGRAM_CELL_GDS",
                              Path.home() / "eda/openram/technology/sky130/gds_lib"))


def _geom_key(cell: gdstk.Cell) -> tuple:
    polys = sorted((p.layer, p.datatype, tuple(map(tuple, p.points.round(4).tolist())))
                   for p in cell.polygons)
    refs = sorted((r.cell.name, tuple(round(v, 4) for v in r.origin), r.rotation,
                   r.x_reflection) for r in cell.references)
    labels = sorted((lb.text, lb.layer, lb.texttype) for lb in cell.labels)
    return (tuple(polys), tuple(refs), tuple(labels))


def _load_cells(names: set[str], gds_lib: Path) -> dict[str, gdstk.Cell]:
    """Load each foundry cell and its sub-cells.

    Sub-cell names are NOT unique across the cell library files: e.g. the dummy-row cell
    (openram_sp_cell_opt1a_noblcon) carries its own sram_sp_cell_via without the bit-line
    contact. Merging by name would silently strip that contact from every core bitcell
    (found by array LVS in M1), so a sub-cell whose geometry differs from an already
    loaded cell of the same name is renamed after the file that brought it."""
    cells: dict[str, gdstk.Cell] = {}
    for n in sorted(names):
        lib = gdstk.read_gds(str(gds_lib / f"{n}.gds"))
        if n not in {c.name for c in lib.cells}:
            raise KeyError(f"{n} not found in {gds_lib}")
        # children before parents, so a renamed child is seen by its parent's key
        for c in _bottom_up(lib):
            if c.name in cells and c.name != n:
                if _geom_key(cells[c.name]) == _geom_key(c):
                    _retarget(lib, c, cells[c.name])
                    continue
                c.name = f"{c.name}__{n.removeprefix('sky130_fd_bd_sram__')}"
            cells.setdefault(c.name, c)
    return cells


def _bottom_up(lib: gdstk.Library) -> list[gdstk.Cell]:
    order: list[gdstk.Cell] = []
    seen: set[int] = set()

    def visit(c: gdstk.Cell) -> None:
        if id(c) in seen:
            return
        seen.add(id(c))
        for r in c.references:
            visit(r.cell)
        order.append(c)

    for c in lib.top_level():
        visit(c)
    return order


def _retarget(lib: gdstk.Library, old: gdstk.Cell, new: gdstk.Cell) -> None:
    """Point references to `old` (a duplicate) at the identical already-loaded `new`."""
    for c in lib.cells:
        for r in c.references:
            if r.cell is old:
                r.cell = new


# bitcell pin label positions (cell coordinates) and GDS label layers, from the cell GDS
_PIN = {"BL": ((0.425, 1.16), (68, 5)), "BR": ((0.79, 1.16), (68, 5)),
        "WL": ((0.605, 1.385), (66, 5)), "VGND": ((0.035, 0.04), (68, 5)),
        "VPWR": ((1.165, 0.04), (68, 5)), "VPB": ((1.165, 0.18), (64, 5)),
        "VNB": ((0.035, 0.2), (64, 59))}


def _xform(p, xy: tuple[float, float]) -> tuple[float, float]:
    x, y = xy
    if p.mx:
        y = -y
    if p.rot == 180:
        x, y = -x, -y
    return round(p.x + x, 4), round(p.y + y, 4)


def array_labels(plan: ArrayPlan) -> list[gdstk.Label]:
    """Top-level net labels matching engram.gen.netlist.array_ports (for LVS)."""
    from .netlist import _bit, _wl

    labels = []
    cells = {(p.g, p.h): p for p in plan.placements if "sp_cell" in p.cell}
    top = plan.rows  # top row index h
    for g in range(plan.cols + 1):
        bl, br = _bit(g)
        for name, pin in ((bl, "BL"), (br, "BR")):
            (xy, (lay, tt)) = _PIN[pin]
            labels.append(gdstk.Label(name, _xform(cells[g, top], xy), layer=lay, texttype=tt))
    for h in range(plan.rows + 1):
        xy, (lay, tt) = _PIN["WL"]
        labels.append(gdstk.Label(_wl(h), _xform(cells[1, h], xy), layer=lay, texttype=tt))
    for name, pin in (("vdd", "VPWR"), ("gnd", "VGND"), ("vpb", "VPB"), ("vnb", "VNB")):
        xy, (lay, tt) = _PIN[pin]
        labels.append(gdstk.Label(name, _xform(cells[1, 1], xy), layer=lay, texttype=tt))
    return labels


def write_array_gds(plan: ArrayPlan, out: str | Path, top: str | None = None,
                    gds_lib: Path = GDS_LIB, labels: bool = True) -> str:
    top = top or f"engram_array_{plan.rows}x{plan.cols}"
    lib = gdstk.Library(unit=1e-6, precision=5e-9)
    cells = _load_cells({p.cell for p in plan.placements}, gds_lib)
    for c in cells.values():
        lib.add(c)
    t = lib.new_cell(top)
    for p in plan.placements:
        t.add(gdstk.Reference(cells[p.cell], (p.x, p.y), rotation=math.radians(p.rot),
                              x_reflection=p.mx))
    if labels:
        t.add(*array_labels(plan))
    lib.write_gds(str(out))
    return top


def flatten_for_lvs(gds: str | Path, top: str, out: str | Path) -> str:
    """Write a flat copy of `top` keeping only its own (top-level) labels.

    Flattening in gdstk rather than in Magic matters: the cell library splits shared
    contacts into half-cuts across neighbouring cells, which only become whole once the
    geometry is merged. Sub-cell pin labels (bl, WL, ...) are dropped so that each net is
    named by the array's own top-level label."""
    lib = gdstk.read_gds(str(gds))
    src = next(c for c in lib.cells if c.name == top)
    own = [gdstk.Label(lb.text, lb.origin, layer=lb.layer, texttype=lb.texttype)
           for lb in src.labels]
    flat = src.copy(f"{top}_flat")
    flat.flatten()
    flat.remove(*flat.labels)
    flat.add(*own)
    new = gdstk.Library(unit=lib.unit, precision=lib.precision)
    new.add(flat)
    new.write_gds(str(out))
    return flat.name
