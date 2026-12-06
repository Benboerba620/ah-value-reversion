import pytest

from avr.symbols import normalize


@pytest.mark.parametrize("raw,sym,market", [
    ("600036", "600036.SH", "A"), ("SH600036", "600036.SH", "A"), ("000333.sz", "000333.SZ", "A"),
    ("300750", "300750.SZ", "A"), ("688981", "688981.SH", "A"), ("830799", "830799.BJ", "A"),
    ("700", "00700.HK", "HK"), ("0700.HK", "00700.HK", "HK"), ("HK00939", "00939.HK", "HK"), ("00700", "00700.HK", "HK"),
])
def test_normalize(raw, sym, market):
    s = normalize(raw)
    assert s.symbol == sym and s.market == market


@pytest.mark.parametrize("raw", ["", "abc", "1234567", "100000"])
def test_bad_codes(raw):
    with pytest.raises(ValueError):
        normalize(raw)
