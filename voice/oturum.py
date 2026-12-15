"""Sesli oturum: uyku -> dikte -> çalışma -> rapor.

- UYKU: "ULTRON" denene kadar hiçbir söze tepki verilmez.
- DİKTE: söylenenler tek mesajda birikir; "HADİ" ya da uzun sessizlik (30 sn) işi başlatır.
- ÇALIŞMA: ajan araçlarıyla çalışır; gürültü ve konuşma işi kesmez, yalnızca "ULTRON dur" keser.
- Her tur denetlenir: "yaptım" denmiş ama hiçbir araç çalışmamışsa bir kez yeniden denenir;
  yine olmazsa ya da ULTRON zorlanıyorsa Patron'a "Yardımcıya vereyim mi?" diye sorulur.
"""
import asyncio
import base64
import contextlib
import logging
import math
import time
from typing import Any, Awaitable, Callable

from voice import gpu
from voice.beyin import CoreUnavailable
from voice.denetim import RunStats, verdict
from voice.etkinlik import entry, folder_of
from voice.komut import find_wake, helper_command, is_cancel, is_stop, split_go, yes_no
from voice.metin import SentenceSplitter, is_echo
from voice.tts import TTSUnavailable
from voice.vad import FRAME_MS

log = logging.getLogger("ultron.oturum")

FALLBACK_TEXT = "Çekirdeğe ulaşamıyorum, Patron."
ASK_HELPER_TEXT = "Bu işte zorlanıyorum, Patron. Yardımcıya vereyim mi?"
STOPPED_TEXT = "Durdum, Patron."
BUSY_TEXT = "Çalışıyorum, Patron. Durdurmak için Ultron dur de."
DECLINED_TEXT = "Peki, Patron."
NO_TASK_TEXT = "Hangi işi vereyim, Patron? Önce işi anlat."
HELPER_DOWN_TEXT = "Yardımcıya ulaşamadım, Patron."
HELPER_NO_ACTION_TEXT = "Dikkat, Patron: yardımcı hiçbir işlem yapmadı."
APPROVE_ASK_TEXT = "Şu komutu çalıştırayım mı, Patron?"
APPROVE_UNCLEAR_TEXT = "Evet ya da hayır de, Patron."
APPROVE_TIMEOUT_TEXT = "Cevap gelmedi, komutu çalıştırmadım."
RETRY_NOTE = (
    "Sistem denetimi: az önce iş yaptığını söyledin ama hiçbir araç çağırmadın. "
    "İşi şimdi araçlarla gerçekten yap. Yapamıyorsan açıkça 'yapamıyorum' de."
)
ECHO_WINDOW = 3
HELPER_INLINE_WORDS = 6  # bundan uzun "yardımcıya ver …" sözü, işin tarifini de içeriyor sayılır


def _clock() -> str:
    return time.strftime("%H:%M:%S")


def _clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


class Session:
    def __init__(
        self,
        send: Callable[[dict], Awaitable[None]],
        *,
        endpointer: Any,
        transcribe: Callable[[bytes], str],
        agent: Any,
        synthesize: Callable[[str, dict], Awaitable[bytes]],
        settings: dict,
        fallback_wav: bytes,
        gpu_busy: Callable[[], Awaitable[bool]] = gpu.is_busy,
        silence_s: float = 3.0,
        listen_s: float = 30.0,
    ) -> None:
        self._send = send
        self._ep = endpointer
        self._transcribe = transcribe
        self._agent = agent
        self._synthesize = synthesize
        self._settings = settings
        self._fallback = fallback_wav
        self._gpu_busy = gpu_busy
        # Söz bittikten sonra bu kadar sessizlik işi başlatır (HADİ demek isteğe bağlı).
        self._idle_limit = max(1, math.ceil(silence_s * 1000 / FRAME_MS))
        # Söylenecek söz yokken (ya da bir soruya cevap beklenirken) bu kadar beklenir, sonra uyunur/reddedilir.
        self._wait_limit = max(1, math.ceil(listen_s * 1000 / FRAME_MS))

        self.mode = "sleep"  # sleep | dictate | work | confirm (yardımcı sorusu) | approve (komut onayı)
        self.state = "sleep"  # arayüz: sleep | listening | asking | hearing | thinking | working | speaking
        self.status = {"core": True, "tts": True, "gpu_busy": False}
        self._buf: list[str] = []  # dikte edilen sözler
        self._idle = 0
        self._in_speech = False
        self._barged = False
        self._run_task: asyncio.Task | None = None
        self._generation = 0
        self._work_state = "thinking"
        self._tools: dict[str, tuple[str, dict]] = {}
        self._next_id = 0
        self._pending: set[int] = set()
        self._stream_done = True
        self._spoken: list[str] = []
        self._last_sentence: str | None = None
        self._interrupted_after: str | None = None
        self._last_task: str | None = None
        self._retry_used = False
        self._notes: list[str] = []  # yerel beyne bir sonraki turda iletilecek bilgiler
        self._turn_metrics: dict | None = None
        self._stt_ms = 0
        self._warn_n = 0
        self._approval: tuple[str, str, str] | None = None  # (onay kimliği, komut, kim)

    # --- yardımcılar ---------------------------------------------------
    async def _set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            await self._send({"type": "state", "state": state})

    async def _restore_state(self) -> None:
        if self._pending:
            state = "speaking"
        elif self.mode == "sleep":
            state = "sleep"
        elif self.mode == "work":
            state = self._work_state
        elif self.mode in ("confirm", "approve"):
            state = "asking"  # evet / hayır bekleniyor (HADİ gerekmez)
        else:
            state = "listening"
        await self._set_state(state)

    async def _send_status(self) -> None:
        await self._send({"type": "status", **self.status})

    async def _set_status(self, **kw) -> None:
        if any(self.status.get(k) != v for k, v in kw.items()):
            self.status.update(kw)
            await self._send_status()

    async def _cue(self, name: str) -> None:
        await self._send({"type": "cue", "name": name})

    def _running(self) -> bool:
        return self._run_task is not None and not self._run_task.done()

    async def _cancel_run(self) -> None:
        task, self._run_task = self._run_task, None
        self._generation += 1
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            with contextlib.suppress(Exception):
                await self._agent.abort()

    async def _stop_audio(self, note: bool) -> None:
        await self._send({"type": "stop"})
        self._pending.clear()
        self._ep.set_speaking(False)
        if note and self._last_sentence and not self._running():
            self._interrupted_after = self._last_sentence

    async def _maybe_finish(self) -> None:
        if self._stream_done and not self._pending:
            self._ep.set_speaking(False)
            await self._restore_state()

    def _take_notes(self, helper: bool) -> list[str]:
        if helper:
            return []  # yardımcıya yalnızca görev gider; sohbet ve notlar yerelde kalır
        notes, self._notes = self._notes, []
        if self._interrupted_after:
            notes.append(f"Patron seni şu cümleden sonra kesti: '{self._interrupted_after}'. Sonrasını duymadı.")
            self._interrupted_after = None
        return notes

    # --- girişler --------------------------------------------------------
    async def on_audio(self, frame: bytes) -> None:
        events = self._ep.feed(frame)
        if not events:
            await self._tick()
            return
        for kind, payload in events:
            if kind in ("speech_start", "barge_in"):
                await self._on_speech(barge=kind == "barge_in")
            elif kind == "utterance":
                await self._on_utterance(payload)

    async def _tick(self) -> None:
        """Sessiz çerçeve: dikte/onay beklerken uzun sessizliği say."""
        waiting = self.mode == "approve" or (self.mode in ("dictate", "confirm") and not self._running())
        if not waiting or self._in_speech or self._pending:
            self._idle = 0
            return
        self._idle += 1
        limit = self._idle_limit if (self.mode == "dictate" and self._buf) else self._wait_limit
        if self._idle >= limit:
            self._idle = 0
            await self._on_silence()

    async def _on_silence(self) -> None:
        if self.mode == "approve":  # Patron cevap vermedi: güvenli taraf, çalıştırma
            await self._resolve_approval(False)
            await self._say(APPROVE_TIMEOUT_TEXT)
            return
        self.mode = "dictate"
        if self._buf:
            await self._submit()
        else:
            await self._sleep()

    async def _sleep(self, cue: bool = True) -> None:
        self.mode = "sleep"
        if cue:
            await self._cue("sleep")
        await self._restore_state()

    async def _on_speech(self, barge: bool) -> None:
        self._in_speech = True
        self._idle = 0
        if barge:
            self._barged = True
            if self._pending:
                await self._stop_audio(note=True)  # Patron araya girdi: sesi kes (iş sürüyorsa iş sürer)
        if self.mode in ("dictate", "confirm", "approve"):
            await self._set_state("hearing")
        elif barge:
            await self._restore_state()

    async def _on_utterance(self, audio: bytes) -> None:
        self._in_speech = False
        t0 = time.perf_counter()
        text = (await asyncio.to_thread(self._transcribe, audio)).strip()
        self._stt_ms = round((time.perf_counter() - t0) * 1000)
        barged, self._barged = self._barged, False
        if not text or ((barged or self._pending) and is_echo(text, self._spoken[-ECHO_WINDOW:])):
            log.info("söz atıldı (boş/yankı): %r", text)
            if barged:
                self._interrupted_after = None  # kesen Patron değil, yankıydı
            await self._restore_state()
            return
        if self.mode == "sleep":
            found, rest = find_wake(text)
            if found:
                await self._wake(rest)
        elif self.mode == "work":
            await self._heard_while_working(text)
        elif self.mode == "confirm":
            await self._answer_confirm(text)
        elif self.mode == "approve":
            await self._answer_approval(text)
        else:
            await self._dictated(text)

    async def on_message(self, msg: dict) -> None:
        t = msg.get("type")
        if t == "hello":
            await self._send_status()
            await self._send({"type": "state", "state": self.state})
        elif t == "playback" and msg.get("event") == "ended":
            if msg.get("id") in self._pending:
                self._pending.discard(msg["id"])
                if not self._pending:
                    if self._stream_done:
                        self._ep.mark_playback_ended()  # yalnızca ULTRON tamamen susunca
                    else:
                        self._ep.set_speaking(False)
                        await self._restore_state()
                await self._maybe_finish()

    async def drain(self) -> None:
        while self._running():
            with contextlib.suppress(asyncio.CancelledError):
                await self._run_task

    async def close(self) -> None:
        await self._cancel_run()

    # --- uyandırma ve dikte ------------------------------------------------
    async def _wake(self, rest: str) -> None:
        self.mode = "dictate"
        self._buf = []
        self._idle = 0
        await self._cue("wake")
        await self._set_state("listening")
        if rest.strip():
            await self._dictated(rest)

    async def _show_dictation(self) -> None:
        await self._send({"type": "dictation", "text": " ".join(self._buf)})

    async def _dictated(self, text: str) -> None:
        self._idle = 0
        if is_cancel(text):
            self._buf = []
            await self._show_dictation()
            await self._cue("cancel")
            await self._sleep(cue=False)
            return
        body, go = split_go(text)
        if body:
            self._buf.append(body)
            await self._show_dictation()
        if go and self._buf:
            await self._submit()
            return
        await self._restore_state()

    async def _submit(self) -> None:
        text = " ".join(self._buf).strip()
        self._buf = []
        await self._show_dictation()
        await self._send({"type": "transcript", "text": text})
        await self._cue("go")
        self._turn_metrics = {"stt_ms": self._stt_ms, "t": time.perf_counter()}
        if helper_command(text):
            task = text if len(text.split()) > HELPER_INLINE_WORDS else self._last_task
            if not task:
                await self._say(NO_TASK_TEXT)
                return
            await self._start(task, helper=True)
            return
        self._last_task = text
        self._retry_used = False
        await self._start(text, helper=False)

    async def _answer_confirm(self, text: str) -> None:
        answer = yes_no(text)
        if answer is True and self._last_task:
            await self._cue("go")
            await self._start(self._last_task, helper=True)
        elif answer is False:
            self.mode = "dictate"
            await self._say(DECLINED_TEXT)
        else:
            self.mode = "dictate"
            await self._dictated(text)

    # --- komut onayı ---------------------------------------------------------
    async def _ask_approval(self, approval_id: str, command: str, who: str) -> None:
        self._approval = (approval_id, command, who)
        self.mode = "approve"
        self._idle = 0
        await self._send(self._approval_line("ONAY BEKLİYOR", phase="start", ok=True))
        await self._cue("ask")
        await self._speak(f"{APPROVE_ASK_TEXT} {_clip(command, 80)}")

    def _approval_line(self, label: str, *, phase: str, ok: bool) -> dict:
        approval_id, command, who = self._approval
        return {"type": "activity", "id": f"onay-{approval_id}", "who": who, "kind": "exec", "label": label,
                "target": _clip(command, 64), "phase": phase, "ok": ok, "time": _clock()}

    async def _resolve_approval(self, allow: bool) -> None:
        if self._approval is None:
            return
        await self._send(self._approval_line("izin verildi" if allow else "reddedildi", phase="end", ok=allow))
        approval_id = self._approval[0]
        self._approval = None
        self.mode = "work"
        with contextlib.suppress(Exception):
            await self._agent.resolve(approval_id, allow)
        await self._restore_state()

    async def _answer_approval(self, text: str) -> None:
        found, rest = find_wake(text)
        if found and is_stop(rest):
            await self._resolve_approval(False)
            await self._stop_work()
            return
        answer = yes_no(rest if found else text)
        if answer is None:
            await self._say(APPROVE_UNCLEAR_TEXT)
        else:
            await self._resolve_approval(answer)

    # --- çalışma -----------------------------------------------------------
    async def _heard_while_working(self, text: str) -> None:
        found, rest = find_wake(text)
        if not found:
            await self._restore_state()  # gürültü ya da başkasıyla konuşma: iş sürer
            return
        if is_stop(rest):
            await self._stop_work()
        else:
            await self._say(BUSY_TEXT)

    async def _stop_work(self) -> None:
        await self._stop_audio(note=False)
        await self._cancel_run()
        self._stream_done = True
        self.mode = "dictate"
        await self._say(STOPPED_TEXT)

    async def _start(self, text: str, helper: bool) -> None:
        await self._cancel_run()
        self.mode = "work"
        self._run_task = asyncio.create_task(self._run(text, helper, self._generation))

    async def _run(self, text: str, helper: bool, gen: int, extra_note: str | None = None) -> None:
        who = "YARDIMCI" if helper else "YEREL"
        self._stream_done = False
        self._spoken = []
        self._last_sentence = None
        self._work_state = "thinking"
        await self._set_state("thinking")
        self.status["gpu_busy"] = await self._gpu_busy()
        await self._send_status()
        await self._send({"type": "work", "active": True, "who": who})
        notes = self._take_notes(helper)
        if extra_note:
            notes.append(extra_note)
        stats = RunStats()
        said: list[str] = []
        error = down = False
        splitter = SentenceSplitter()
        try:
            async for ev in self._agent.run(text, helper=helper, notes=notes):
                if ev.kind == "text":
                    said.append(ev.text)
                    for sentence in splitter.feed(ev.text):
                        await self._speak(sentence)
                elif ev.kind == "tool_start":
                    stats.tool_calls += 1
                    self._tools[ev.call_id] = (ev.tool, ev.args)
                    self._work_state = "working"
                    if not self._pending:
                        await self._set_state("working")
                    await self._send(entry(ev.call_id, ev.tool, ev.args, phase="start", who=who, now=_clock()))
                    folder = folder_of(ev.tool, ev.args)
                    if folder:
                        await self._send({"type": "work", "folder": folder})
                elif ev.kind == "tool_end":
                    tool, args = self._tools.pop(ev.call_id, (ev.tool, ev.args))
                    if not ev.ok:
                        stats.tool_errors += 1
                    await self._send(entry(ev.call_id, tool, args, phase="end", ok=ev.ok, who=who, now=_clock()))
                elif ev.kind == "approval":
                    await self._ask_approval(ev.call_id, ev.text, who)
                elif ev.kind == "note":  # ör. yardımcı modeli cevap vermedi, sıradaki deneniyor
                    await self._warn(who=who, label="UYARI", target=ev.text)
            for sentence in splitter.flush():
                await self._speak(sentence)
            await self._set_status(core=True)
        except CoreUnavailable as e:
            log.warning("%s yok: %s", "yardımcı" if helper else "çekirdek", e)
            down = True
        except Exception:  # beklenmedik her hata: takılı kalma
            log.exception("iş yürütülemedi")
            error = True
        finally:
            self._approval = None
            if self.mode == "approve":
                self.mode = "work"
            with contextlib.suppress(Exception):
                await self._send({"type": "work", "active": False, "who": who})
        if gen != self._generation:
            return
        await self._after_run(text, helper, "".join(said), stats, error=error, down=down, gen=gen)

    async def _after_run(self, text, helper, report, stats, *, error, down, gen) -> None:
        if helper:
            if down or error:
                await self._say(HELPER_DOWN_TEXT)
            elif stats.tool_calls == 0:
                # Devredilen iş araç gerektirir; araçsız "bitti" raporu eski hafızadan uydurulmuş olabilir.
                await self._warn(who="YARDIMCI", label="İŞLEM YOK", target="yardımcı hiçbir araç çalıştırmadı")
                self._notes.append("Yardımcı ajan işi yapmadı: hiçbir araç çalıştırmadı. Söylediklerine güvenme.")
                await self._say(HELPER_NO_ACTION_TEXT)
            else:
                self._notes.append(f"Yardımcı ajan şu işi yaptı: «{_clip(text, 200)}». Raporu: «{_clip(report, 600)}»")
            self.mode = "dictate"
        elif down:
            await self._set_status(core=False)
            await self._send({"type": "caption", "text": FALLBACK_TEXT})
            if self._fallback:
                await self._emit_audio(self._fallback, FALLBACK_TEXT)
            self.mode = "dictate"
        else:
            result = verdict(report, stats, error=error)
            if result == "unbacked":
                await self._warn(who="YEREL", label="İŞLEM YOK", target="söz var, iş yok")
                if not self._retry_used:
                    self._retry_used = True
                    await self._run(text, False, gen, extra_note=RETRY_NOTE)
                    return
            if result == "ok":
                self.mode = "dictate"
            else:  # zorlanıyor: yardımcıyı Patron'a sor
                self.mode = "confirm"
                await self._cue("ask")
                await self._say(ASK_HELPER_TEXT)
        self._stream_done = True
        self._idle = 0
        await self._maybe_finish()

    async def _warn(self, *, who: str, label: str, target: str) -> None:
        self._warn_n += 1
        await self._send({"type": "activity", "id": f"uyari-{self._warn_n}", "who": who, "kind": "warn", "label": label,
                          "target": _clip(target, 64), "phase": "end", "ok": False, "time": _clock()})

    # --- seslendirme ---------------------------------------------------------
    async def _say(self, text: str) -> None:
        """Sabit bir cümleyi seslendir (iş dışı: durdum, zorlanıyorum…)."""
        await self._speak(text)
        await self._maybe_finish()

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
            first_ms = round((time.perf_counter() - tm["t"]) * 1000)
            await self._send({"type": "metrics", "stt_ms": tm["stt_ms"], "first_audio_ms": first_ms})
