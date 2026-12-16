"""OpenClaw gateway bağlantısı (WebSocket, protokol v4) ve ajan bağdaştırıcısı.

HTTP yerine WebSocket: iş bağlantıdan bağımsız sürer, araç çağrıları olay olarak gelir (etkinlik penceresi),
iş durdurulabilir ve komut onayları sesle cevaplanabilir. Token yalnızca el sıkışmada gönderilir.
"""
import asyncio
import contextlib
import json
import logging
import os
import time
import uuid
from typing import AsyncIterator

import websockets

from voice import klasor
from voice.ajan import AgentEvent
from voice.beyin import CoreUnavailable

log = logging.getLogger("ultron.gecit")

PROTOCOL = 4
SCOPES = ["operator.read", "operator.write", "operator.approvals", "operator.admin"]
# tool-events: araç olayları; exec-approvals: komut onayı bize sorulur (yoksa sessizce reddedilir);
# chat-only-assistant-text: metin yalnızca "chat" olaylarıyla gelir (çift okuma olmaz).
# approvals: eklenti onayları (tarayıcı/masaüstü sesli onay geçidi) da bize sorulur.
CAPS = ["tool-events", "exec-approvals", "approvals", "chat-only-assistant-text"]
# Oturum anahtarı önekleri. Küçük modeller uzun geçmişte kendi eski (bazen yanlış) sözlerine inanıp
# iş yapmadan "bitti" diyebiliyor; bu yüzden geçmiş kısa tutulur:
LOCAL_KEY = "agent:main:ultron-ses"  # + "-<açılış damgası>": ULTRON her açılışta temiz oturumla başlar
HELPER_KEY = "agent:main:ultron-yardimci"  # + "-<iş kimliği>": yardımcı her işe temiz oturumla başlar

VOICE_PREFIX = (
    "[Sesli sohbet: Patron konuşarak yazdırdı; yanlış duyulmuş kelime olabilir, bağlamdan düzelt, "
    "emin değilsen kısaca sor. Cevabın seslendirilecek: kısa konuş, markdown kullanma. "
    "İş istendiyse anlatma, araçlarla yap; yapmadığın işi yaptım deme. Klasör için mkdir gibi komut "
    "çalıştırma: write aracı klasörü kendiliğinden oluşturur. Dosya yolunu tam okuma, adını söyle. "
    "İş birden çok adımlıysa (ör. sayfayı aç, sonra oku) bütün adımları bu turda araçlarla tamamla; "
    "'şimdi şunu yapacağım' deyip turu bitirme. Web sayfası için web_fetch boş dönerse browser aracını kullan.]"
)
HELPER_PREFIX = (
    "[Yardımcı görevi: Patron bu işi sana sesli olarak devretti; metin konuşma tanımadan geldi, "
    "yanlış duyulmuş kelime olabilir. İşi araçlarla baştan sona yap. Dosyaları çalışma klasöründe, "
    "işe uygun adlı bir alt klasörde oluştur. Hafızana değil diske güven: bir şeyin var olduğunu söylemeden "
    "önce araçla kontrol et; araç çalıştırmadan iş yaptım deme. Klasör için mkdir gibi komut çalıştırma: "
    "write aracı klasörü kendiliğinden oluşturur. Bitince markdown kullanmadan en fazla üç kısa cümleyle "
    "sesli rapor ver: ne yaptın, hangi klasörde (tam yol değil, klasör adı), çalıştı mı.]"
)


def build_message(text: str, notes: list[str], *, helper: bool) -> str:
    lines = [f"[{n}]" for n in notes]
    lines.append(HELPER_PREFIX if helper else VOICE_PREFIX)
    lines.append(text)
    return "\n".join(lines)


class GatewayError(Exception):
    """Gateway isteği reddetti (bağlantı sağlam)."""


class Gateway:
    def __init__(self, url: str, token: str, *, call_timeout: float = 30.0) -> None:
        self._url = url
        self._token = token
        self._timeout = call_timeout
        self._ws = None
        self._reader: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        self._pending: dict[str, asyncio.Future] = {}
        self._runs: dict[str, asyncio.Queue] = {}
        self.generation = 0  # her yeni bağlantıda artar

    def __repr__(self) -> str:
        return f"Gateway(url={self._url!r}, token='***')"

    # --- bağlantı ---------------------------------------------------------
    async def ensure(self) -> None:
        if self._ws is not None:
            return
        async with self._lock:
            if self._ws is not None:
                return
            try:
                ws = await asyncio.wait_for(websockets.connect(self._url, max_size=32 * 1024 * 1024), 15)
                req_id = str(uuid.uuid4())
                await asyncio.wait_for(ws.recv(), 15)  # connect.challenge (token yolunda imza gerekmez)
                await ws.send(json.dumps({
                    "type": "req", "id": req_id, "method": "connect",
                    "params": {
                        "minProtocol": PROTOCOL, "maxProtocol": PROTOCOL,
                        "client": {"id": "gateway-client", "version": "1.0.0", "platform": "windows", "mode": "backend"},
                        "role": "operator", "scopes": SCOPES, "caps": CAPS, "auth": {"token": self._token},
                    },
                }))
                while True:
                    frame = json.loads(await asyncio.wait_for(ws.recv(), 10))
                    if frame.get("type") == "res" and frame.get("id") == req_id:
                        break
                if not frame.get("ok"):
                    raise CoreUnavailable(f"gateway bağlantıyı reddetti: {_err(frame)}")
            except (OSError, asyncio.TimeoutError, websockets.WebSocketException, ValueError) as e:
                raise CoreUnavailable(f"gateway'e bağlanılamadı: {type(e).__name__}") from e
            self._ws = ws
            self.generation += 1
            self._reader = asyncio.create_task(self._read(ws))

    async def _read(self, ws) -> None:
        try:
            async for raw in ws:
                try:
                    frame = json.loads(raw)
                except ValueError:
                    continue
                kind = frame.get("type")
                if kind == "res":
                    fut = self._pending.pop(frame.get("id"), None)
                    if fut and not fut.done():
                        fut.set_result(frame)
                elif kind == "event":
                    self._dispatch(frame.get("event", ""), frame.get("payload") or {})
        except Exception as e:  # bağlantı koptu
            log.debug("gateway okuma bitti: %s", type(e).__name__)
        finally:
            if self._ws is ws:
                self._ws = None
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(CoreUnavailable("gateway bağlantısı koptu"))
            self._pending.clear()
            for q in self._runs.values():
                q.put_nowait(None)  # dinleyenlere: bağlantı gitti

    def _dispatch(self, event: str, payload: dict) -> None:
        run_id = payload.get("runId") or (payload.get("request") or {}).get("runId")
        q = self._runs.get(run_id)
        if q is not None:
            q.put_nowait((event, payload))

    async def call(self, method: str, params: dict) -> dict:
        await self.ensure()
        req_id = str(uuid.uuid4())
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending[req_id] = fut
        try:
            await self._ws.send(json.dumps({"type": "req", "id": req_id, "method": method, "params": params}))
            frame = await asyncio.wait_for(fut, self._timeout)
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException, AttributeError) as e:
            raise CoreUnavailable(f"gateway cevap vermedi ({method}): {type(e).__name__}") from e
        finally:
            self._pending.pop(req_id, None)
        if not frame.get("ok"):
            raise GatewayError(f"{method}: {_err(frame)}")
        return frame.get("payload") or {}

    def listen(self, run_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._runs[run_id] = q
        return q

    def unlisten(self, run_id: str) -> None:
        self._runs.pop(run_id, None)

    async def close(self) -> None:
        ws, self._ws = self._ws, None
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close()
        if self._reader is not None:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.wait_for(self._reader, 2)


def _err(frame: dict) -> str:
    err = frame.get("error") or {}
    return str(err.get("message") or err.get("code") or "bilinmeyen hata")[:300]


class _NoAnswer(Exception):
    """Model iş başlamadan sustu ya da hata verdi: sıradaki model denenebilir."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason


def _short(model: str) -> str:
    return model.rsplit("/", 1)[-1]


class GatewayAgent:
    """Oturumun beklediği ajan: yerel ULTRON ve (ayrı oturumda, ayrı modelle) yardımcı.

    Yardımcı modeller sırayla denenir: ücretsiz bulut modelleri saatine göre cevap vermeyebilir.
    Bir model iş başlamadan `first_timeout` saniye susarsa durdurulur ve sıradakine geçilir.
    """

    def __init__(
        self,
        gw: Gateway,
        *,
        folder: str,
        helper_models: list[str],
        idle_timeout: float = 900.0,
        first_timeout: float = 45.0,
        helper_idle_timeout: float = 180.0,
        memo_path=None,
        session_tag: str | None = None,
    ) -> None:
        self._gw = gw
        self._folder = folder
        self._helper_models = list(helper_models)
        self._memo = memo_path  # son cevap veren yardımcı modelin adı (yeniden başlatmada ilk o denenir)
        self._prefer(self._read_memo())
        self._idle_timeout = idle_timeout
        self._first_timeout = first_timeout
        self._helper_idle = helper_idle_timeout
        self.local_key = f"{LOCAL_KEY}-{session_tag or time.strftime('%Y%m%d-%H%M%S')}"
        self._prepared = -1  # hangi bağlantı için hazırlandı
        self._active: dict[str, str] = {}  # oturum anahtarı -> etkin iş kimliği
        self._fg: tuple[str, str] | None = None  # son ön plan işi (oturum, iş)
        self._created: set[str] = set()  # bu bağlantıda açılmış ek oturumlar (arka plan)

    def _read_memo(self) -> str:
        try:
            return open(self._memo, encoding="utf-8").read().strip() if self._memo else ""
        except OSError:
            return ""

    def _prefer(self, model: str, save: bool = False) -> None:
        if model not in self._helper_models:
            return
        self._helper_models.remove(model)
        self._helper_models.insert(0, model)
        if save and self._memo:
            with contextlib.suppress(OSError):
                with open(self._memo, "w", encoding="utf-8") as f:
                    f.write(model)

    async def _ready(self) -> None:
        await self._gw.ensure()
        if self._prepared == self._gw.generation:
            return
        os.makedirs(self._folder, exist_ok=True)
        await self._create(self.local_key)
        self._created = set()
        self._prepared = self._gw.generation

    async def _create(self, key: str) -> None:
        # cwd: dosya araçları yalnızca çalışma klasöründe yazabilir. guarded: komutlar onaya düşer.
        await self._gw.call("sessions.create", {"key": key, "cwd": self._folder, "permissionMode": "guarded"})

    async def ping(self) -> bool:
        try:
            await self._ready()
            return True
        except (CoreUnavailable, GatewayError) as e:
            log.warning("gateway hazır değil: %s", e)
            return False

    @property
    def helper_models(self) -> list[str]:
        """Yardımcı modeller, son çalışan başta."""
        return list(self._helper_models)

    async def run(
        self, text: str, *, helper: bool = False, notes=(), key: str | None = None, plain: bool = False
    ) -> AsyncIterator[AgentEvent]:
        """plain=True: metin olduğu gibi gider (klasör notu ve iş talimatı eklenmez; ör. özet isteği)."""
        try:
            await self._ready()
        except GatewayError as e:
            raise CoreUnavailable(str(e)) from e
        message = text if plain else build_message(text, [klasor.context_note(self._folder), *notes], helper=helper)
        if key is not None:  # arka plan işi: kendi oturumunda, yerel modelle
            if key not in self._created:
                try:
                    await self._create(key)
                except GatewayError as e:
                    raise CoreUnavailable(f"arka plan oturumu açılamadı: {e}") from e
                self._created.add(key)
            async for ev in self._stream(key, message, self._idle_timeout, self._idle_timeout, helper=False, background=True):
                yield ev
            return
        if not helper:
            async for ev in self._stream(self.local_key, message, self._idle_timeout, self._idle_timeout, helper=False):
                yield ev
            return
        if not self._helper_models:
            raise CoreUnavailable("yardımcı modeli ayarlı değil")
        key = f"{HELPER_KEY}-{uuid.uuid4().hex[:8]}"
        try:
            await self._create(key)
        except GatewayError as e:
            raise CoreUnavailable(f"yardımcı oturumu açılamadı: {e}") from e
        last = "yardımcı cevap vermiyor"
        for model in list(self._helper_models):
            try:
                await self._gw.call("sessions.patch", {"key": key, "model": model})
            except GatewayError as e:
                last = f"yardımcı modeli kullanılamıyor: {e}"
                log.warning("%s", last)
                continue
            started = False
            try:
                async for ev in self._stream(key, message, self._first_timeout, self._helper_idle, helper=True):
                    if not started:  # cevap veren modeli hatırla: sonraki işte ilk o denensin
                        started = True
                        self._prefer(model, save=True)
                    yield ev
                return
            except _NoAnswer as e:
                last = f"yardımcı cevap vermiyor ({_short(model)}: {e})"
                log.warning("%s", last)
                yield AgentEvent("note", text=f"{_short(model)} {e.reason}, sıradaki deneniyor")
        raise CoreUnavailable(last)

    async def _stream(
        self, key: str, message: str, first_timeout: float, idle_timeout: float, *, helper: bool, background: bool = False
    ) -> AsyncIterator[AgentEvent]:
        """Bir işi başlat ve olaylarını ver. İlk olaydan önce susarsa/hata verirse _NoAnswer."""
        run_id = f"ultron-{uuid.uuid4()}"
        queue = self._gw.listen(run_id)
        self._active[key] = run_id
        if not background:
            self._fg = (key, run_id)
        started = False
        try:
            try:
                await self._gw.call("chat.send", {"sessionKey": key, "idempotencyKey": run_id, "message": message})
            except GatewayError as e:
                raise CoreUnavailable(str(e)) from e
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), idle_timeout if started else first_timeout)
                except asyncio.TimeoutError as e:
                    await self.abort(key=key)
                    if not started and helper:
                        raise _NoAnswer("cevap vermiyor") from e
                    raise CoreUnavailable("zaman aşımı: ajandan uzun süredir haber yok") from e
                if item is None:
                    raise CoreUnavailable("gateway bağlantısı iş sürerken koptu")
                event, p = item
                out: list[AgentEvent] = []
                if event == "chat":
                    state = p.get("state")
                    if state == "delta":
                        if p.get("replace"):  # araç sınırı: yeni metin parçası başlıyor
                            out.append(AgentEvent("text", text="\n"))
                        if p.get("deltaText"):
                            out.append(AgentEvent("text", text=p["deltaText"]))
                    elif state in ("final", "aborted"):
                        return
                    elif state == "error":
                        detail = str(p.get("errorMessage") or "ajan hatası")[:300]
                        if not started and helper:
                            raise _NoAnswer("hata verdi", detail)
                        raise CoreUnavailable(detail)
                elif event == "agent" and p.get("stream") == "tool":
                    d = p.get("data") or {}
                    if d.get("name") == "dispatch_action":
                        pass  # sarmalayıcı: içindeki asıl araç ayrıca bildirilir, satır iki kez çıkmasın
                    elif d.get("phase") == "start":
                        out.append(AgentEvent("tool_start", call_id=str(d.get("toolCallId", "")), tool=str(d.get("name", "")),
                                              args=d.get("args") if isinstance(d.get("args"), dict) else {}))
                    elif d.get("phase") == "result":
                        out.append(AgentEvent("tool_end", call_id=str(d.get("toolCallId", "")), tool=str(d.get("name", "")),
                                              ok=not d.get("isError")))
                elif event == "plugin.approval.requested":
                    request = p.get("request") or {}
                    out.append(AgentEvent("approval", call_id=str(p.get("id", "")), tool="plugin",
                                          text=str(request.get("description") or request.get("title") or "")))
                elif event == "exec.approval.requested":
                    request = p.get("request") or {}
                    out.append(AgentEvent("approval", call_id=str(p.get("id", "")), text=str(request.get("command", ""))))
                for ev in out:
                    # Boş "yeni parça" işareti tek başına hayat belirtisi sayılmaz.
                    started = started or ev.kind != "text" or bool(ev.text.strip())
                    yield ev
        finally:
            self._gw.unlisten(run_id)
            if self._active.get(key) == run_id:
                del self._active[key]
            if self._fg == (key, run_id):
                self._fg = None

    async def abort(self, key: str | None = None) -> None:
        """Etkin işi durdur: key verilirse o oturumun işini, verilmezse son ön plan işini."""
        if key is None:
            if self._fg is None:
                return
            key, run_id = self._fg
        else:
            run_id = self._active.get(key)
            if run_id is None:
                return
        with contextlib.suppress(CoreUnavailable, GatewayError):
            await self._gw.call("chat.abort", {"sessionKey": key, "runId": run_id})

    async def resolve(self, approval_id: str, allow: bool) -> None:
        """Komut onayı: bir kez izin ver ya da reddet."""
        with contextlib.suppress(CoreUnavailable, GatewayError):
            method = "plugin.approval.resolve" if approval_id.startswith("plugin:") else "exec.approval.resolve"
            await self._gw.call(method, {"id": approval_id, "decision": "allow-once" if allow else "deny"})
