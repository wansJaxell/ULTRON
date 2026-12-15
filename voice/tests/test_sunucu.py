from starlette.testclient import TestClient

from voice.sunucu import create_app

SECRET = "SECRET123"


class FakeSession:
    def __init__(self, send):
        self.send = send
        self.audio: list[bytes] = []
        self.msgs: list[dict] = []
        self.closed = False

    async def on_audio(self, frame):
        self.audio.append(frame)

    async def on_message(self, msg):
        self.msgs.append(msg)
        if msg.get("type") == "hello":
            await self.send({"type": "status", "core": True, "tts": True, "gpu_busy": False,
                             "debug_gw": "token-should-never-appear"})
        if msg.get("type") == "boom":
            raise RuntimeError("oturum hatası")
        if msg.get("type") == "leak":
            await self.send({"type": "caption", "text": f"anahtar {SECRET}"})

    async def close(self):
        self.closed = True


def make_client():
    sessions = []

    def factory(send):
        s = FakeSession(send)
        sessions.append(s)
        return s

    app = create_app(session_factory=factory, secrets=[SECRET])
    return TestClient(app), sessions


def test_index_served():
    client, _ = make_client()
    r = client.get("/")
    assert r.status_code == 200
    assert "U.L.T.R.O.N." in r.text
    assert SECRET not in r.text


def test_static_served():
    client, _ = make_client()
    assert client.get("/static/style.css").status_code == 200


def test_ws_routes_binary_and_json():
    client, sessions = make_client()
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(b"\x00" * 1024)
        ws.send_json({"type": "hello"})
        msg = ws.receive_json()
    s = sessions[0]
    assert s.audio == [b"\x00" * 1024]
    assert s.msgs == [{"type": "hello"}]
    assert msg["type"] == "status"
    assert s.closed


def test_no_token_leak():
    client, sessions = make_client()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "hello"})
        raw = ws.receive_text()
        assert SECRET not in raw


def test_secret_scrubbed_from_outgoing():
    client, _ = make_client()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "leak"})
        raw = ws.receive_text()
    assert SECRET not in raw
    assert "***" in raw


def test_bad_json_ignored():
    client, sessions = make_client()
    with client.websocket_connect("/ws") as ws:
        ws.send_text("{bozuk")
        ws.send_json({"type": "hello"})
        assert ws.receive_json()["type"] == "status"


# ---- Son inceleme düzeltmeleri ----


def test_foreign_origin_rejected():
    import pytest
    from starlette.websockets import WebSocketDisconnect

    client, _ = make_client()
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"origin": "https://kotu-site.example"}) as ws:
            ws.receive_text()


def test_own_origin_allowed():
    client, _ = make_client()
    with client.websocket_connect("/ws", headers={"origin": "http://127.0.0.1:8765"}) as ws:
        ws.send_json({"type": "hello"})
        assert ws.receive_json()["type"] == "status"


def test_session_error_does_not_drop_connection():
    client, sessions = make_client()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "boom"})
        ws.send_json({"type": "hello"})
        assert ws.receive_json()["type"] == "status"

# ---- Canlı HUD verisi ----


def test_info_and_telemetry_stream():
    async def fake_telemetry():
        return {"type": "telemetry", "cpu": 12, "note": SECRET}

    app = create_app(session_factory=FakeSession, secrets=[SECRET], telemetry_fn=fake_telemetry,
                     telemetry_interval=0.05, model="qwen3.5:9b")
    with TestClient(app).websocket_connect("/ws") as ws:
        assert ws.receive_json() == {"type": "info", "model": "qwen3.5:9b"}
        t1 = ws.receive_json()
        t2 = ws.receive_json()
        assert t1["type"] == t2["type"] == "telemetry"
        assert t1["cpu"] == 12 and SECRET not in t1["note"]


def test_telemetry_error_does_not_drop_connection():
    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("ölçüm hatası")
        return {"type": "telemetry", "cpu": 5}

    app = create_app(session_factory=FakeSession, telemetry_fn=flaky, telemetry_interval=0.05, model="m")
    with TestClient(app).websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "info"
        assert ws.receive_json() == {"type": "telemetry", "cpu": 5}
