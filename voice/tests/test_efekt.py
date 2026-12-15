import copy

from voice.efekt import build_filter, load_settings


def base():
    return copy.deepcopy(load_settings())


def test_pitch_minus5():
    f = build_filter(base())
    assert "asetrate=24000*0.7492" in f
    assert "atempo=1.3348" in f


def test_ring_mod():
    f = build_filter(base())
    assert "aeval=" in f
    assert "sin(2*PI*40*t)" in f
    assert "0.35" in f


def test_order():
    f = build_filter(base())
    names = ["asetrate", "aeval", "flanger", "aecho", "bass", "acompressor"]
    positions = [f.index(n) for n in names]
    assert positions == sorted(positions)


def test_optional_off():
    s = base()
    s["ring_mix"] = 0
    s["compress"] = False
    f = build_filter(s)
    assert "aeval" not in f
    assert "acompressor" not in f
