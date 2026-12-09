"""Minimal layout + netlist object model for Engram's own leaf cells (ADR 0002).

A Cell holds rectangles on named layers (engram/tech/sky130A.json), text labels, child
placements and the transistor list that is its schematic. The same object writes the GDS
and the LVS netlist, so layout and schematic come from one description."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

import gdstk

from .rules import snap

_TECH = json.loads(resources.files("engram.tech").joinpath("sky130A.json").read_text())
LAYERS: dict[str, tuple[int, int]] = {k: tuple(v) for k, v in _TECH["gds_layers"].items()}
LAYERS.setdefault("poly.label", (66, 5))
LAYERS.setdefault("pwell.label", (64, 59))
LAYERS.setdefault("nwell.label", (64, 5))


@dataclass(frozen=True)
class Rect:
    layer: str
    x0: float
    y0: float
    x1: float
    y1: float

    def __post_init__(self):
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError(f"empty rect {self}")

    @property
    def w(self) -> float:
        return round(self.x1 - self.x0, 4)

    @property
    def h(self) -> float:
        return round(self.y1 - self.y0, 4)

    @property
    def cx(self) -> float:
        return round((self.x0 + self.x1) / 2, 4)

    @property
    def cy(self) -> float:
        return round((self.y0 + self.y1) / 2, 4)

    def moved(self, dx: float, dy: float, mx: bool = False, my: bool = False) -> Rect:
        x0, x1 = (-self.x1, -self.x0) if mx else (self.x0, self.x1)
        y0, y1 = (-self.y1, -self.y0) if my else (self.y0, self.y1)
        return Rect(self.layer, snap(x0 + dx), snap(y0 + dy), snap(x1 + dx), snap(y1 + dy))


@dataclass(frozen=True)
class Label:
    text: str
    layer: str  # a drawing layer; written on its .label purpose
    x: float
    y: float


@dataclass(frozen=True)
class Device:
    model: str  # sky130_fd_pr__nfet_01v8 / pfet_01v8
    d: str
    g: str
    s: str
    b: str
    w: float
    l: float  # noqa: E741 - transistor length, the standard name

    def spice(self, i: int) -> str:
        return (f"X{i} {self.d} {self.g} {self.s} {self.b} {self.model} "
                f"w={self.w:g} l={self.l:g}")


@dataclass
class Cell:
    name: str
    rects: list[Rect] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)
    devices: list[Device] = field(default_factory=list)
    ports: list[str] = field(default_factory=list)
    terminals: dict[str, Rect] = field(default_factory=dict)  # named shapes for routing

    def add(self, layer: str, x0: float, y0: float, x1: float, y1: float) -> Rect:
        r = Rect(layer, snap(x0), snap(y0), snap(x1), snap(y1))
        self.rects.append(r)
        return r

    def label(self, text: str, layer: str, x: float, y: float) -> None:
        self.labels.append(Label(text, layer, snap(x), snap(y)))

    def pin(self, text: str, r: Rect) -> None:
        """Make a shape a port: a pin-purpose copy of it plus a label at its centre (this
        is how Magic's sky130 GDS input recognises ports)."""
        self.label(text, r.layer, r.cx, r.cy)
        if f"{r.layer}.pin" in LAYERS:
            self.rects.append(Rect(f"{r.layer}.pin", r.x0, r.y0, r.x1, r.y1))
        if text not in self.ports:
            self.ports.append(text)

    def merge(self, other: Cell, dx: float = 0, dy: float = 0, mx: bool = False,
              my: bool = False, rename: dict[str, str] | None = None,
              prefix: str = "") -> None:
        """Flatten `other` into this cell. Net names map through `rename`; nets not in it
        get `prefix` (so internal nodes of two copies stay distinct)."""
        rename = rename or {}

        def net(n: str) -> str:
            return rename.get(n, prefix + n)

        self.rects += [r.moved(dx, dy, mx, my) for r in other.rects]
        for lb in other.labels:
            if lb.text in rename:
                x = -lb.x if mx else lb.x
                y = -lb.y if my else lb.y
                self.labels.append(Label(rename[lb.text], lb.layer, snap(x + dx),
                                         snap(y + dy)))
        self.devices += [Device(d.model, net(d.d), net(d.g), net(d.s), net(d.b), d.w, d.l)
                         for d in other.devices]
        for k, r in other.terminals.items():
            self.terminals[prefix + k] = r.moved(dx, dy, mx, my)

    def bbox(self, layers: tuple[str, ...] | None = None) -> tuple[float, float, float, float]:
        rs = [r for r in self.rects if layers is None or r.layer in layers]
        return (min(r.x0 for r in rs), min(r.y0 for r in rs), max(r.x1 for r in rs),
                max(r.y1 for r in rs))

    # ---- output -------------------------------------------------------------------
    def to_gdstk(self) -> gdstk.Cell:
        c = gdstk.Cell(self.name)
        for r in self.rects:
            lay, dt = LAYERS[r.layer]
            c.add(gdstk.rectangle((r.x0, r.y0), (r.x1, r.y1), layer=lay, datatype=dt))
        for lb in self.labels:
            lay, tt = LAYERS.get(f"{lb.layer}.label", LAYERS[lb.layer])
            c.add(gdstk.Label(lb.text, (lb.x, lb.y), layer=lay, texttype=tt))
        return c

    def write_gds(self, path: str | Path) -> Path:
        lib = gdstk.Library(unit=1e-6, precision=5e-9)
        lib.add(self.to_gdstk())
        lib.write_gds(str(path))
        return Path(path)

    def spice(self) -> str:
        lines = [f".subckt {self.name} " + " ".join(self.ports)]
        lines += [d.spice(i) for i, d in enumerate(self.devices)]
        lines.append(".ends")
        return "\n".join(lines) + "\n"
