"""Technology description loader (layers, routing grid, corners). See ADR 0003."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from importlib import resources


@dataclass(frozen=True)
class RoutingLayer:
    name: str
    direction: str
    pitch: float
    offset: float
    width: float

    def on_track(self, coord_um: float, tol: float = 1e-6) -> bool:
        """True if a pin centre lies on this layer's routing track grid."""
        k = (coord_um - self.offset) / self.pitch
        return abs(k - round(k)) * self.pitch < tol


@dataclass(frozen=True)
class Tech:
    name: str
    raw: dict

    @property
    def grid_um(self) -> float:
        return self.raw["grid_um"]

    def layer(self, name: str) -> tuple[int, int]:
        return tuple(self.raw["gds_layers"][name])  # type: ignore[return-value]

    def routing(self, name: str) -> RoutingLayer:
        r = self.raw["routing"][name]
        return RoutingLayer(name, r["direction"], r["pitch"], r["offset"], r["width"])

    @property
    def corners(self) -> dict:
        return self.raw["corners"]

    def on_grid(self, coord_um: float) -> bool:
        k = coord_um / self.grid_um
        return abs(k - round(k)) < 1e-6


@cache
def load_tech(name: str = "sky130A") -> Tech:
    text = resources.files("engram.tech").joinpath(f"{name}.json").read_text()
    return Tech(name, json.loads(text))
