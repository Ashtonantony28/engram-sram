import pytest

from engram.verify.env import find_env

ENV = find_env()
NEEDS_EDA = pytest.mark.skipif(
    ENV.magic is None or ENV.netgen is None or ENV.klayout is None or not ENV.has_pdk(),
    reason="Magic / netgen / KLayout / SKY130A not installed (scripts/toolchain.sh)")
NEEDS_SPICE = pytest.mark.skipif(ENV.ngspice is None or not ENV.has_pdk(),
                                 reason="ngspice / SKY130A not installed")
