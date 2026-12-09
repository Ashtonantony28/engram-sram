"""Memory request: what the user asks the compiler for.

The JSON format is a superset of bsg_fakeram's per-SRAM entry ({"name", "width", "depth",
"banks"}) so an ORFS design that uses fakeram can be re-targeted to Engram unchanged
(PLAN.md sec. 3, differentiator 4). Extra keys are Engram-specific and optional.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

# v1 envelope (PLAN.md G1 / decision D4).
MIN_WORDS, MAX_WORDS = 16, 4096
MIN_BITS, MAX_BITS = 8, 128
LEGAL_MUX = (1, 2, 4, 8)
LEGAL_PORTS = ("1rw",)  # D3: 1RW only in v1


class RequestError(ValueError):
    """A request outside the supported envelope or internally inconsistent."""


@dataclass(frozen=True)
class Request:
    words: int
    bits: int
    name: str = ""
    write_size: int | None = None  # bits per write-mask lane; None = no mask
    ports: str = "1rw"
    mux: int | None = None  # None = let the explorer choose
    banks: int = 1
    extras: dict = field(default_factory=dict, compare=False)

    def __post_init__(self) -> None:
        if not self.name:
            object.__setattr__(self, "name", f"engram_sky130_{self.words}x{self.bits}")
        self.validate()

    # -- validation ---------------------------------------------------------------
    def validate(self) -> None:
        w, b = self.words, self.bits
        if not isinstance(w, int) or not isinstance(b, int):
            raise RequestError("words and bits must be integers")
        if not MIN_WORDS <= w <= MAX_WORDS:
            raise RequestError(f"words={w} outside [{MIN_WORDS}, {MAX_WORDS}]")
        if not MIN_BITS <= b <= MAX_BITS:
            raise RequestError(f"bits={b} outside [{MIN_BITS}, {MAX_BITS}]")
        if w & (w - 1):
            raise RequestError(f"words={w} must be a power of two (decoder is binary, v1)")
        if self.ports not in LEGAL_PORTS:
            raise RequestError(f"ports={self.ports!r} not supported in v1 (only {LEGAL_PORTS})")
        if self.banks != 1:
            raise RequestError("banks != 1 is not supported in v1")
        if self.mux is not None:
            if self.mux not in LEGAL_MUX:
                raise RequestError(f"mux={self.mux} not in {LEGAL_MUX}")
            if w % self.mux:
                raise RequestError(f"words={w} not divisible by mux={self.mux}")
        if self.write_size is not None:
            if self.write_size <= 0 or b % self.write_size:
                raise RequestError(f"write_size={self.write_size} must divide bits={b}")
        if not self.name.replace("_", "").isalnum():
            raise RequestError(f"name={self.name!r}: use letters, digits and '_' only")

    # -- derived ------------------------------------------------------------------
    @property
    def capacity_bits(self) -> int:
        return self.words * self.bits

    @property
    def addr_bits(self) -> int:
        return (self.words - 1).bit_length()

    @property
    def mask_lanes(self) -> int:
        return 0 if self.write_size is None else self.bits // self.write_size

    # -- (de)serialisation --------------------------------------------------------
    @classmethod
    def from_fakeram(cls, entry: dict) -> Request:
        """Build from one bsg_fakeram "srams" entry (width=bits, depth=words)."""
        known = {"name", "width", "depth", "banks", "write_size", "ports", "mux"}
        return cls(
            words=entry["depth"],
            bits=entry["width"],
            name=entry.get("name", ""),
            banks=entry.get("banks", 1),
            write_size=entry.get("write_size"),
            ports=entry.get("ports", "1rw"),
            mux=entry.get("mux"),
            extras={k: v for k, v in entry.items() if k not in known},
        )

    def to_fakeram(self) -> dict:
        d = {"name": self.name, "width": self.bits, "depth": self.words, "banks": self.banks}
        for k in ("write_size", "mux"):
            if getattr(self, k) is not None:
                d[k] = getattr(self, k)
        if self.ports != "1rw":
            d["ports"] = self.ports
        d.update(self.extras)
        return d

    def to_dict(self) -> dict:
        return asdict(self)


def parse_size(text: str) -> tuple[int, int]:
    """'512x64' -> (512, 64)."""
    try:
        w, b = text.lower().split("x")
        return int(w), int(b)
    except ValueError as e:
        raise RequestError(f"size {text!r} must look like WORDSxBITS, e.g. 512x64") from e


def load_requests(path: str | Path) -> list[Request]:
    """Load a JSON file: either a fakeram-style {"srams": [...]} or a list of entries."""
    data = json.loads(Path(path).read_text())
    entries = data["srams"] if isinstance(data, dict) else data
    return [Request.from_fakeram(e) for e in entries]
