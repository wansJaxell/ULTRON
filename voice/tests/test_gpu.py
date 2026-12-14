import pytest

from voice import gpu


def test_parse_util():
    assert gpu.parse_util("100\n") == 100
    assert gpu.parse_util(" 7 ") == 7
    assert gpu.parse_util("garbage") is None
    assert gpu.parse_util("") is None


@pytest.mark.parametrize("out,expected", [("85\n", True), ("10\n", False)])
async def test_is_busy(monkeypatch, out, expected):
    async def fake():
        return out

    monkeypatch.setattr(gpu, "_query", fake)
    assert await gpu.is_busy() is expected


async def test_is_busy_no_command(monkeypatch):
    async def boom():
        raise FileNotFoundError("nvidia-smi")

    monkeypatch.setattr(gpu, "_query", boom)
    assert await gpu.is_busy() is False
