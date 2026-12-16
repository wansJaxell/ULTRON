"""ULTRON ses sunucusu: http://127.0.0.1:8765  (python -m voice.sunucu)"""
import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable

from starlette.applications import Starlette
from starlette.responses import FileResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from voice.kasa import search as kasa_search  # noqa: E402

log = logging.getLogger("ultron.sunucu")

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HOST, PORT = "127.0.0.1", 8765
ALLOWED_ORIGINS = {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}


def _scrub(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


class _Runtime:
    """Gerçek bileşenler: sunucu açılırken bir kez yüklenir."""

    def __init__(self) -> None:
        from voice import ayar, beyin, efekt, gecit, stt, tts

        self.tts = tts
        self.cfg = ayar.load()
        self.gw = beyin.load_gateway()
        self.settings = efekt.load_settings()
        self.gateway = gecit.Gateway(self.gw.ws_url, self.gw.token)
        self.agent = gecit.GatewayAgent(
            self.gateway,
            folder=self.cfg["calisma_klasoru"],
            helper_models=self.cfg["yardimci_modeller"],
            memo_path=Path(__file__).with_name(".yardimci_son"),
        )
        from voice import klasor

        klasor.cleanup_daily(self.cfg["calisma_klasoru"])
        from voice.arastirma import Researcher

        self.researcher = Researcher(
            self.gateway,
            folder=self.cfg["calisma_klasoru"],
            models=lambda: self.agent.helper_models,
            synthesize=lambda prompt: self.agent.run(prompt, helper=True, plain=True),
            on_report=lambda path: self._spawn_ingest(path),
        )
        from voice.gorsel import ComfyHttp, ImageMaker

        self.images = ImageMaker(
            ComfyHttp(),
            workflow_path=str(Path(__file__).with_name("comfy") / "flux_schnell_api.json"),
            folder=self.cfg["calisma_klasoru"],
            translate=self._translate_prompt,
        )
        log.info("konuşma tanıma modeli yükleniyor…")
        self._ingest_tasks: set = set()
        self.transcriber = stt.Transcriber()
        self.fallback = b""

    async def warm(self) -> None:
        from voice.oturum import FALLBACK_TEXT

        try:
            self.fallback = await self.tts.synthesize(FALLBACK_TEXT, self.settings)
        except self.tts.TTSUnavailable as e:
            log.warning("yedek ses üretilemedi: %s", e)
        ok = await self.agent.ping()
        log.info("çekirdek (OpenClaw): %s", "çevrimiçi" if ok else "ÇEVRİMDIŞI")
        log.info("çalışma klasörü: %s | sessizlik: %s sn", self.cfg["calisma_klasoru"], self.cfg["sessizlik_sn"])

    def session(self, send):
        from voice.oturum import Session
        from voice.vad import Endpointer

        return Session(
            send,
            endpointer=Endpointer(),
            transcribe=self.transcriber.transcribe,
            agent=self.agent,
            synthesize=self.tts.synthesize,
            settings=self.settings,
            fallback_wav=self.fallback,
            silence_s=self.cfg["sessizlik_sn"],
            listen_s=self.cfg["dinleme_sn"],
            researcher=self.researcher,
            notebook=self.notebook,
            vault_search=lambda query: kasa_search(self.cfg["calisma_klasoru"], query),
            image_maker=self.images,
        )

    async def _translate_prompt(self, request: str) -> str:
        """Görsel isteğini İngilizce isteme çevir: önce yardımcı (GPU'ya model yüklemez), olmazsa yerel."""
        from voice.gorsel import TRANSLATE_PROMPT

        for helper in (True, False):
            try:
                said = [ev.text async for ev in self.agent.run(TRANSLATE_PROMPT + request, helper=helper, plain=True)
                        if ev.kind == "text"]
                text = " ".join("".join(said).split())
                if text:
                    return text
            except Exception as e:
                log.warning("istem çevrilemedi (%s): %s", "yardımcı" if helper else "yerel", e)
        return request

    async def notebook(self, text: str) -> str:
        """Notu kasaya yaz (kod yazar), sonra kasaya derlemeyi arka planda başlat."""
        from voice import kasa

        path = await asyncio.to_thread(kasa.note, self.cfg["calisma_klasoru"], text)
        self._spawn_ingest(path)
        return str(path)

    def _spawn_ingest(self, path) -> None:
        task = asyncio.create_task(self._ingest(path))
        self._ingest_tasks.add(task)
        task.add_done_callback(self._ingest_tasks.discard)

    async def _ingest(self, path) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                "openclaw.cmd", "wiki", "ingest", str(path),
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(proc.wait(), 300)
            log.info("not kasaya derlendi: %s", path)
        except Exception as e:  # not dosyası yine de kasada durur
            log.warning("not derlenemedi (%s): %s", path, e)

    async def close(self) -> None:
        await self.gateway.close()


async def _telemetry_pump(send, fn, interval: float) -> None:
    """HUD panelleri için saniyede bir sistem verisi; ölçüm hatası bağlantıyı koparmaz."""
    while True:
        try:
            await send(await fn())
        except asyncio.CancelledError:
            raise
        except Exception as e:  # ölçüm ya da gönderim hatası: bu turu atla
            log.debug("telemetri atlandı: %s", e)
        await asyncio.sleep(interval)


def create_app(
    session_factory: Callable | None = None,
    secrets: list[str] | None = None,
    telemetry_fn: Callable | None = None,
    telemetry_interval: float = 1.0,
    model: str | None = None,
) -> Starlette:
    state = {
        "factory": session_factory,
        "secrets": list(secrets or []),
        "telemetry": telemetry_fn,
        "model": model,
    }

    @asynccontextmanager
    async def lifespan(app):
        if state["factory"] is None:
            rt = await asyncio.to_thread(_Runtime)
            await rt.warm()
            state["factory"] = rt.session
            state["secrets"].append(rt.gw.token)
            from voice import telemetri

            state["telemetry"] = telemetri.snapshot
            state["model"] = telemetri.model_name()
            state["runtime"] = rt
        yield
        if state.get("runtime") is not None:
            await state["runtime"].close()

    async def index(request):
        return FileResponse(WEB / "index.html")

    async def ws_endpoint(ws: WebSocket):
        origin = ws.headers.get("origin")
        if origin is not None and origin not in ALLOWED_ORIGINS:
            # Tarayıcılar WebSocket'e CORS uygulamaz: başka siteler ULTRON'u süremesin.
            log.warning("yabancı kaynaktan bağlantı reddedildi: %s", origin)
            await ws.close(code=1008)
            return
        await ws.accept()

        async def send(msg: dict) -> None:
            await ws.send_text(_scrub(json.dumps(msg, ensure_ascii=False), state["secrets"]))

        session = state["factory"](send)
        pump = None
        if state["telemetry"] is not None:
            await send({"type": "info", "model": state["model"]})
            pump = asyncio.create_task(_telemetry_pump(send, state["telemetry"], telemetry_interval))
        try:
            while True:
                m = await ws.receive()
                if m["type"] == "websocket.disconnect":
                    break
                try:
                    if m.get("bytes") is not None:
                        await session.on_audio(m["bytes"])
                    elif m.get("text") is not None:
                        msg = json.loads(m["text"])
                        if isinstance(msg, dict):
                            await session.on_message(msg)
                except (ValueError, json.JSONDecodeError) as e:
                    log.debug("girdi atıldı: %s", e)
                except WebSocketDisconnect:
                    raise
                except Exception:
                    log.exception("oturum hatası (bağlantı sürüyor)")
        except WebSocketDisconnect:
            pass
        finally:
            if pump is not None:
                pump.cancel()
            await session.close()

    return Starlette(
        routes=[
            Route("/", index),
            WebSocketRoute("/ws", ws_endpoint),
            Mount("/static", StaticFiles(directory=WEB), name="static"),
        ],
        lifespan=lifespan,
    )


def main() -> None:
    import uvicorn

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s.%(msecs)03d %(name)s %(message)s", datefmt="%H:%M:%S"
    )
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)  # her söz için satır basmasın
    uvicorn.run(create_app(), host=HOST, port=PORT, log_level="warning", ws_max_size=32 * 1024 * 1024)


if __name__ == "__main__":
    main()
