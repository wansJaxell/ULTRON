"""Sesli oturum: dinle -> yazıya çevir -> OpenClaw -> cümle cümle seslendir; söz kesme ve yankı."""
import asyncio
import base64
import contextlib
import logging
import time
from typing import Any, AsyncIterator, Awaitable, Callable

from voice import gpu
from voice.beyin import CoreUnavailable
from voice.metin import SentenceSplitter, is_echo
from voice.tts import TTSUnavailable

log = logging.getLogger("ultron.oturum")

FALLBACK_TEXT = "Çekirdeğe ulaşamıyorum, Patron."
ECHO_WINDOW = 3


class Session:
    def __init__(
        self,
        send: Callable[[dict], Awaitable[None]],
        *,
        endpointer: Any,
        transcribe: Callable[[bytes], str],
        reply_stream: Callable[..., AsyncIterator[str]],
        synthesize: Callable[[str, dict], Awaitable[bytes]],
        gw: Any,
        settings: dict,
        fallback_wav: bytes,
        gpu_busy: Callable[[], Awaitable[bool]] = gpu.is_busy,
    ) -> None:
        self._send = send
        self._ep = endpointer
        self._transcribe = transcribe
        self._reply_stream = reply_stream
        self._synthesize = synthesize
        self._gw = gw
        self._settings = settings
        self._fallback = fallback_wav
        self._gpu_busy = gpu_busy

        self.state = "listening"
        self.status = {"core": True, "tts": True, "gpu_busy": False}
        self._reply_task: asyncio.Task | None = None
        self._generation = 0
        self._next_id = 0
        self._pending: set[int] = set()
        self._stream_done = True
        self._spoken: list[str] = []
        self._last_sentence: str | None = None
        self._interrupted_after: str | None = None
        self._barged = False
        self._fresh_speech = False
        self._turn_metrics: dict | None = None  # söz ULTRON konuşmaya başlamadan önce başladı

    # --- yardımcılar ---------------------------------------------------
    async def _set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            await self._send({"type": "state", "state": state})

    async def _send_status(self) -> None:
        await self._send({"type": "status", **self.status})

    async def _set_status(self, **kw) -> None:
        if any(self.status.get(k) != v for k, v in kw.items()):
            self.status.update(kw)
            await self._send_status()

    async def _cancel_reply(self) -> None:
        task, self._reply_task = self._reply_task, None
        self._generation += 1
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def _interrupt(self) -> None:
        await self._send({"type": "stop"})
        await self._cancel_reply()
        self._pending.clear()
        self._stream_done = True
        self._ep.set_speaking(False)
        if self._last_sentence:
            self._interrupted_after = self._last_sentence

    async def _maybe_finish(self) -> None:
        if self._stream_done and not self._pending:
            self._ep.set_speaking(False)
            await self._set_state("listening")

    # --- girişler --------------------------------------------------------
    async def on_audio(self, frame: bytes) -> None:
        for kind, payload in self._ep.feed(frame):
            if kind == "speech_start":
                if self.state == "thinking":
                    # Patron düşünürken yeniden konuşuyor: eski cevap iptal, bu söz yankı değil.
                    await self._interrupt()
                    self._fresh_speech = True
                    await self._set_state("hearing")
                elif self.state == "listening":
                    self._fresh_speech = True
                    await self._set_state("hearing")
            elif kind == "barge_in":
                if self.state in ("speaking", "thinking"):
                    await self._interrupt()
                    self._barged = True
                await self._set_state("hearing")
            elif kind == "utterance":
                await self._on_utterance(payload)

    async def _on_utterance(self, audio: bytes) -> None:
        t0 = time.perf_counter()
        text = (await asyncio.to_thread(self._transcribe, audio)).strip()
        stt_ms = round((time.perf_counter() - t0) * 1000)
        fresh, self._fresh_speech = self._fresh_speech, False
        barged, self._barged = self._barged, False
        check_echo = (barged or self.state == "speaking") and not fresh
        if not text or (check_echo and is_echo(text, self._spoken[-ECHO_WINDOW:])):
            log.info("söz atıldı (boş/yankı): %r", text)
            if barged:
                self._interrupted_after = None  # kesen Patron değil, yankıydı
            if self.state != "speaking" or barged:
                await self._set_state("listening")
            return
        reply_running = self._reply_task is not None and not self._reply_task.done()
        if self.state == "speaking" or reply_running:
            await self._interrupt()  # "stop" yeni metinden önce gitsin, iki cevap üst üste çalmasın
        await self._send({"type": "transcript", "text": text})
        await self._cancel_reply()
        self._generation += 1
        # HUD ölçümü: ilk ses gidince bir kez gönderilir
        self._turn_metrics = {"stt_ms": stt_ms, "t_reply": time.perf_counter()}
        self._reply_task = asyncio.create_task(self._respond(text, self._generation))

    async def on_message(self, msg: dict) -> None:
        t = msg.get("type")
        if t == "hello":
            await self._send_status()
        elif t == "playback" and msg.get("event") == "ended":
            if msg.get("id") in self._pending:
                self._pending.discard(msg["id"])
                if self._stream_done and not self._pending:
                    self._ep.mark_playback_ended()  # yalnızca ULTRON tamamen susunca
                await self._maybe_finish()

    async def drain(self) -> None:
        task = self._reply_task
        if task:
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def close(self) -> None:
        await self._cancel_reply()

    # --- cevap -----------------------------------------------------------
    async def _respond(self, text: str, gen: int) -> None:
        self._stream_done = False
        self._spoken = []
        self._last_sentence = None
        await self._set_state("thinking")
        self.status["gpu_busy"] = await self._gpu_busy()
        await self._send_status()
        note, self._interrupted_after = self._interrupted_after, None
        splitter = SentenceSplitter()
        try:
            async for piece in self._reply_stream(self._gw, text, interrupted_after=note):
                for sentence in splitter.feed(piece):
                    await self._speak(sentence)
            for sentence in splitter.flush():
                await self._speak(sentence)
            await self._set_status(core=True)
        except CoreUnavailable as e:
            log.warning("çekirdek yok: %s", e)
            await self._set_status(core=False)
            await self._fallback_reply()
        except Exception:  # beklenmedik her hata: takılı kalma, yedek cümleyi söyle
            log.exception("cevap üretilemedi")
            await self._fallback_reply()
        finally:
            if gen == self._generation:
                self._stream_done = True
        if gen == self._generation:
            await self._maybe_finish()

    async def _fallback_reply(self) -> None:
        await self._send({"type": "caption", "text": FALLBACK_TEXT})
        if self._fallback:
            await self._emit_audio(self._fallback, FALLBACK_TEXT)

    async def _speak(self, sentence: str) -> None:
        try:
            wav = await self._synthesize(sentence, self._settings)
        except TTSUnavailable as e:
            log.warning("ses modülü yok: %s", e)
            await self._set_status(tts=False)
            await self._send({"type": "caption", "text": sentence})
            return
        await self._set_status(tts=True)
        await self._emit_audio(wav, sentence)

    async def _emit_audio(self, wav: bytes, text: str) -> None:
        self._next_id += 1
        self._pending.add(self._next_id)
        self._spoken.append(text)
        self._last_sentence = text
        self._ep.set_speaking(True)
        await self._set_state("speaking")
        await self._send(
            {
                "type": "audio",
                "id": self._next_id,
                "text": text,
                "wav_b64": base64.b64encode(wav).decode("ascii"),
            }
        )
        tm, self._turn_metrics = self._turn_metrics, None
        if tm is not None:
            first_ms = round((time.perf_counter() - tm["t_reply"]) * 1000)
            await self._send({"type": "metrics", "stt_ms": tm["stt_ms"], "first_audio_ms": first_ms})
