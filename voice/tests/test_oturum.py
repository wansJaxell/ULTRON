import asyncio
import base64

import pytest

from voice.beyin import CoreUnavailable
from voice.oturum import Session
from voice.tts import TTSUnavailable

FRAME = b"\x00" * 1024
FALLBACK = b"FALLBACK-WAV"


class FakeEndpointer:
    def __init__(self):
        self.script: list[list] = []
        self.speaking_calls: list[bool] = []
        self.deaf_marks = 0

    def feed(self, frame):
        return self.script.pop(0) if self.script else []

    def set_speaking(self, on):
        self.speaking_calls.append(on)

    def mark_playback_ended(self):
        self.deaf_marks += 1


class Harness:
    def __init__(self, replies=None, transcripts=None, synth_fail=False, core_fail=False):
        self.sent: list[dict] = []
        self.ep = FakeEndpointer()
        self.transcripts = list(transcripts or ["merhaba"])
        self.replies = list(replies or [["Bir. ", "İki."]])
        self.reply_calls: list[dict] = []
        self.synth_calls: list[str] = []
        self.synth_fail = synth_fail
        self.core_fail = core_fail
        self.block = asyncio.Event()

        async def send(msg):
            self.sent.append(msg)

        def transcribe(audio):
            return self.transcripts.pop(0)

        async def reply_stream(gw, text, interrupted_after=None):
            self.reply_calls.append({"text": text, "interrupted_after": interrupted_after})
            if self.core_fail:
                raise CoreUnavailable("down")
            chunks = self.replies.pop(0)
            for c in chunks:
                if c == "<BLOCK>":
                    await self.block.wait()
                    continue
                yield c

        async def synthesize(text, settings):
            self.synth_calls.append(text)
            if self.synth_fail:
                raise TTSUnavailable("offline")
            return f"WAV:{text}".encode()

        async def gpu_busy():
            return False

        self.session = Session(
            send,
            endpointer=self.ep,
            transcribe=transcribe,
            reply_stream=reply_stream,
            synthesize=synthesize,
            gw=None,
            settings={},
            fallback_wav=FALLBACK,
            gpu_busy=gpu_busy,
        )

    async def events(self, *evs):
        for e in evs:
            self.ep.script.append([e])
            await self.session.on_audio(FRAME)

    async def utter(self):
        await self.events(("utterance", b"\x01" * 2048))

    def types(self):
        return [m["type"] if m["type"] != "state" else f"state:{m['state']}" for m in self.sent]

    def audios(self):
        return [m for m in self.sent if m["type"] == "audio"]

    async def end_all(self):
        for a in self.audios():
            await self.session.on_message({"type": "playback", "event": "ended", "id": a["id"]})


async def test_happy_path():
    h = Harness()
    await h.events(("speech_start", None))
    await h.utter()
    await h.session.drain()
    assert h.types()[:6] == [
        "state:hearing", "transcript", "state:thinking", "status", "state:speaking", "audio",
    ]
    auds = h.audios()
    assert [a["id"] for a in auds] == [1, 2]
    assert [a["text"] for a in auds] == ["Bir.", "İki."]
    assert base64.b64decode(auds[0]["wav_b64"]) == b"WAV:Bir."
    assert h.ep.speaking_calls[-1] is True
    await h.end_all()
    assert h.sent[-1] == {"type": "state", "state": "listening"}
    assert h.ep.speaking_calls[-1] is False
    assert h.ep.deaf_marks == 1


async def test_not_listening_until_all_played():
    h = Harness()
    await h.utter()
    await h.session.drain()
    first = h.audios()[0]["id"]
    await h.session.on_message({"type": "playback", "event": "ended", "id": first})
    assert h.session.state == "speaking"


async def test_barge_in_stops_and_notes():
    h = Harness(replies=[["Bir. ", "<BLOCK>", "Üç."], ["Tamam."]], transcripts=["anlat", "dur artık"])
    await h.utter()
    await asyncio.sleep(0.01)
    assert h.session.state == "speaking"
    task = h.session._reply_task
    await h.events(("barge_in", None))
    assert {"type": "stop"} in h.sent
    assert task.cancelled()
    assert h.ep.speaking_calls[-1] is False
    await h.utter()
    await h.session.drain()
    assert h.reply_calls[-1] == {"text": "dur artık", "interrupted_after": "Bir."}
    assert [a["text"] for a in h.audios()] == ["Bir.", "Tamam."]


async def test_interrupt_note_used_once():
    h = Harness(replies=[["Bir. ", "<BLOCK>"], ["Tamam."], ["Peki."]],
                transcripts=["anlat", "dur artık", "devam"])
    await h.utter()
    await asyncio.sleep(0.01)
    await h.events(("barge_in", None))
    await h.utter()
    await h.session.drain()
    await h.end_all()
    await h.utter()
    await h.session.drain()
    assert h.reply_calls[-1]["interrupted_after"] is None


async def test_echo_utterance_dropped():
    h = Harness(replies=[["Buradayım, Patron. ", "<BLOCK>"]],
                transcripts=["anlat", "buradayım patron"])
    await h.utter()
    await asyncio.sleep(0.01)
    await h.events(("barge_in", None))
    await h.utter()
    await h.session.drain()
    assert len(h.reply_calls) == 1
    assert h.session.state == "listening"


async def test_echo_while_speaking_ignored():
    h = Harness(replies=[["Buradayım, Patron. ", "Sistemler çevrimiçi."]],
                transcripts=["anlat", "sistemler çevrimiçi"])
    await h.utter()
    await h.session.drain()
    await h.utter()
    assert len(h.reply_calls) == 1
    assert h.session.state == "speaking"


async def test_new_utterance_while_thinking():
    h = Harness(replies=[["<BLOCK>", "Eski."], ["Yeni."]], transcripts=["bir", "iki"])
    await h.utter()
    await asyncio.sleep(0.01)
    assert h.session.state == "thinking"
    first = h.session._reply_task
    await h.utter()
    await h.session.drain()
    assert first.cancelled()
    assert [a["text"] for a in h.audios()] == ["Yeni."]


async def test_markdown_not_spoken():
    h = Harness(replies=[["**Tamam** 🔴."]])
    await h.utter()
    await h.session.drain()
    assert h.synth_calls == ["Tamam."]


async def test_core_down_fallback():
    h = Harness(core_fail=True)
    await h.utter()
    await h.session.drain()
    auds = h.audios()
    assert len(auds) == 1
    assert base64.b64decode(auds[0]["wav_b64"]) == FALLBACK
    statuses = [m for m in h.sent if m["type"] == "status"]
    assert statuses[-1]["core"] is False
    await h.end_all()
    assert h.session.state == "listening"


async def test_tts_down_caption():
    h = Harness(synth_fail=True, replies=[["Bir. ", "İki."]])
    await h.utter()
    await h.session.drain()
    caps = [m["text"] for m in h.sent if m["type"] == "caption"]
    assert caps == ["Bir.", "İki."]
    assert h.audios() == []
    statuses = [m for m in h.sent if m["type"] == "status"]
    assert statuses[-1]["tts"] is False
    assert h.session.state == "listening"


async def test_empty_transcript_returns_to_listening():
    h = Harness(transcripts=[""])
    await h.events(("speech_start", None))
    await h.utter()
    await h.session.drain()
    assert h.reply_calls == []
    assert h.session.state == "listening"


async def test_hello_sends_status():
    h = Harness()
    await h.session.on_message({"type": "hello"})
    assert h.sent[-1]["type"] == "status"
    assert set(h.sent[-1]) == {"type", "core", "tts", "gpu_busy"}


async def test_close_cancels_reply():
    h = Harness(replies=[["<BLOCK>"]])
    await h.utter()
    await asyncio.sleep(0.01)
    task = h.session._reply_task
    await h.session.close()
    assert task.cancelled()


# ---- Son inceleme düzeltmeleri ----


async def test_unexpected_error_falls_back():
    h = Harness()

    async def broken(gw, text, interrupted_after=None):
        raise RuntimeError("beklenmedik")
        yield  # pragma: no cover

    h.session._reply_stream = broken
    await h.utter()
    await h.session.drain()
    assert base64.b64decode(h.audios()[0]["wav_b64"]) == FALLBACK
    await h.end_all()
    assert h.session.state == "listening"


async def test_fallback_also_captioned():
    h = Harness(core_fail=True)
    await h.utter()
    await h.session.drain()
    assert {"type": "caption", "text": "Çekirdeğe ulaşamıyorum, Patron."} in h.sent


async def test_speech_start_while_thinking_cancels_and_skips_echo_check():
    h = Harness(replies=[["<BLOCK>", "Eski."], ["Yeni."]], transcripts=["bir", "eski"])
    await h.utter()
    await asyncio.sleep(0.01)
    first = h.session._reply_task
    await h.events(("speech_start", None))
    assert first.cancelled()
    assert h.session.state == "hearing"
    await h.utter()
    await h.session.drain()
    assert [c["text"] for c in h.reply_calls] == ["bir", "eski"]
    assert [a["text"] for a in h.audios()] == ["Yeni."]


async def test_stop_sent_before_new_transcript_when_reply_running():
    h = Harness(replies=[["<BLOCK>"], ["Yeni."]], transcripts=["bir", "iki"])
    await h.utter()
    await asyncio.sleep(0.01)
    n = len(h.sent)
    h.session._ep.script.append([("utterance", b"\x01" * 2048)])
    await h.session.on_audio(FRAME)
    later = [m["type"] for m in h.sent[n:]]
    assert later.index("stop") < later.index("transcript")


async def test_echo_drop_clears_interrupt_note():
    h = Harness(replies=[["Buradayım, Patron. ", "<BLOCK>"], ["Tamam."]],
                transcripts=["anlat", "buradayım patron", "saat kaç"])
    await h.utter()
    await asyncio.sleep(0.01)
    await h.events(("barge_in", None))
    await h.utter()  # yankı, atılır
    await h.utter()
    await h.session.drain()
    assert h.reply_calls[-1] == {"text": "saat kaç", "interrupted_after": None}


async def test_deaf_mark_only_when_finished():
    h = Harness()
    await h.utter()
    await h.session.drain()
    await h.end_all()
    assert h.ep.deaf_marks == 1

# ---- HUD ölçümleri ----


async def test_metrics_sent_once_after_first_audio():
    h = Harness(replies=[["Bir. ", "İki. ", "Üç."]])
    await h.utter()
    await h.session.drain()
    metrics = [m for m in h.sent if m["type"] == "metrics"]
    assert len(metrics) == 1
    m = metrics[0]
    assert m["stt_ms"] >= 0 and m["first_audio_ms"] >= 0
    first_audio = next(i for i, x in enumerate(h.sent) if x["type"] == "audio")
    assert h.sent.index(m) == first_audio + 1


async def test_no_metrics_when_echo_dropped():
    h = Harness(transcripts=[""])
    await h.utter()
    await h.session.drain()
    assert not [m for m in h.sent if m["type"] == "metrics"]
