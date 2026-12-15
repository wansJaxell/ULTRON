import json

from voice import telemetri


def test_parse_gpu_line():
    assert telemetri.parse_gpu("37, 6299, 8188\n") == {"gpu": 37, "vram_used_gb": 6.15, "vram_total_gb": 8.0}


def test_parse_gpu_garbage():
    assert telemetri.parse_gpu("hata") == {"gpu": None, "vram_used_gb": None, "vram_total_gb": None}


async def test_snapshot_shape(monkeypatch):
    async def fake_gpu():
        return "50, 1024, 8192"

    monkeypatch.setattr(telemetri, "_query_gpu", fake_gpu)
    s = await telemetri.snapshot()
    assert s["type"] == "telemetry"
    assert s["gpu"] == 50 and s["vram_total_gb"] == 8.0
    assert 0 <= s["cpu"] <= 100
    assert s["ram_total_gb"] > 0 and 0 < s["ram_used_gb"] <= s["ram_total_gb"]


async def test_snapshot_without_nvidia(monkeypatch):
    async def boom():
        raise FileNotFoundError("nvidia-smi")

    monkeypatch.setattr(telemetri, "_query_gpu", boom)
    s = await telemetri.snapshot()
    assert s["gpu"] is None and s["cpu"] is not None


def test_model_name(tmp_path):
    p = tmp_path / "openclaw.json"
    p.write_text(json.dumps({"agents": {"defaults": {"model": {"primary": "ollama/qwen3.5:9b"}}}}))
    assert telemetri.model_name(p) == "qwen3.5:9b"


def test_model_name_missing(tmp_path):
    assert telemetri.model_name(tmp_path / "yok.json") == "BİLİNMİYOR"
