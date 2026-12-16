"""ComfyUI ile görsel üretimi: GPU sırası ve dosya kaydı kodda, modele bırakılmaz.

Sıra: video işi çalışıyorsa bekle -> istemi İngilizceye çevir -> yerel dil modelini ekran kartından boşalt
-> ComfyUI kapalıysa başlat -> iş akışını gönder -> çıktıyı ULTRON-isleri/gorseller/<tarih>/ altına kopyala.
"""
import asyncio
import copy
import json
import random
import re
import shutil
import subprocess
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import AsyncIterator, Awaitable, Callable

from voice.ajan import AgentEvent
from voice.beyin import CoreUnavailable

COMFY_URL = "http://127.0.0.1:8188"
COMFY_APP = Path(r"C:\pinokio\api\comfy.git\app")
PROMPT_NODE, SEED_NODE, OUTPUT_NODE = "4", "7", "9"
VIDEO_JOBS = ("h3_runner", "film.py")  # Patron'un video üretim betikleri
TRANSLATE_PROMPT = (
    "Aşağıdaki Türkçe görsel isteğini, görsel üretim modeli için tek satırlık İngilizce bir istem (prompt) "
    "olarak yaz. Yalnızca istemi yaz, açıklama ekleme. İstek: "
)


def _slug(text: str, words: int = 3) -> str:
    t = unicodedata.normalize("NFKD", text.replace("ı", "i").replace("İ", "i").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return "-".join(re.sub(r"[^a-z0-9\s]", "", t).split()[:words]) or "gorsel"


class ComfyHttp:
    """ComfyUI HTTP API (yalnızca bu bilgisayar)."""

    def __init__(self, base: str = COMFY_URL) -> None:
        self._base = base

    def _call(self, path: str, body: dict | None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self._base + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    async def get(self, path: str) -> dict:
        return await asyncio.to_thread(self._call, path, None)

    async def post(self, path: str, body: dict) -> dict:
        return await asyncio.to_thread(self._call, path, body)


def video_busy() -> bool:
    """Patron'un video üretim işi çalışıyor mu? (ekran kartına dokunmamak için)"""
    import psutil

    for p in psutil.process_iter(["cmdline"]):
        try:
            cmd = " ".join(p.info["cmdline"] or [])
        except Exception:
            continue
        if any(job in cmd for job in VIDEO_JOBS):
            return True
    return False


def start_comfy() -> None:
    """Pinokio'daki ComfyUI'yi arka planda başlat (pencere açmadan)."""
    python = COMFY_APP / "env" / "Scripts" / "python.exe"
    subprocess.Popen(
        [str(python), "main.py"], cwd=str(COMFY_APP),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0),
    )


async def unload_ollama(model: str = "qwen3.5:9b") -> None:
    """Yerel dil modelini ekran kartından boşalt (bir sonraki konuşmada kendiliğinden yüklenir)."""
    def call():
        body = json.dumps({"model": model, "keep_alive": 0}).encode()
        req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()
    try:
        await asyncio.to_thread(call)
    except Exception:
        pass


class ImageMaker:
    def __init__(
        self,
        comfy,
        *,
        workflow_path: str,
        folder: str,
        comfy_output: str = str(COMFY_APP / "output"),
        translate: Callable[[str], Awaitable[str]] | None = None,
        unload_llm: Callable[[], Awaitable[None]] = unload_ollama,
        video_busy: Callable[[], bool] = video_busy,
        start_comfy: Callable[[], None] = start_comfy,
        poll_s: float = 3.0,
        wait_s: float = 30.0,
        max_wait_s: float = 1800.0,
        start_timeout_s: float = 180.0,
        gen_timeout_s: float = 600.0,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._comfy = comfy
        self._workflow = json.loads(Path(workflow_path).read_text(encoding="utf-8"))
        self._folder = folder
        self._out = Path(comfy_output)
        self._translate = translate
        self._unload = unload_llm
        self._video_busy = video_busy
        self._start = start_comfy
        self._poll = poll_s
        self._wait = wait_s
        self._max_wait = max_wait_s
        self._start_timeout = start_timeout_s
        self._gen_timeout = gen_timeout_s
        self._now = now

    async def run(self, request: str, *, key: str) -> AsyncIterator[AgentEvent]:
        loop = asyncio.get_running_loop()
        # 1) Video işi ekran kartını kullanıyorsa bekle (GPU'ya hiç dokunmadan).
        if self._video_busy():
            yield AgentEvent("note", text="ekran kartı video için meşgul, görsel sırada bekliyor")
            deadline = loop.time() + self._max_wait
            while self._video_busy():
                if loop.time() > deadline:
                    raise CoreUnavailable("video işi bitmedi, görsel üretilmedi")
                await asyncio.sleep(self._wait)
        # 2) İstemi İngilizceye çevir (başarısızsa Türkçe metinle dene).
        prompt = request
        if self._translate is not None:
            try:
                prompt = (await self._translate(request)).strip().strip('"') or request
            except Exception:
                prompt = request
        call_id = f"img-{random.randrange(16**6):06x}"
        yield AgentEvent("tool_start", call_id=call_id, tool="image_generate", args={"prompt": prompt})
        # 3) Ekran kartını boşalt, ComfyUI'yi hazırla, üret.
        await self._unload()
        await self._ensure_comfy()
        workflow = copy.deepcopy(self._workflow)
        workflow[PROMPT_NODE]["inputs"]["text"] = prompt
        workflow[SEED_NODE]["inputs"]["seed"] = random.randrange(2**31)
        pid = (await self._comfy.post("/prompt", {"prompt": workflow, "client_id": "ultron"}))["prompt_id"]
        image = await self._wait_result(pid)
        yield AgentEvent("tool_end", call_id=call_id, tool="image_generate")
        try:  # modelleri bellekten boşalt: ekran kartı ve RAM yerel dil modeline / video işine kalsın
            await self._comfy.post("/free", {"unload_models": True, "free_memory": True})
        except Exception:
            pass
        # 4) Çıktıyı çalışma klasörüne kopyala.
        now = self._now()
        dest = Path(self._folder) / "gorseller" / now.strftime("%Y-%m-%d") / f"{now.strftime('%H%M%S')}-{_slug(request)}.png"
        yield AgentEvent("tool_start", call_id=f"{call_id}-w", tool="write", args={"path": str(dest)})
        dest.parent.mkdir(parents=True, exist_ok=True)
        src = self._out / image.get("subfolder", "") / image["filename"]
        await asyncio.to_thread(shutil.copyfile, src, dest)
        yield AgentEvent("tool_end", call_id=f"{call_id}-w", tool="write")
        yield AgentEvent("text", text="Görsel hazır, görseller klasörüne kaydettim.")

    async def _ensure_comfy(self) -> None:
        try:
            await self._comfy.get("/system_stats")
            return
        except Exception:
            pass
        self._start()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._start_timeout
        while loop.time() < deadline:
            await asyncio.sleep(self._poll)
            try:
                await self._comfy.get("/system_stats")
                return
            except Exception:
                continue
        raise CoreUnavailable("ComfyUI açılamadı")

    async def _wait_result(self, pid: str) -> dict:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._gen_timeout
        while loop.time() < deadline:
            await asyncio.sleep(self._poll)
            try:
                history = await self._comfy.get(f"/history/{pid}")
            except Exception as e:
                raise CoreUnavailable("ComfyUI üretim sırasında kapandı (RAM yetmemiş olabilir)") from e
            entry = history.get(pid)
            if not entry:
                continue
            status = entry.get("status") or {}
            if status.get("status_str") == "error":
                msg = next((m[1] for m in status.get("messages", []) if m and m[0] == "execution_error"), {})
                raise CoreUnavailable(f"ComfyUI hatası: {str(msg.get('exception_message') or 'bilinmiyor')[:200]}")
            images = [img for out in (entry.get("outputs") or {}).values() for img in out.get("images", [])]
            if images:
                return images[0]
        raise CoreUnavailable("görsel zaman aşımına uğradı")
