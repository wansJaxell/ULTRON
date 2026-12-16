"""Sesli oturum: uyku -> dikte -> çalışma -> rapor; yardımcı ajan; dürüstlük denetimi."""
import asyncio
import base64

from voice.ajan import AgentEvent
from voice.beyin import CoreUnavailable
from voice.oturum import (
    APPROVE_ASK_TEXT,
    APPROVE_TIMEOUT_TEXT,
    APPROVE_UNCLEAR_TEXT,
    PLUGIN_ASK_TEXT,
    ASK_HELPER_TEXT,
    BG_FULL_TEXT,
    BG_NONE_TEXT,
    BG_STARTED_TEXT,
    GPU_FREE_TEXT,
    NOTE_DONE_TEXT,
    BUSY_TEXT,
    DECLINED_TEXT,
    FALLBACK_TEXT,
    HELPER_NO_ACTION_TEXT,
    NO_TASK_TEXT,
    STOPPED_TEXT,
    Session,
)
from voice.tts import TTSUnavailable

FRAME = b"\x00" * 1024
FALLBACK = b"FALLBACK-WAV"
IDLE = 10  # testlerde "30 saniye" = 10 sessiz çerçeve
ANNOUNCE = 5  # duyurudan önce gereken sessizlik (çerçeve)


def T(text):
    return AgentEvent("text", text=text)


def tool(call_id="c1", name="write", args=None, ok=True):
    args = args or {"path": "proje/bot/config.json"}
    return [AgentEvent("tool_start", call_id=call_id, tool=name, args=args), AgentEvent("tool_end", call_id=call_id, ok=ok)]


class FakeEndpointer:
    def __init__(self):
        self.script = []
        self.speaking = []
        self.deaf_marks = 0

    def feed(self, frame):
        return self.script.pop(0) if self.script else []

    def set_speaking(self, on):
        self.speaking.append(on)

    def mark_playback_ended(self):
        self.deaf_marks += 1


class FakeAgent:
    def __init__(self, runs, fail=None):
        self.runs = list(runs)
        self.fail = fail
        self.calls = []
        self.keys = []  # her çağrının oturum anahtarı (None = ön plan)
        self.aborts = 0
        self.abort_keys = []
        self.resolved = []
        self.block = asyncio.Event()

    async def run(self, text, *, helper=False, notes=(), key=None):
        self.calls.append({"text": text, "helper": helper, "notes": list(notes)})
        self.keys.append(key)
        if self.fail:
            raise self.fail
        for ev in self.runs.pop(0) if self.runs else []:
            if ev == "<BLOCK>":
                await self.block.wait()
                continue
            yield ev

    async def abort(self, key=None):
        self.aborts += 1
        self.abort_keys.append(key)

    async def resolve(self, approval_id, allow):
        self.resolved.append((approval_id, allow))
        self.block.set()  # onay gelince iş sürer


class Harness:
    def __init__(self, runs=(), heard=(), synth_fail=False, agent_fail=None, **kw):
        self.sent = []
        self.ep = FakeEndpointer()
        self.heard = list(heard)
        self.agent = FakeAgent(runs, agent_fail)
        self.synth_fail = synth_fail

        async def send(msg):
            self.sent.append(msg)

        def transcribe(audio):
            return self.heard.pop(0)

        async def synthesize(text, settings):
            if self.synth_fail:
                raise TTSUnavailable("offline")
            return f"WAV:{text}".encode()

        self.gpu = list(kw.get("gpu", []))

        async def gpu_busy():
            return self.gpu.pop(0) if self.gpu else False

        self.s = Session(send, endpointer=self.ep, transcribe=transcribe, agent=self.agent, synthesize=synthesize,
                         settings={}, fallback_wav=FALLBACK, gpu_busy=gpu_busy, silence_s=IDLE * 0.032,
                         listen_s=kw.get('listen_s', IDLE * 0.032), announce_s=ANNOUNCE * 0.032,
                         gpu_poll_s=kw.get("gpu_poll_s", 1000.0), gpu_long_s=kw.get("gpu_long_s", 300.0),
                         researcher=kw.get("researcher"), notebook=kw.get("notebook"),
                         vault_search=kw.get("vault_search"), image_maker=kw.get("image_maker"))

    async def events(self, *evs):
        for e in evs:
            self.ep.script.append([e])
            await self.s.on_audio(FRAME)

    async def say(self, *texts):
        """Patron konuşur: her söz ayrı bir duraksamayla biter."""
        for t in texts:
            self.heard.append(t)
            await self.events(("speech_start", None), ("utterance", b"\x01" * 2048))

    async def quiet(self, frames=IDLE):
        for _ in range(frames):
            await self.s.on_audio(FRAME)

    async def played(self):
        """Tarayıcı kuyruktaki tüm sesleri çalıp bitirdi."""
        for m in [m for m in self.sent if m["type"] == "audio"]:
            await self.s.on_message({"type": "playback", "event": "ended", "id": m["id"]})

    async def done(self):
        await self.s.drain()
        await self.played()

    def of(self, kind):
        return [m for m in self.sent if m["type"] == kind]

    def spoken(self):
        return [m["text"] for m in self.of("audio")]

    def states(self):
        return [m["state"] for m in self.of("state")]

    def cues(self):
        return [m["name"] for m in self.of("cue")]


# ---- uyku ve uyandırma ----


async def test_asleep_ignores_speech_without_wake_word():
    h = Harness()
    await h.say("merhaba nasılsın", "Ah!")
    assert h.agent.calls == [] and h.of("transcript") == [] and h.s.mode == "sleep"
    assert "hearing" not in h.states()


async def test_wake_word_starts_listening_with_cue():
    h = Harness()
    await h.say("Ultron")
    assert h.s.mode == "dictate" and h.s.state == "listening"
    assert h.cues() == ["wake"]


async def test_hello_reports_state_and_status():
    h = Harness()
    await h.s.on_message({"type": "hello"})
    assert {"type": "state", "state": "sleep"} in h.sent
    assert h.of("status")[0] == {"type": "status", "core": True, "tts": True, "gpu_busy": False}


# ---- dikte: HADİ ve sessizlik ----


async def test_dictation_collects_until_hadi():
    h = Harness(runs=[[T("Tamam.")]])
    await h.say("Ultron", "config dosyasını yaz", "içine binance koy")
    assert h.agent.calls == []
    assert h.of("dictation")[-1]["text"] == "config dosyasını yaz içine binance koy"
    await h.say("Hadi.")
    await h.done()
    assert [c["text"] for c in h.agent.calls] == ["config dosyasını yaz içine binance koy"]
    assert h.of("transcript") == [{"type": "transcript", "text": "config dosyasını yaz içine binance koy"}]
    assert h.cues() == ["wake", "go"]


async def test_wake_and_request_in_one_breath():
    h = Harness(runs=[[T("On dört otuz.")]])
    await h.say("Ultron saat kaç hadi")
    await h.done()
    assert h.agent.calls[0]["text"] == "saat kaç"


async def test_silence_submits_what_was_said():
    h = Harness(runs=[[T("Rapor hazır.")]])
    await h.say("Ultron", "durum raporu ver")
    await h.quiet(IDLE - 1)
    assert h.agent.calls == []
    await h.quiet(1)
    await h.done()
    assert h.agent.calls[0]["text"] == "durum raporu ver"


async def test_silence_with_nothing_said_goes_back_to_sleep():
    h = Harness()
    await h.say("Ultron")
    await h.quiet()
    assert h.s.mode == "sleep" and h.s.state == "sleep" and h.agent.calls == []
    assert h.cues() == ["wake", "sleep"]


async def test_speech_resets_the_silence_timer():
    h = Harness(runs=[[T("Tamam.")]])
    await h.say("Ultron", "bir")
    await h.quiet(IDLE - 2)
    await h.say("iki")
    await h.quiet(IDLE - 2)
    assert h.agent.calls == []


async def test_cancel_clears_dictation_and_sleeps():
    h = Harness()
    await h.say("Ultron", "şunu yaz", "İptal.")
    assert h.s.mode == "sleep" and h.agent.calls == []
    assert h.of("dictation")[-1]["text"] == "" and "cancel" in h.cues()


async def test_hadi_inside_sentence_is_not_a_command():
    h = Harness()
    await h.say("Ultron", "hadi bakalım önce şunu konuşalım")
    assert h.agent.calls == [] and h.s.mode == "dictate"


# ---- cevap ve seslendirme ----


async def test_reply_spoken_sentence_by_sentence_then_listens():
    h = Harness(runs=[[T("Bir. "), T("İki.")]])
    await h.say("Ultron", "say", "hadi")
    await h.s.drain()
    assert h.spoken() == ["Bir.", "İki."]
    assert base64.b64decode(h.of("audio")[0]["wav_b64"]) == b"WAV:Bir."
    assert h.s.state == "speaking"
    await h.played()
    assert h.s.mode == "dictate" and h.s.state == "listening"
    assert h.ep.deaf_marks == 1 and h.ep.speaking[-1] is False


async def test_follow_up_needs_no_wake_word():
    h = Harness(runs=[[T("Bir.")], [T("İki.")]])
    await h.say("Ultron", "ilk soru", "hadi")
    await h.done()
    await h.say("ikinci soru", "hadi")
    await h.done()
    assert [c["text"] for c in h.agent.calls] == ["ilk soru", "ikinci soru"]


async def test_metrics_sent_once_after_first_audio():
    h = Harness(runs=[[T("Bir. İki. Üç.")]])
    await h.say("Ultron", "say", "hadi")
    await h.done()
    assert len(h.of("metrics")) == 1
    m = h.of("metrics")[0]
    assert m["stt_ms"] >= 0 and m["first_audio_ms"] >= 0


async def test_tts_failure_sends_caption_instead():
    h = Harness(runs=[[T("Merhaba.")]], synth_fail=True)
    await h.say("Ultron", "selam", "hadi")
    await h.done()
    assert {"type": "caption", "text": "Merhaba."} in h.sent and h.of("audio") == []
    assert h.of("status")[-1]["tts"] is False and h.s.state == "listening"


async def test_core_unavailable_plays_fallback():
    h = Harness(agent_fail=CoreUnavailable("down"))
    await h.say("Ultron", "selam", "hadi")
    await h.s.drain()
    assert base64.b64decode(h.of("audio")[0]["wav_b64"]) == FALLBACK
    assert {"type": "caption", "text": FALLBACK_TEXT} in h.sent
    assert h.of("status")[-1]["core"] is False
    await h.played()
    assert h.s.mode == "dictate"


# ---- çalışma: gürültü kesmez, ULTRON dur keser ----


async def test_noise_and_talk_during_work_do_not_cancel():
    h = Harness(runs=[["<BLOCK>", T("Bitti.")]])
    await h.say("Ultron", "uzun bir iş", "hadi")
    await asyncio.sleep(0.01)
    await h.say("öhö öhö", "televizyonda maç var")
    assert h.agent.aborts == 0 and not h.s._run_task.done() and h.s.mode == "work"
    h.agent.block.set()
    await h.done()
    assert h.spoken() == ["Bitti."]


async def test_ultron_dur_aborts_work():
    h = Harness(runs=[["<BLOCK>", T("Bitti.")]])
    await h.say("Ultron", "uzun bir iş", "hadi")
    await asyncio.sleep(0.01)
    task = h.s._run_task
    await h.say("ULTRONDUR")
    assert h.agent.aborts == 1 and task.cancelled()
    assert h.spoken() == [STOPPED_TEXT] and h.s.mode == "dictate"
    assert h.of("work")[-1]["active"] is False


async def test_wake_word_without_stop_keeps_working():
    h = Harness(runs=[["<BLOCK>", T("Bitti.")]])
    await h.say("Ultron", "uzun bir iş", "hadi")
    await asyncio.sleep(0.01)
    await h.say("Ultron ne yapıyorsun")
    assert h.agent.aborts == 0 and not h.s._run_task.done()
    assert h.spoken() == [BUSY_TEXT]


async def test_tool_calls_become_activity_lines():
    h = Harness(runs=[[*tool("c1", "write", {"path": "C:/x/Projeler/bot/config.json"}), *tool("c2", "exec", {"command": "python bot.py"}, ok=False), T("Yazdım.")]])
    await h.say("Ultron", "config yaz", "hadi")
    await h.done()
    acts = h.of("activity")
    assert [(a["id"], a["phase"], a["label"], a["who"]) for a in acts] == [
        ("c1", "start", "yazıyor", "YEREL"), ("c1", "end", "yazdı", "YEREL"),
        ("c2", "start", "çalıştırıyor", "YEREL"), ("c2", "end", "HATA", "YEREL"),
    ]
    assert acts[0]["target"] == "bot/config.json"
    work = h.of("work")
    assert work[0] == {"type": "work", "active": True, "who": "YEREL"}
    assert {"type": "work", "folder": "…\\Projeler\\bot"} in work
    assert work[-1]["active"] is False
    assert "working" in h.states()


# ---- dürüstlük denetimi ve yardımcı ----


async def test_claim_without_action_is_retried_then_helper_is_offered():
    h = Harness(runs=[[T("Config dosyasını oluşturuyorum.")], [T("Hemen yazıyorum.")]])
    await h.say("Ultron", "config dosyası oluştur", "hadi")
    await h.done()
    assert [c["helper"] for c in h.agent.calls] == [False, False]
    assert h.agent.calls[1]["text"] == "config dosyası oluştur"
    assert any("araç" in n for n in h.agent.calls[1]["notes"])
    assert [a["label"] for a in h.of("activity")] == ["İŞLEM YOK", "İŞLEM YOK"]
    assert h.spoken()[-1] == ASK_HELPER_TEXT and h.s.mode == "confirm" and h.cues()[-1] == "ask"
    assert h.s.state == "asking"  # ekranda "evet / hayır" beklendiği görünür


async def test_retry_that_really_works_needs_no_helper():
    h = Harness(runs=[[T("Config dosyasını oluşturuyorum.")], [*tool(), T("Dosyayı yazdım.")]])
    await h.say("Ultron", "config dosyası oluştur", "hadi")
    await h.done()
    assert ASK_HELPER_TEXT not in h.spoken() and h.s.mode == "dictate"


async def test_plain_chat_is_never_questioned():
    h = Harness(runs=[[T("Hava güneşli, Patron.")]])
    await h.say("Ultron", "hava nasıl", "hadi")
    await h.done()
    assert len(h.agent.calls) == 1 and h.s.mode == "dictate"


async def test_admitted_failure_offers_helper():
    h = Harness(runs=[[*tool(ok=False), T("Bunu yapamıyorum, Patron.")]])
    await h.say("Ultron", "model eğit", "hadi")
    await h.done()
    assert len(h.agent.calls) == 1 and h.spoken()[-1] == ASK_HELPER_TEXT and h.s.mode == "confirm"


async def test_yes_hands_the_task_to_the_helper():
    h = Harness(runs=[[T("Bunu yapamıyorum.")], [*tool("h1"), T("Bot hazır.")]])
    await h.say("Ultron", "binance botu yaz", "hadi")
    await h.done()
    await h.say("Evet, ver.")
    await h.done()
    assert h.agent.calls[1] == {"text": "binance botu yaz", "helper": True, "notes": []}
    assert h.of("activity")[-1]["who"] == "YARDIMCI"
    assert {"type": "work", "active": True, "who": "YARDIMCI"} in h.sent
    assert h.spoken()[-1] == "Bot hazır." and h.s.mode == "dictate"


async def test_no_keeps_the_task_local():
    h = Harness(runs=[[T("Bunu yapamıyorum.")]])
    await h.say("Ultron", "binance botu yaz", "hadi")
    await h.done()
    await h.say("Hayır, kalsın.")
    await h.done()
    assert len(h.agent.calls) == 1 and h.spoken()[-1] == DECLINED_TEXT and h.s.mode == "dictate"


async def test_unclear_answer_is_treated_as_new_dictation():
    h = Harness(runs=[[T("Bunu yapamıyorum.")]])
    await h.say("Ultron", "binance botu yaz", "hadi")
    await h.done()
    await h.say("önce şunu söyle hava nasıl")
    assert h.s.mode == "dictate" and h.of("dictation")[-1]["text"] == "önce şunu söyle hava nasıl"
    assert len(h.agent.calls) == 1


async def test_helper_command_delegates_the_last_task():
    h = Harness(runs=[[*tool(), T("Yazdım.")], [*tool("h1"), T("Yardımcı bitirdi.")]])
    await h.say("Ultron", "config dosyası oluştur", "hadi")
    await h.done()
    await h.say("Yardımcını çalıştır.", "hadi")
    await h.done()
    assert h.agent.calls[1]["helper"] is True and h.agent.calls[1]["text"] == "config dosyası oluştur"


async def test_helper_command_with_its_own_task_text():
    h = Harness(runs=[[T("Tamam.")]])
    long = "bu işi yardımcıya ver binance için websocket bağlantısı kur ve verileri dosyaya kaydet"
    await h.say("Ultron", long, "hadi")
    await h.done()
    assert h.agent.calls == [{"text": long, "helper": True, "notes": []}]


async def test_helper_command_without_any_task_asks_what():
    h = Harness()
    await h.say("Ultron", "yardımcını çalıştır", "hadi")
    await h.played()
    assert h.agent.calls == [] and h.spoken() == [NO_TASK_TEXT] and h.s.mode == "dictate"


async def test_helper_report_reaches_local_brain_as_note():
    h = Harness(runs=[[T("Tamam.")], [*tool("h1"), T("Bot hazır, üç dosya yazdım.")], [T("Anladım.")]])
    await h.say("Ultron", "bot yaz", "hadi")
    await h.done()
    await h.say("yardımcıya ver", "hadi")
    await h.done()
    await h.say("ne yaptı yardımcı", "hadi")
    await h.done()
    notes = h.agent.calls[2]["notes"]
    assert h.agent.calls[2]["helper"] is False
    assert any("Yardımcı" in n and "Bot hazır" in n for n in notes)


async def test_helper_failure_is_said_out_loud():
    h = Harness(runs=[[*tool(), T("Yazdım.")]])
    await h.say("Ultron", "bot yaz", "hadi")
    await h.done()
    h.agent.fail = CoreUnavailable("nvidia down")
    await h.say("yardımcını çalıştır", "hadi")
    await h.done()
    assert "Yardımcıya ulaşamadım, Patron." in h.spoken() and h.s.mode == "dictate"


# ---- yankı ve söz kesme ----


async def test_own_voice_is_not_taken_as_dictation():
    h = Harness(runs=[[T("Buradayım, Patron.")]])
    await h.say("Ultron", "orada mısın", "hadi")
    await h.s.drain()
    h.heard.append("buradayım patron")
    await h.events(("barge_in", None), ("utterance", b"\x01" * 2048))
    assert h.of("dictation")[-1]["text"] == ""


async def test_barge_in_after_answer_stops_voice_and_listens():
    h = Harness(runs=[[T("Uzun bir cevap veriyorum.")], [T("Peki.")]])
    await h.say("Ultron", "anlat", "hadi")
    await h.s.drain()
    h.heard.append("tamam yeter şimdi şunu yap")
    await h.events(("barge_in", None))
    assert h.sent[-2] == {"type": "stop"} and h.s.state == "hearing"
    await h.events(("utterance", b"\x01" * 2048))
    assert h.of("dictation")[-1]["text"] == "tamam yeter şimdi şunu yap"
    await h.say("hadi")
    await h.done()
    assert any("kesti" in n for n in h.agent.calls[1]["notes"])


async def test_barge_in_during_work_only_silences_the_voice():
    h = Harness(runs=[[T("Başlıyorum. "), "<BLOCK>", T("Bitti.")]])
    await h.say("Ultron", "uzun iş", "hadi")
    await asyncio.sleep(0.01)
    h.heard.append("bir şey dedim")
    await h.events(("barge_in", None), ("utterance", b"\x01" * 2048))
    assert {"type": "stop"} in h.sent and h.agent.aborts == 0 and not h.s._run_task.done()


# ---- komut onayı (sesle) ----

EXEC = {"command": "python bot.py"}


def approval_run():
    return [AgentEvent("tool_start", call_id="c1", tool="exec", args=EXEC), AgentEvent("approval", call_id="a1", text="python bot.py"),
            "<BLOCK>", AgentEvent("tool_end", call_id="c1", ok=True), T("Çalıştırdım.")]


async def waiting_for_approval():
    h = Harness(runs=[approval_run()])
    await h.say("Ultron", "botu çalıştır", "hadi")
    await asyncio.sleep(0.01)
    await h.played()
    return h


async def test_command_needs_spoken_approval():
    h = await waiting_for_approval()
    assert h.s.mode == "approve" and h.s.state == "asking"
    assert h.spoken() == [f"{APPROVE_ASK_TEXT} python bot.py"] and h.cues()[-1] == "ask"
    assert h.of("activity")[-1]["label"] == "ONAY BEKLİYOR" and h.agent.resolved == []


async def test_yes_allows_the_command_once():
    h = await waiting_for_approval()
    await h.say("Evet, çalıştır.")
    assert h.agent.resolved == [("a1", True)]
    await h.done()
    assert h.spoken()[-1] == "Çalıştırdım." and h.s.mode == "dictate"
    assert any(a["label"] == "izin verildi" for a in h.of("activity"))


async def test_no_denies_the_command():
    h = await waiting_for_approval()
    await h.say("Hayır.")
    assert h.agent.resolved == [("a1", False)]
    await h.done()
    assert any(a["label"] == "reddedildi" and a["ok"] is False for a in h.of("activity"))


async def test_unclear_answer_asks_again():
    h = await waiting_for_approval()
    await h.say("bilmem ki")
    assert h.agent.resolved == [] and h.s.mode == "approve" and h.spoken()[-1] == APPROVE_UNCLEAR_TEXT


async def test_silence_denies_the_command():
    h = await waiting_for_approval()
    await h.quiet()
    assert h.agent.resolved == [("a1", False)] and APPROVE_TIMEOUT_TEXT in h.spoken()


async def test_ultron_dur_during_approval_denies_and_stops():
    h = await waiting_for_approval()
    await h.say("Ultron dur")
    assert h.agent.resolved == [("a1", False)] and h.agent.aborts == 1
    assert h.spoken()[-1] == STOPPED_TEXT and h.s.mode == "dictate"


async def test_helper_notes_show_up_in_activity():
    h = Harness(runs=[[*tool(), T("Yazdım.")], [AgentEvent("note", text="model-a cevap vermiyor, sıradaki deneniyor"), *tool("h1"), T("Bitti.")]])
    await h.say("Ultron", "bot yaz", "hadi")
    await h.done()
    await h.say("yardımcını çalıştır", "hadi")
    await h.done()
    line = [a for a in h.of("activity") if a["label"] == "UYARI"][-1]
    assert line["label"] == "UYARI" and line["who"] == "YARDIMCI" and "model-a" in line["target"] and line["ok"] is False


async def test_helper_that_did_nothing_is_exposed():
    h = Harness(runs=[[*tool(), T("Yazdım.")], [T("Bu iş zaten bitmiş, Patron. Bot çalıştırıldı.")], [T("Anladım.")]])
    await h.say("Ultron", "bot yaz", "hadi")
    await h.done()
    await h.say("yardımcını çalıştır", "hadi")
    await h.done()
    line = h.of("activity")[-1]
    assert line["label"] == "İŞLEM YOK" and line["who"] == "YARDIMCI" and line["ok"] is False
    assert h.spoken()[-1] == HELPER_NO_ACTION_TEXT
    await h.say("ne oldu", "hadi")
    await h.done()
    assert any("hiçbir araç" in n for n in h.agent.calls[2]["notes"])


async def test_long_sentence_with_yes_word_does_not_approve_command():
    h = await waiting_for_approval()
    await h.say("tamam geliyorum bir dakika bekle çayı da getir")
    assert h.agent.resolved == [] and h.s.mode == "approve" and h.spoken()[-1] == APPROVE_UNCLEAR_TEXT


async def test_long_sentence_with_yes_word_does_not_send_task_to_helper():
    h = Harness(runs=[[T("Bunu yapamıyorum.")]])
    await h.say("Ultron", "binance botu yaz", "hadi")
    await h.done()
    await h.say("tamam ama önce şunu söyle bugün hava nasıl olacak")
    assert len(h.agent.calls) == 1 and h.s.mode == "dictate"


async def test_short_silence_submits_but_long_wait_keeps_listening():
    h = Harness(runs=[[T("Tamam.")]], listen_s=40 * 0.032)  # söz bitince 10 çerçeve, boşken 40 çerçeve
    await h.say("Ultron")
    await h.quiet(IDLE + 5)
    assert h.s.mode == "dictate"  # hiçbir şey söylenmedi: kısa sessizlik uyutmaz
    await h.say("saat kaç")
    await h.quiet(IDLE)
    await h.done()
    assert h.agent.calls[0]["text"] == "saat kaç"  # HADİ demeden, kısa sessizlikle gitti
    await h.quiet(IDLE + 5)
    assert h.s.mode == "dictate"
    await h.quiet(40)
    assert h.s.mode == "sleep"


# ---- arka plan işleri ve kendiliğinden konuşma ----


async def start_background(h, text="piyasayı incele, bitince haber ver"):
    await h.say("Ultron", text, "hadi")
    await asyncio.sleep(0.01)
    await h.played()


async def test_background_job_runs_and_is_announced():
    h = Harness(runs=[["<BLOCK>", *tool("b1"), T("Rapor hazır. İki dosya yazdım. Üçüncü cümle. Dördüncü cümle.")]])
    await start_background(h)
    assert h.agent.calls[0]["text"] == "piyasayı incele"
    assert h.agent.keys[0].startswith("agent:main:ultron-arka-")
    assert h.spoken() == [BG_STARTED_TEXT] and not h.s._running() and h.s.mode == "dictate"
    assert [j["name"] for j in h.of("jobs")[-1]["items"]] == ["piyasayı incele"]
    h.agent.block.set()
    await asyncio.sleep(0.01)
    act = [a for a in h.of("activity") if a["id"] == "b1"]
    assert act and act[0]["target"].startswith("[piyasayı incele] ")
    await h.quiet(ANNOUNCE)
    assert h.spoken()[1:] == ["Patron, piyasayı incele bitti.", "Rapor hazır.", "İki dosya yazdım.", "Üçüncü cümle."]
    assert h.of("jobs")[-1]["items"] == []
    await h.played()
    assert h.s.mode == "dictate" and h.s.state == "listening"


async def test_announcement_wakes_from_sleep_into_listening():
    h = Harness(runs=[["<BLOCK>", T("Bitti.")]])
    await start_background(h)
    await h.quiet(IDLE)
    assert h.s.mode == "sleep"
    h.agent.block.set()
    await asyncio.sleep(0.01)
    await h.quiet(ANNOUNCE)
    assert "Patron, piyasayı incele bitti." in h.spoken()
    await h.played()
    assert h.s.mode == "dictate"  # cevap vermek için yeniden "ULTRON" demeye gerek yok


async def test_announcement_waits_for_dictation_and_foreground_work():
    h = Harness(runs=[["<BLOCK>", T("Arka bitti.")], ["<BLOCK>", T("Ön bitti.")]])
    await start_background(h)
    await h.say("ikinci iş")
    h.agent.block.set()
    await asyncio.sleep(0.01)
    await h.quiet(ANNOUNCE - 1)
    assert "Patron, piyasayı incele bitti." not in h.spoken()  # Patron dikte ediyor
    await h.say("hadi")
    await h.done()
    await h.quiet(ANNOUNCE)
    spoken = h.spoken()
    assert spoken.index("Ön bitti.") < spoken.index("Patron, piyasayı incele bitti.")


async def test_background_limit_is_two():
    h = Harness(runs=[["<BLOCK>"], ["<BLOCK>"]])
    await start_background(h, "birinci iş, bitince haber ver")
    await start_background(h, "ikinci iş, arka planda yap")
    await start_background(h, "üçüncü iş, bitince haber ver")
    assert len(h.agent.calls) == 2 and h.spoken()[-1] == BG_FULL_TEXT


async def test_jobs_query_lists_running_jobs():
    h = Harness(runs=[["<BLOCK>"]])
    await h.say("Ultron", "arka planda ne var", "hadi")
    await h.played()
    assert h.spoken() == [BG_NONE_TEXT] and h.agent.calls == []
    await start_background(h)
    await h.say("arka planda ne var", "hadi")
    await h.played()
    assert h.spoken()[-1] == "Arka planda 1 iş var: piyasayı incele."


async def test_stop_job_by_name():
    h = Harness(runs=[["<BLOCK>", T("Bitti.")]])
    await start_background(h, "araştırma yap konu yapay zekâ, bitince haber ver")
    job_key = h.agent.keys[0]
    await h.say("araştırmayı durdur", "hadi")
    await h.played()
    assert h.agent.abort_keys == [job_key]
    assert h.spoken()[-1] == "araştırma yap konu durduruldu, Patron."
    assert h.of("jobs")[-1]["items"] == [] and len(h.agent.calls) == 1
    h.agent.block.set()
    await h.quiet(ANNOUNCE)
    assert "Patron, araştırma yap konu bitti." not in h.spoken()


async def test_ultron_dur_stops_only_foreground():
    h = Harness(runs=[["<BLOCK>", T("Arka.")], ["<BLOCK>", T("Ön.")]])
    await start_background(h)
    bg_task = next(iter(h.s._jobs.list())).task
    await h.say("uzun ön plan işi", "hadi")
    await asyncio.sleep(0.01)
    await h.say("ULTRONDUR")
    assert h.agent.abort_keys == [None] and not bg_task.done()


async def test_background_approval_is_asked_through_the_queue():
    h = Harness(runs=[[AgentEvent("approval", call_id="a9", text="python x.py"), "<BLOCK>", T("Bitti.")]])
    await start_background(h)
    await h.quiet(ANNOUNCE)
    assert h.spoken()[-1] == f"{APPROVE_ASK_TEXT} python x.py" and h.s.mode == "approve"
    await h.played()
    await h.say("evet")
    assert h.agent.resolved == [("a9", True)] and h.s.mode == "dictate"


async def test_background_approval_silence_denies():
    h = Harness(runs=[[AgentEvent("approval", call_id="a9", text="python x.py"), "<BLOCK>"]])
    await start_background(h)
    await h.quiet(ANNOUNCE)
    await h.played()
    await h.quiet(IDLE)
    assert h.agent.resolved == [("a9", False)]


async def test_failed_background_job_is_announced():
    h = Harness(runs=[[]])
    h.agent.fail = None
    await start_background(h)
    h.agent.fail = CoreUnavailable("koptu")
    await start_background(h, "ikinci iş, bitince haber ver")
    await h.quiet(ANNOUNCE)
    assert "Patron, ikinci iş tamamlanamadı." in h.spoken()


async def test_gpu_freed_after_long_busy_is_announced():
    h = Harness(gpu=[True, False], gpu_poll_s=2 * 0.032, gpu_long_s=0)
    await h.quiet(2)
    await h.quiet(2)
    await h.quiet(ANNOUNCE)
    assert h.spoken() == [GPU_FREE_TEXT]


async def test_gpu_short_busy_is_not_announced():
    h = Harness(gpu=[True, False], gpu_poll_s=2 * 0.032, gpu_long_s=300)
    await h.quiet(4 + ANNOUNCE)
    assert h.spoken() == []



# ---- derin araştırma ----


class FakeResearcher:
    def __init__(self, events):
        self.events = events
        self.calls = []

    async def run(self, question, *, key):
        self.calls.append((question, key))
        for ev in self.events:
            yield ev


async def test_research_request_runs_researcher_in_background():
    r = FakeResearcher([AgentEvent("tool_start", call_id="d1", tool="deep_research", args={"query": "q"}),
                        AgentEvent("tool_end", call_id="d1", tool="deep_research"),
                        T("Satışlar arttı. Togg lider."), T(" Rapor araştırmalar klasöründe.")])
    h = Harness(researcher=r)
    await h.say("Ultron", "Türkiye'de elektrikli araç satışlarını araştır", "hadi")
    await asyncio.sleep(0.01)
    await h.played()
    assert r.calls and r.calls[0][0] == "Türkiye'de elektrikli araç satışlarını araştır"
    assert r.calls[0][1].startswith("agent:main:ultron-arka-")
    assert h.agent.calls == [] and h.spoken()[0] == BG_STARTED_TEXT
    await h.quiet(ANNOUNCE)
    assert h.spoken()[1] == "Patron, Türkiye'de elektrikli araç araştırması bitti."
    assert h.spoken()[2:4] == ["Satışlar arttı.", "Togg lider."]
    act = [a for a in h.of("activity") if a["id"] == "d1"]
    assert act[0]["label"] == "araştırıyor" and act[0]["target"].startswith("[Türkiye'de elektrikli araç araştırması]")


async def test_research_can_be_stopped_by_name():
    class Slow(FakeResearcher):
        async def run(self, question, *, key):
            self.calls.append((question, key))
            await asyncio.Event().wait()
            yield  # pragma: no cover

    h = Harness(researcher=Slow([]))
    await h.say("Ultron", "kuantum bilgisayarları araştır", "hadi")
    await asyncio.sleep(0.01)
    await h.played()
    await h.say("araştırmayı durdur", "hadi")
    await h.played()
    assert h.spoken()[-1] == "kuantum bilgisayarları araştırması durduruldu, Patron."



async def test_plugin_approval_is_asked_in_plain_words():
    h = Harness(runs=[[AgentEvent("approval", call_id="plugin:1", text='Tarayıcıda yaz: "lofi müzik"', tool="plugin"), "<BLOCK>", T("Yazdım.")]])
    await h.say("Ultron", "youtube'da lofi müzik ara", "hadi")
    await asyncio.sleep(0.01)
    assert h.spoken()[-1] == f'{PLUGIN_ASK_TEXT} Tarayıcıda yaz: "lofi müzik"'
    line = h.of("activity")[-1]
    assert line["label"] == "ONAY BEKLİYOR" and "lofi" in line["target"]
    await h.played()
    await h.say("evet")
    assert h.agent.resolved == [("plugin:1", True)]



# ---- not kasası ----


async def test_note_is_written_by_code_not_by_the_model():
    written = []

    async def notebook(text):
        written.append(text)
        return "C:/x/ULTRON-isleri/kasa/gelen/2026-12-16-140509.md"

    h = Harness(notebook=notebook)
    await h.say("Ultron", "şunu not al, Binance botunda risk yüzde iki", "hadi")
    await h.played()
    assert written == ["Binance botunda risk yüzde iki"] and h.agent.calls == []
    assert h.spoken() == [NOTE_DONE_TEXT]
    line = h.of("activity")[-1]
    assert line["label"] == "yazdı" and line["target"].endswith("gelen/2026-12-16-140509.md")
    await h.say("ne not aldın", "hadi")
    await h.done()
    assert any("Binance botunda risk yüzde iki" in n for n in h.agent.calls[-1]["notes"])



async def test_vault_question_gets_found_notes_as_context():
    def vault_search(query):
        assert query == "video çözünürlüğü hakkında"
        return [("C:/x/kasa/gelen/a.md", "Video projelerinde varsayılan çözünürlük 1080p olacak.")]

    h = Harness(runs=[[T("Kasada 1080p yazıyor.")]], vault_search=vault_search)
    await h.say("Ultron", "kasada video çözünürlüğü hakkında ne var", "hadi")
    await h.done()
    call = h.agent.calls[0]
    assert call["text"] == "kasada video çözünürlüğü hakkında ne var"
    assert any("1080p" in n and "a.md" in n for n in call["notes"])


async def test_vault_question_without_hits_says_so_to_the_model():
    h = Harness(runs=[[T("Kasada yok.")]], vault_search=lambda q: [])
    await h.say("Ultron", "notlarda uzay gemisi ile ilgili ne var", "hadi")
    await h.done()
    assert any("hiçbir not bulunamadı" in n for n in h.agent.calls[0]["notes"])



# ---- görsel üretimi ----


async def test_image_request_runs_in_background_with_image_maker():
    maker = FakeResearcher([AgentEvent("tool_start", call_id="g1", tool="image_generate", args={"prompt": "a red robot"}),
                            AgentEvent("tool_end", call_id="g1", tool="image_generate"),
                            T("Görsel hazır, görseller klasörüne kaydettim.")])
    h = Harness(image_maker=maker)
    await h.say("Ultron", "karanlık odada kırmızı bir robot çiz", "hadi")
    await asyncio.sleep(0.01)
    await h.played()
    assert maker.calls[0][0] == "karanlık odada kırmızı bir robot çiz" and h.agent.calls == []
    assert h.spoken()[0] == BG_STARTED_TEXT
    await h.quiet(ANNOUNCE)
    assert h.spoken()[1] == "Patron, karanlık odada kırmızı görseli bitti."
    act = [a for a in h.of("activity") if a["id"] == "g1"][0]
    assert act["label"] == "üretiyor" and "a red robot" in act["target"]
