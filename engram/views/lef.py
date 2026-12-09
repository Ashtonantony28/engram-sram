"""Minimal LEF macro reader: size, pins (direction, layer, rectangles) and OBS layers.

Enough to compare baselines and to check pin placement against the routing grid
(PLAN.md differentiator 3). Not a general LEF parser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from engram.spec.tech import Tech, load_tech


@dataclass
class PinShape:
    layer: str
    rect: tuple[float, float, float, float]

    @property
    def centre(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.rect
        return (x0 + x1) / 2, (y0 + y1) / 2


@dataclass
class Pin:
    name: str
    direction: str = ""
    use: str = "SIGNAL"
    shapes: list[PinShape] = field(default_factory=list)


@dataclass
class Macro:
    name: str
    width: float = 0.0
    height: float = 0.0
    pins: dict[str, Pin] = field(default_factory=dict)
    obs_layers: set[str] = field(default_factory=set)

    @property
    def area_um2(self) -> float:
        return self.width * self.height

    def signal_pins(self) -> list[Pin]:
        return [p for p in self.pins.values() if p.use not in ("POWER", "GROUND")]

    def pin_layers(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for p in self.signal_pins():
            for s in p.shapes:
                out[s.layer] = out.get(s.layer, 0) + 1
        return out

    def on_track_fraction(self, tech: Tech | None = None) -> float:
        """Fraction of signal-pin shapes whose centre is on its layer's routing track.

        Vertical layers: x must be on track; horizontal layers: y must be on track.
        Shapes on layers without a routing grid count as off-track.
        """
        tech = tech or load_tech()
        n = ok = 0
        for p in self.signal_pins():
            for s in p.shapes:
                n += 1
                if s.layer not in tech.raw["routing"]:
                    continue
                r = tech.routing(s.layer)
                cx, cy = s.centre
                ok += r.on_track(cx if r.direction == "VERTICAL" else cy, tol=1e-3)
        return ok / n if n else 0.0


_TOK = re.compile(r"[^\s;]+|;")


def read_lef(path: str | Path, macro: str | None = None) -> Macro:
    toks = _TOK.findall(Path(path).read_text())
    i, found = 0, None
    while i < len(toks):
        if toks[i] == "MACRO":
            name = toks[i + 1]
            m, i = _macro(toks, i + 2, name)
            if macro is None or name == macro:
                found = m
                break
        i += 1
    if found is None:
        raise ValueError(f"no MACRO {macro or ''} in {path}")
    return found


def _macro(toks: list[str], i: int, name: str) -> tuple[Macro, int]:
    m = Macro(name)
    while i < len(toks):
        t = toks[i]
        if t == "END" and i + 1 < len(toks) and toks[i + 1] == name:
            return m, i + 2
        if t == "SIZE":
            m.width, m.height = float(toks[i + 1]), float(toks[i + 3])
            i += 4
        elif t == "PIN":
            pin, i = _pin(toks, i + 2, toks[i + 1])
            m.pins[pin.name] = pin
        elif t == "OBS":
            i += 1
            while toks[i] != "END":
                if toks[i] == "LAYER":
                    m.obs_layers.add(toks[i + 1])
                i += 1
            i += 1
        else:
            i += 1
    return m, i


def _pin(toks: list[str], i: int, name: str) -> tuple[Pin, int]:
    p, layer = Pin(name), ""
    while i < len(toks):
        t = toks[i]
        if t == "END" and toks[i + 1] == name:
            return p, i + 2
        if t == "DIRECTION":
            p.direction = toks[i + 1]
        elif t == "USE":
            p.use = toks[i + 1]
        elif t == "LAYER":
            layer = toks[i + 1]
        elif t == "RECT":
            j = i + 1
            if toks[j] == "MASK":
                j += 2
            p.shapes.append(PinShape(layer, tuple(float(x) for x in toks[j:j + 4])))
        i += 1
    return p, i
