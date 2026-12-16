"""OpenClaw gateway WebSocket istemcisi: el sıkışma, iş akışı, araç olayları, durdurma, onay."""
import asyncio
import json

import pytest
from websockets.asyncio.server import serve

from voice.beyin import CoreUnavailable
from voice.gecit import HELPER_KEY, LOCAL_KEY, Gateway, GatewayAgent, build_message

TOKEN = "gizli-anahtar-123"


def chat(run, state, **kw):
    return {"event": "chat", "payload": {"runId": run, "state": state, **kw}}


def delta(run, text, replace=False):
    return chat(run, "delta", deltaText=text, **({"replace": True} if replace else {}))


def tool_ev(run, phase, name, call, **data):
    return {"event": "agent", "payload": {"runId": run, "stream": "tool", "data": {"phase": phase, "name": name, "toolCallId": call, **data}}}


class FakeGateway:
    """Protokol v4'ü taklit eden yerel sunucu: istekleri kaydeder, chat.send'e senaryodaki olayları yollar."""

    def __init__(self):
        self.requests = []
        self.connections = 0
        self.errors = {}  # method -> hata mesajı
        self.scenario = lambda run, key: [delta(run, "Tamam."), chat(run, "final")]
        self.hold = None  # asyncio.Event: senaryo ortasında bekletmek için
        self.ws = None
        self.tasks = []

    async def __aenter__(self):
        self.server = await serve(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc):
        for task in self.tasks:
            task.cancel()
        self.server.close()
        await self.server.wait_closed()

    @property
    def url(self):
        return f"ws://127.0.0.1:{self.port}"

    def sent(self, method):
        return [r["params"] for r in self.requests if r["method"] == method]

    async def emit(self, ev):
        await self.ws.send(json.dumps({"type": "event", **ev}))

    async def _handle(self, ws):
        self.ws = ws
        self.connections += 1
        await ws.send(json.dumps({"type": "event", "event": "connect.challenge", "payload": {"nonce": "n1"}}))
        async for raw in ws:
            req = json.loads(raw)
            self.requests.append(req)
            method = req["method"]
            if method in self.errors:
                await ws.send(json.dumps({"type": "res", "id": req["id"], "ok": False,
                                          "error": {"code": "INVALID_REQUEST", "message": self.errors[method]}}))
                continue
            await ws.send(json.dumps({"type": "event", "event": "tick", "payload": {}}))  # araya giren olay
            await ws.send(json.dumps({"type": "res", "id": req["id"], "ok": True, "payload": {"ok": True}}))
            if method == "chat.send":  # olaylar arka planda akar: sunucu yeni istekleri (durdur, onay) almaya devam eder
                self.tasks.append(asyncio.create_task(self._play(req["params"]["idempotencyKey"], req["params"]["sessionKey"])))

    async def _play(self, run, key):
        try:
            for ev in self.scenario(run, key):
                if ev == "HOLD":
                    await self.hold.wait()
                    continue
                await self.emit(ev)
        except Exception:
            pass  # bağlantı kapandı


def make(fake, **kw):
    gw = Gateway(fake.url, TOKEN)
    return gw, GatewayAgent(gw, folder=kw.pop("folder"), helper_models=kw.pop("helper_models", ["nvidia/x/y"]), session_tag="t1", **kw)


LOCAL = f"{LOCAL_KEY}-t1"


async def collect(agent, text, **kw):
    return [(e.kind, e.text or e.tool or e.call_id) async for e in agent.run(text, **kw)]


async def test_handshake_sends_token_scopes_and_caps(tmp_path):
    async with FakeGateway() as fake:
        gw, agent = make(fake, folder=str(tmp_path))
        await collect(agent, "selam")
        connect = fake.sent("connect")[0]
        assert connect["auth"] == {"token": TOKEN}
        assert connect["minProtocol"] == connect["maxProtocol"] == 4
        assert connect["client"]["id"] == "gateway-client" and connect["client"]["mode"] == "backend"
        assert {"tool-events", "exec-approvals", "chat-only-assistant-text"} <= set(connect["caps"])
        assert "operator.approvals" in connect["scopes"]
        assert TOKEN not in repr(gw)
        await gw.close()


async def test_sessions_prepared_with_folder_mode_and_helper_model(tmp_path):
    folder = tmp_path / "isler"
    async with FakeGateway() as fake:
        gw, agent = make(fake, folder=str(folder), helper_models=["nvidia/nvidia/nemotron"])
        await collect(agent, "selam")
        await collect(agent, "bir daha")
        assert fake.sent("sessions.patch") == []  # yardımcı modeli ancak yardımcı çalışınca seçilir
        await collect(agent, "yardımcı işi", helper=True)
        created = fake.sent("sessions.create")
        helper_key = created[1]["key"]
        assert created == [
            {"key": LOCAL, "cwd": str(folder), "permissionMode": "guarded"},  # bağlantı başına bir kez
            {"key": helper_key, "cwd": str(folder), "permissionMode": "guarded"},  # her yardımcı işi için yeni
        ]
        assert helper_key.startswith(HELPER_KEY + "-") and helper_key != HELPER_KEY
        assert fake.sent("sessions.patch") == [{"key": helper_key, "model": "nvidia/nvidia/nemotron"}]
        assert fake.sent("chat.send")[-1]["sessionKey"] == helper_key
        assert folder.is_dir()
        await collect(agent, "ikinci yardımcı işi", helper=True)
        assert fake.sent("sessions.create")[-1]["key"] not in (helper_key, LOCAL)  # eski hafıza taşınmaz
        await gw.close()


async def test_run_streams_text_and_tool_events(tmp_path):
    async with FakeGateway() as fake:
        fake.scenario = lambda run, key: [
            delta(run, "Dosyayı "), delta(run, "yazıyorum."),
            tool_ev(run, "start", "write", "c1", args={"path": "bot/config.json", "content": "{}"}),
            tool_ev(run, "result", "write", "c1", isError=False),
            delta(run, "", replace=True), delta(run, "Yazdım.", replace=True),
            tool_ev(run, "start", "exec", "c2", args={"command": "python bot.py"}),
            tool_ev(run, "result", "exec", "c2", isError=True),
            {"event": "agent", "payload": {"runId": run, "stream": "lifecycle", "data": {"phase": "end"}}},
            chat(run, "final", message={"content": [{"type": "text", "text": "tekrar edilmemeli"}]}),
            delta(run, "finalden sonra gelen yok sayılır"),
        ]
        gw, agent = make(fake, folder=str(tmp_path))
        events = [e async for e in agent.run("config yaz")]
        assert [(e.kind, e.text, e.tool, e.call_id, e.ok) for e in events] == [
            ("text", "Dosyayı ", "", "", True), ("text", "yazıyorum.", "", "", True),
            ("tool_start", "", "write", "c1", True), ("tool_end", "", "write", "c1", True),
            ("text", "\n", "", "", True), ("text", "\n", "", "", True), ("text", "Yazdım.", "", "", True),
            ("tool_start", "", "exec", "c2", True), ("tool_end", "", "exec", "c2", False),
        ]
        assert events[2].args == {"path": "bot/config.json", "content": "{}"}
        await gw.close()


async def test_local_and_helper_use_separate_sessions_and_prompts(tmp_path):
    async with FakeGateway() as fake:
        gw, agent = make(fake, folder=str(tmp_path))
        await collect(agent, "bot yaz", notes=["Yardımcı raporu: bitti"])
        await collect(agent, "bot yaz", helper=True)
        local, helper = fake.sent("chat.send")
        assert local["sessionKey"] == LOCAL and helper["sessionKey"].startswith(HELPER_KEY + "-")
        assert local["idempotencyKey"] != helper["idempotencyKey"]
        assert local["message"].endswith(build_message("bot yaz", ["Yardımcı raporu: bitti"], helper=False))
        assert local["message"].startswith("[Çalışma klasöründeki projeler:")  # klasör notu her işte en başta
        assert "[Yardımcı raporu: bitti]" in local["message"] and local["message"].endswith("bot yaz")
        assert "Yardımcı görevi" in helper["message"] and "Sesli sohbet" not in helper["message"]
        await gw.close()


async def test_events_of_other_runs_are_ignored(tmp_path):
    async with FakeGateway() as fake:
        fake.scenario = lambda run, key: [delta("baska-run", "sızmamalı"), delta(run, "Benim."), chat("baska-run", "final"), chat(run, "final")]
        gw, agent = make(fake, folder=str(tmp_path))
        assert await collect(agent, "x") == [("text", "Benim.")]
        await gw.close()


async def test_error_state_raises_core_unavailable(tmp_path):
    async with FakeGateway() as fake:
        fake.scenario = lambda run, key: [chat(run, "error", errorMessage="Unknown model: nvidia/x/y")]
        gw, agent = make(fake, folder=str(tmp_path))
        with pytest.raises(CoreUnavailable, match="Unknown model"):
            await collect(agent, "x", helper=True)
        await gw.close()


async def test_aborted_run_ends_quietly(tmp_path):
    async with FakeGateway() as fake:
        fake.scenario = lambda run, key: [delta(run, "Yarım"), chat(run, "aborted", stopReason="rpc")]
        gw, agent = make(fake, folder=str(tmp_path))
        assert await collect(agent, "x") == [("text", "Yarım")]
        await gw.close()


async def test_abort_targets_the_active_run(tmp_path):
    async with FakeGateway() as fake:
        fake.hold = asyncio.Event()
        fake.scenario = lambda run, key: [delta(run, "Başladım."), "HOLD", chat(run, "final")]
        gw, agent = make(fake, folder=str(tmp_path))
        task = asyncio.create_task(collect(agent, "uzun iş"))
        await asyncio.sleep(0.2)
        sender = asyncio.create_task(agent.abort())
        await asyncio.sleep(0.1)
        fake.hold.set()
        await sender
        await task
        run_id = fake.sent("chat.send")[0]["idempotencyKey"]
        assert fake.sent("chat.abort") == [{"sessionKey": LOCAL, "runId": run_id}]
        await agent.abort()  # etkin iş yokken sessizce hiçbir şey yapmaz
        assert len(fake.sent("chat.abort")) == 1
        await gw.close()


async def test_exec_approval_is_surfaced_and_resolved(tmp_path):
    async with FakeGateway() as fake:
        fake.scenario = lambda run, key: [
            {"event": "exec.approval.requested", "payload": {"id": "onay-1", "request": {"command": "python bot.py", "runId": run, "sessionKey": key}}},
            chat(run, "final"),
        ]
        gw, agent = make(fake, folder=str(tmp_path))
        events = [e async for e in agent.run("çalıştır")]
        assert [(e.kind, e.call_id, e.text) for e in events] == [("approval", "onay-1", "python bot.py")]
        await agent.resolve("onay-1", True)
        await agent.resolve("onay-2", False)
        assert fake.sent("exec.approval.resolve") == [{"id": "onay-1", "decision": "allow-once"}, {"id": "onay-2", "decision": "deny"}]
        await gw.close()


async def test_unknown_helper_model_fails_only_helper_runs(tmp_path):
    async with FakeGateway() as fake:
        fake.errors["sessions.patch"] = 'Unknown provider "nvidia"'
        gw, agent = make(fake, folder=str(tmp_path))
        assert await collect(agent, "yerel iş") == [("text", "Tamam.")]
        with pytest.raises(CoreUnavailable, match="yardımcı"):
            await collect(agent, "x", helper=True)
        assert fake.sent("chat.send")[-1]["sessionKey"] == LOCAL  # yardımcıya hiç mesaj gitmedi
        await gw.close()


async def test_helper_falls_back_to_next_model_when_first_is_silent(tmp_path):
    async with FakeGateway() as fake:
        fake.hold = asyncio.Event()
        sends = []

        def scenario(run, key):
            sends.append(run)
            if len(sends) == 1:  # ilk model: yalnızca "hazırlanıyor" der, sonra susar
                return [chat(run, "status", phase="starting_model"), "HOLD"]
            return [delta(run, "İkinci model yaptı."), chat(run, "final")]

        fake.scenario = scenario
        gw, agent = make(fake, folder=str(tmp_path), helper_models=["nv/yavas/model-a", "nv/hizli/model-b"], first_timeout=0.3)
        events = [(e.kind, e.text) async for e in agent.run("bot yaz", helper=True)]
        assert events == [("note", "model-a cevap vermiyor, sıradaki deneniyor"), ("text", "İkinci model yaptı.")]
        key = fake.sent("chat.send")[0]["sessionKey"]
        assert fake.sent("sessions.patch") == [{"key": key, "model": "nv/yavas/model-a"}, {"key": key, "model": "nv/hizli/model-b"}]
        assert fake.sent("chat.abort") == [{"sessionKey": key, "runId": sends[0]}]
        fake.hold.set()
        await gw.close()


async def test_helper_model_error_before_any_output_tries_next(tmp_path):
    async with FakeGateway() as fake:
        sends = []

        def scenario(run, key):
            sends.append(run)
            if len(sends) == 1:
                return [chat(run, "error", errorMessage="503 Overloaded")]
            return [delta(run, "Tamamdır."), chat(run, "final")]

        fake.scenario = scenario
        gw, agent = make(fake, folder=str(tmp_path), helper_models=["nv/a/dolu", "nv/b/bos"])
        events = [(e.kind, e.text) async for e in agent.run("x", helper=True)]
        assert events == [("note", "dolu hata verdi, sıradaki deneniyor"), ("text", "Tamamdır.")]
        await gw.close()


async def test_all_helper_models_silent_raises(tmp_path):
    async with FakeGateway() as fake:
        fake.hold = asyncio.Event()
        fake.scenario = lambda run, key: ["HOLD"]
        gw, agent = make(fake, folder=str(tmp_path), helper_models=["nv/a/bir", "nv/b/iki"], first_timeout=0.2)
        with pytest.raises(CoreUnavailable, match="yardımcı"):
            await collect(agent, "x", helper=True)
        assert len(fake.sent("chat.abort")) == 2
        fake.hold.set()
        await gw.close()


async def test_helper_failure_after_work_started_is_not_retried(tmp_path):
    async with FakeGateway() as fake:
        fake.scenario = lambda run, key: [tool_ev(run, "start", "write", "c1", args={"path": "a.txt"}), chat(run, "error", errorMessage="koptu")]
        gw, agent = make(fake, folder=str(tmp_path), helper_models=["nv/a/bir", "nv/b/iki"])
        with pytest.raises(CoreUnavailable, match="koptu"):
            await collect(agent, "x", helper=True)
        assert len(fake.sent("chat.send")) == 1  # yarım işi ikinci model baştan yapmasın
        await gw.close()


async def test_no_helper_model_configured(tmp_path):
    async with FakeGateway() as fake:
        gw, agent = make(fake, folder=str(tmp_path), helper_models=[])
        with pytest.raises(CoreUnavailable, match="yardımcı"):
            await collect(agent, "x", helper=True)
        assert fake.sent("sessions.patch") == []
        await gw.close()


async def test_gateway_down_raises_core_unavailable(tmp_path):
    gw = Gateway("ws://127.0.0.1:9", TOKEN)
    agent = GatewayAgent(gw, folder=str(tmp_path), helper_models=[])
    with pytest.raises(CoreUnavailable):
        await collect(agent, "x")
    assert await agent.ping() is False


async def test_reconnects_after_connection_drop(tmp_path):
    async with FakeGateway() as fake:
        gw, agent = make(fake, folder=str(tmp_path))
        assert await agent.ping() is True
        await collect(agent, "bir")
        await fake.ws.close()
        await asyncio.sleep(0.1)
        assert await collect(agent, "iki") == [("text", "Tamam.")]
        assert fake.connections == 2 and len(fake.sent("sessions.create")) == 2  # yeniden hazırlandı
        await gw.close()


async def test_connection_drop_mid_run_raises(tmp_path):
    async with FakeGateway() as fake:
        fake.hold = asyncio.Event()
        fake.scenario = lambda run, key: [delta(run, "Başladım."), "HOLD"]
        gw, agent = make(fake, folder=str(tmp_path))
        task = asyncio.create_task(collect(agent, "x"))
        await asyncio.sleep(0.2)
        await fake.ws.close()
        with pytest.raises(CoreUnavailable):
            await task
        fake.hold.set()
        await gw.close()


async def test_silent_run_times_out(tmp_path):
    async with FakeGateway() as fake:
        fake.hold = asyncio.Event()
        fake.scenario = lambda run, key: ["HOLD"]
        gw, agent = make(fake, folder=str(tmp_path), idle_timeout=0.3)
        with pytest.raises(CoreUnavailable, match="zaman"):
            await collect(agent, "x")
        fake.hold.set()
        await gw.close()


def test_build_message_local_and_helper():
    local = build_message("config yaz", ["not bir", "not iki"], helper=False)
    assert local.splitlines()[:2] == ["[not bir]", "[not iki]"]
    assert "yanlış duyul" in local and "araç" in local and local.endswith("config yaz")
    helper = build_message("bot yaz", [], helper=True)
    assert helper.endswith("bot yaz") and "rapor" in helper


async def test_working_helper_model_is_tried_first_next_time(tmp_path):
    async with FakeGateway() as fake:
        fake.hold = asyncio.Event()
        sends = []

        def scenario(run, key):
            sends.append(run)
            if len(sends) == 1:
                return ["HOLD"]
            return [delta(run, "Tamam."), chat(run, "final")]

        fake.scenario = scenario
        gw, agent = make(fake, folder=str(tmp_path), helper_models=["nv/a/suskun", "nv/b/calisan", "nv/c/ucuncu"], first_timeout=0.2)
        await collect(agent, "bir", helper=True)
        await collect(agent, "iki", helper=True)
        models = [p["model"] for p in fake.sent("sessions.patch")]
        assert models == ["nv/a/suskun", "nv/b/calisan", "nv/b/calisan"]
        fake.hold.set()
        await gw.close()


async def test_working_helper_model_is_remembered_across_restarts(tmp_path):
    memo = tmp_path / "son_yardimci.txt"
    async with FakeGateway() as fake:
        fake.hold = asyncio.Event()
        sends = []

        def scenario(run, key):
            sends.append(run)
            return ["HOLD"] if len(sends) == 1 else [delta(run, "Tamam."), chat(run, "final")]

        fake.scenario = scenario
        models = ["nv/a/suskun", "nv/b/calisan"]
        gw, agent = make(fake, folder=str(tmp_path), helper_models=models, first_timeout=0.2, memo_path=memo)
        await collect(agent, "bir", helper=True)
        assert memo.read_text(encoding="utf-8") == "nv/b/calisan"
        await gw.close()
        gw2 = Gateway(fake.url, TOKEN)  # ULTRON yeniden başlatıldı
        agent2 = GatewayAgent(gw2, folder=str(tmp_path), helper_models=models, memo_path=memo)
        await collect(agent2, "iki", helper=True)
        assert fake.sent("sessions.patch")[-1]["model"] == "nv/b/calisan" and len(fake.sent("sessions.patch")) == 3
        fake.hold.set()
        await gw2.close()


def test_stale_memo_is_ignored(tmp_path):
    memo = tmp_path / "son.txt"
    memo.write_text("artik/listede/yok", encoding="utf-8")
    agent = GatewayAgent(Gateway("ws://127.0.0.1:9", TOKEN), folder=str(tmp_path), helper_models=["a/b/c"], memo_path=memo)
    assert agent._helper_models == ["a/b/c"]


def test_local_session_is_fresh_per_start(tmp_path):
    gw = Gateway("ws://127.0.0.1:9", TOKEN)
    a = GatewayAgent(gw, folder=str(tmp_path), helper_models=[], session_tag="20261215-170000")
    b = GatewayAgent(gw, folder=str(tmp_path), helper_models=[])
    assert a.local_key == f"{LOCAL_KEY}-20261215-170000"
    assert b.local_key.startswith(LOCAL_KEY + "-") and b.local_key != LOCAL_KEY


def test_helper_prompt_tells_it_to_trust_disk_not_memory():
    assert "disk" in build_message("x", [], helper=True)


def test_prompts_say_folders_need_no_command():
    for helper in (False, True):
        assert "mkdir" in build_message("x", [], helper=helper)


async def test_folder_note_is_sent_with_every_task(tmp_path):
    (tmp_path / "BinanceBot").mkdir()
    async with FakeGateway() as fake:
        gw, agent = make(fake, folder=str(tmp_path))
        await collect(agent, "BinanceBot projesinde çalışalım")
        await collect(agent, "x", helper=True)
        for sent in fake.sent("chat.send"):
            assert "BinanceBot" in sent["message"] and "gunluk/" in sent["message"]
        await gw.close()



async def test_run_in_named_session_and_abort_only_that_one(tmp_path):
    async with FakeGateway() as fake:
        fake.hold = asyncio.Event()
        fake.scenario = lambda run, key: [delta(run, "Başladım."), "HOLD", chat(run, "final")]
        gw, agent = make(fake, folder=str(tmp_path))
        bg = asyncio.create_task(collect(agent, "arka iş", key="agent:main:ultron-arka-1"))
        await asyncio.sleep(0.2)
        fg = asyncio.create_task(collect(agent, "ön iş"))
        await asyncio.sleep(0.2)
        sends = fake.sent("chat.send")
        assert [s["sessionKey"] for s in sends] == ["agent:main:ultron-arka-1", LOCAL]
        assert {"key": "agent:main:ultron-arka-1", "cwd": str(tmp_path), "permissionMode": "guarded"} in fake.sent("sessions.create")
        await agent.abort(key="agent:main:ultron-arka-1")
        await agent.abort()  # ön plan
        assert fake.sent("chat.abort") == [
            {"sessionKey": "agent:main:ultron-arka-1", "runId": sends[0]["idempotencyKey"]},
            {"sessionKey": LOCAL, "runId": sends[1]["idempotencyKey"]},
        ]
        fake.hold.set()
        await asyncio.gather(bg, fg)
        await collect(agent, "ikinci arka", key="agent:main:ultron-arka-1")
        assert [c["key"] for c in fake.sent("sessions.create")].count("agent:main:ultron-arka-1") == 1
        await gw.close()



async def test_plain_helper_run_sends_text_without_work_prompt(tmp_path):
    async with FakeGateway() as fake:
        gw, agent = make(fake, folder=str(tmp_path), helper_models=["nv/a/bir", "nv/b/iki"])
        await collect(agent, "Şu alıntıları özetle.", helper=True, plain=True)
        msg = fake.sent("chat.send")[-1]["message"]
        assert msg == "Şu alıntıları özetle."
        assert agent.helper_models == ["nv/a/bir", "nv/b/iki"]
        await gw.close()



async def test_plugin_approval_is_surfaced_and_resolved_with_its_own_method(tmp_path):
    async with FakeGateway() as fake:
        fake.scenario = lambda run, key: [
            {"event": "plugin.approval.requested", "payload": {"id": "plugin:abc", "request": {
                "description": 'Tarayıcıda yaz: "lofi"', "runId": run, "sessionKey": key, "toolName": "browser"}}},
            chat(run, "final"),
        ]
        gw, agent = make(fake, folder=str(tmp_path))
        events = [e async for e in agent.run("yaz")]
        assert [(e.kind, e.call_id, e.text, e.tool) for e in events] == [("approval", "plugin:abc", 'Tarayıcıda yaz: "lofi"', "plugin")]
        await agent.resolve("plugin:abc", True)
        assert fake.sent("plugin.approval.resolve") == [{"id": "plugin:abc", "decision": "allow-once"}]
        assert fake.sent("exec.approval.resolve") == []
        assert "approvals" in fake.sent("connect")[0]["caps"]
        await gw.close()



async def test_dispatch_wrapper_tool_events_are_skipped(tmp_path):
    async with FakeGateway() as fake:
        fake.scenario = lambda run, key: [
            tool_ev(run, "start", "dispatch_action", "w1", args={"id": "browser", "args": {"action": "open"}}),
            tool_ev(run, "start", "browser", "b1", args={"action": "open"}),
            tool_ev(run, "result", "browser", "b1", isError=False),
            tool_ev(run, "result", "dispatch_action", "w1", isError=False),
            chat(run, "final"),
        ]
        gw, agent = make(fake, folder=str(tmp_path))
        assert await collect(agent, "aç") == [("tool_start", "browser"), ("tool_end", "browser")]
        await gw.close()
