"""Canlı sistem verisi (HUD panelleri için): CPU, RAM, GPU, VRAM, model adı."""
import asyncio
import json
from pathlib import Path

import psutil

CONFIG_PATH = Path.home() / ".openclaw" / "openclaw.json"
_EMPTY_GPU = {"gpu": None, "vram_used_gb": None, "vram_total_gb": None}


def parse_gpu(csv_line: str) -> dict:
    try:
        util, used, total = (float(x) for x in csv_line.strip().splitlines()[0].split(","))
    except (ValueError, IndexError):
        return dict(_EMPTY_GPU)
    return {"gpu": int(util), "vram_used_gb": round(used / 1024, 2), "vram_total_gb": round(total / 1024, 2)}


async def _query_gpu() -> str:
    proc = await asyncio.create_subprocess_exec(
        "nvidia-smi",
        "--query-gpu=utilization.gpu,memory.used,memory.total",
        "--format=csv,noheader,nounits",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    out, _ = await asyncio.wait_for(proc.communicate(), timeout=3)
    return out.decode(errors="replace")


async def snapshot() -> dict:
    mem = psutil.virtual_memory()
    try:
        gpu = parse_gpu(await _query_gpu())
    except (OSError, asyncio.TimeoutError):
        gpu = dict(_EMPTY_GPU)
    return {
        "type": "telemetry",
        "cpu": round(psutil.cpu_percent(interval=None)),
        "ram_used_gb": round((mem.total - mem.available) / 1024**3, 2),
        "ram_total_gb": round(mem.total / 1024**3, 2),
        **gpu,
    }


def model_name(path: Path = CONFIG_PATH) -> str:
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        primary = cfg["agents"]["defaults"]["model"]["primary"]
    except (OSError, ValueError, KeyError, TypeError):
        return "BİLİNMİYOR"
    return primary.split("/", 1)[-1]
