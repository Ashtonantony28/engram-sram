"""Array organisation: how words x bits fold into rows x columns.

rows = words / mux, columns = bits * mux. A real compiler keeps the array roughly square
(short bitlines and wordlines) and inside the limits the periphery is designed for. The
limits here are planning values for v1 and are revisited in M3/M4 once the sense amp and
wordline driver are characterised (PLAN.md sec. 5).
"""

from __future__ import annotations

from dataclasses import dataclass

from .request import LEGAL_MUX, Request

MIN_ROWS, MAX_ROWS = 16, 512  # bitline length limits (cells per bitline)
MAX_COLS = 1024  # wordline length limit (cells per wordline)


@dataclass(frozen=True)
class Organisation:
    words: int
    bits: int
    mux: int

    @property
    def rows(self) -> int:
        return self.words // self.mux

    @property
    def cols(self) -> int:
        return self.bits * self.mux

    @property
    def row_addr_bits(self) -> int:
        return (self.rows - 1).bit_length()

    @property
    def col_addr_bits(self) -> int:
        return (self.mux - 1).bit_length()

    @property
    def aspect(self) -> float:
        """Array aspect in cells (cols/rows); real aspect also needs the bitcell size."""
        return self.cols / self.rows

    def __str__(self) -> str:
        return f"{self.words}x{self.bits} mux{self.mux}: {self.rows} rows x {self.cols} cols"


def legal_organisations(req: Request) -> list[Organisation]:
    """All organisations of a request that fit the v1 row/column limits."""
    muxes = (req.mux,) if req.mux else LEGAL_MUX
    out = []
    for m in muxes:
        if req.words % m:
            continue
        o = Organisation(req.words, req.bits, m)
        if MIN_ROWS <= o.rows <= MAX_ROWS and o.cols <= MAX_COLS:
            out.append(o)
    return out


def default_organisation(req: Request) -> Organisation:
    """Pick the organisation whose cell-count aspect is closest to square (log distance)."""
    import math

    orgs = legal_organisations(req)
    if not orgs:
        raise ValueError(f"no legal organisation for {req.words}x{req.bits}")
    return min(orgs, key=lambda o: (abs(math.log2(o.aspect)), o.mux))
