"""Check engram/tech/sky130A.json against the installed PDK (skips without it)."""

import re

import pytest

from engram.spec.tech import load_tech
from engram.verify.env import find_env

ENV = find_env()
pytestmark = pytest.mark.eda
needs_pdk = pytest.mark.skipif(not ENV.has_pdk(), reason="SKY130A PDK not installed")


@needs_pdk
def test_routing_matches_techlef():
    tlef = (ENV.pdk / "libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef").read_text()
    t = load_tech()
    for name in ("met1", "met2", "met3", "met4", "met5"):
        blk = re.search(rf"LAYER {name}\b(.*?)END {name}", tlef, re.DOTALL).group(1)
        r = t.routing(name)
        assert re.search(rf"DIRECTION {r.direction}", blk)
        assert float(re.search(r"\n\s*PITCH ([0-9.]+)", blk).group(1)) == r.pitch
        assert float(re.search(r"\n\s*OFFSET ([0-9.]+)", blk).group(1)) == r.offset
        assert float(re.search(r"\n\s*WIDTH ([0-9.]+)", blk).group(1)) == r.width


@needs_pdk
def test_gds_layers_match_klayout_layer_map():
    lyp = (ENV.pdk / "libs.tech/klayout/tech/sky130A.lyp").read_text()
    pat = r"<name>(\S+) - [^<]*</name>.*?<source>(\d+/\d+)@1</source>"
    pairs = dict(re.findall(pat, lyp, re.DOTALL))
    t = load_tech()
    for name, (layer, dt) in t.raw["gds_layers"].items():
        key = name if "." in name else f"{name}.drawing"
        if name == "prBoundary":
            key = "prBoundary.boundary"
        assert pairs.get(key) == f"{layer}/{dt}", name
