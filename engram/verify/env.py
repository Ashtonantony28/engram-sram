"""Locate external EDA tools and the PDK. Paths come from the environment first, then the
defaults that scripts/toolchain.sh installs into."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

HOME = Path.home()


def _tool(env: str, default: Path, exe: str) -> Path | None:
    if os.environ.get(env):
        return Path(os.environ[env])
    if default.exists():
        return default
    found = shutil.which(exe)
    return Path(found) if found else None


@dataclass(frozen=True)
class Env:
    magic: Path | None
    netgen: Path | None
    ngspice: Path | None
    klayout: Path | None
    pdk_root: Path

    @property
    def pdk(self) -> Path:
        return self.pdk_root / "sky130A"

    @property
    def magicrc(self) -> Path:
        return self.pdk / "libs.tech" / "magic" / "sky130A.magicrc"

    @property
    def netgen_setup(self) -> Path:
        return self.pdk / "libs.tech" / "netgen" / "sky130A_setup.tcl"

    def has_pdk(self) -> bool:
        return self.magicrc.exists()

    def missing(self) -> list[str]:
        out = [n for n in ("magic", "netgen", "ngspice") if getattr(self, n) is None]
        if not self.has_pdk():
            out.append(f"PDK ({self.pdk})")
        return out


def find_env() -> Env:
    return Env(
        magic=_tool("MAGIC", HOME / "eda/bin/magic", "magic"),
        netgen=_tool("NETGEN", HOME / "eda/bin/netgen", "netgen"),
        ngspice=_tool("NGSPICE", Path("/nonexistent"), "ngspice"),
        klayout=_tool("KLAYOUT", Path("/nonexistent"), "klayout"),
        pdk_root=Path(os.environ.get("PDK_ROOT", HOME / "pdk")),
    )
