import json

import pytest

from engram.spec.org import Organisation, default_organisation, legal_organisations
from engram.spec.request import Request, RequestError, load_requests, parse_size


def test_flagship_request():
    r = Request(512, 64, write_size=8)
    assert r.name == "engram_sky130_512x64"
    assert r.capacity_bits == 32768 and r.addr_bits == 9 and r.mask_lanes == 8


@pytest.mark.parametrize("kw", [
    dict(words=8, bits=64), dict(words=8192, bits=64), dict(words=512, bits=4),
    dict(words=512, bits=256), dict(words=500, bits=64), dict(words=512, bits=64, mux=3),
    dict(words=512, bits=64, write_size=7), dict(words=512, bits=64, ports="1r1w"),
    dict(words=512, bits=64, banks=2), dict(words=512, bits=64, name="bad-name"),
])
def test_rejects_outside_envelope(kw):
    with pytest.raises(RequestError):
        Request(**kw)


def test_fakeram_roundtrip(tmp_path):
    entries = {"srams": [{"name": "fakeram130_512x64", "width": 64, "depth": 512, "banks": 1},
                         {"name": "x", "width": 32, "depth": 256, "banks": 1, "foo": 1}]}
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps(entries))
    reqs = load_requests(p)
    assert (reqs[0].words, reqs[0].bits) == (512, 64)
    assert reqs[1].to_fakeram() == entries["srams"][1]


def test_parse_size():
    assert parse_size("512x64") == (512, 64)
    with pytest.raises(RequestError):
        parse_size("512by64")


def test_organisations_512x64():
    orgs = legal_organisations(Request(512, 64))
    assert [(o.mux, o.rows, o.cols) for o in orgs] == [
        (1, 512, 64), (2, 256, 128), (4, 128, 256), (8, 64, 512)]
    assert default_organisation(Request(512, 64)).mux == 2
    assert Organisation(512, 64, 4).row_addr_bits == 7
    assert Organisation(512, 64, 4).col_addr_bits == 2


def test_organisation_limits():
    # 16 words: only mux 1 keeps >= 16 rows
    assert [o.mux for o in legal_organisations(Request(16, 8))] == [1]
    # 4096 x 128: only mux 8 keeps rows <= 512 (512 rows x 1024 cols, at the column limit)
    assert [o.mux for o in legal_organisations(Request(4096, 128))] == [8]
    assert [o.mux for o in legal_organisations(Request(4096, 64))] == [8]
