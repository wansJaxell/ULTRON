import asyncio
import json

import pytest
from aiohttp import web

from voice.beyin import CoreUnavailable, GatewayInfo, load_gateway, ping, stream_reply


def sse(*events):
    body = "".join(f"data: {e}\n\n" for e in events)
    return body.encode()


def delta(text):
    return json.dumps({"choices": [{"delta": {"content": text}}]})


@pytest.fixture
async def fake(aiohttp_unused_port_factory=None):
    received = {}
    behavior = {"status": 200, "body": sse(delta("Mer"), delta("haba."), "[DONE]")}

    async def chat(request):
        received["headers"] = dict(request.headers)
        received["json"] = await request.json()
        resp = web.Response(
            status=behavior["status"], body=behavior["body"], content_type="text/event-stream"
        )
        return resp

    async def models(request):
        return web.json_response({"data": [{"id": "openclaw/default"}]})

    app = web.Application()
    app.router.add_post("/v1/chat/completions", chat)
    app.router.add_get("/v1/models", models)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    yield GatewayInfo(f"http://127.0.0.1:{port}", "tkn"), received, behavior
    await runner.cleanup()


async def collect(gw, text, **kw):
    return [d async for d in stream_reply(gw, text, **kw)]


async def test_stream_deltas(fake):
    gw, _, _ = fake
    assert await collect(gw, "selam") == ["Mer", "haba."]


async def test_request_shape(fake):
    gw, rec, _ = fake
    await collect(gw, "selam")
    h = {k.lower(): v for k, v in rec["headers"].items()}
    assert h["authorization"] == "Bearer tkn"
    assert h["x-openclaw-message-channel"] == "voice"
    body = rec["json"]
    assert body["model"] == "openclaw/default"
    assert body["user"] == "ultron-voice"
    assert body["stream"] is True
    assert body["messages"][-1]["role"] == "user"
    assert body["messages"][-1]["content"].endswith("selam")


async def test_interrupted_note(fake):
    gw, rec, _ = fake
    await collect(gw, "devam", interrupted_after="Sistemler çevrimiçi.")
    content = rec["json"]["messages"][-1]["content"]
    assert content.startswith(
        "[Patron seni şu cümleden sonra kesti: 'Sistemler çevrimiçi.'. Sonrasını duymadı.]\n"
    )


async def test_voice_prefix(fake):
    gw, rec, _ = fake
    await collect(gw, "selam")
    assert (
        "[Sesli sohbet: cevabın seslendirilecek, SOUL.md'deki sesli yanıt kurallarını uygula.]"
        in rec["json"]["messages"][-1]["content"]
    )


async def test_http_401_raises(fake):
    gw, _, beh = fake
    beh["status"] = 401
    beh["body"] = b'{"error":{"message":"nope"}}'
    with pytest.raises(CoreUnavailable):
        await collect(gw, "selam")


async def test_sse_error_raises(fake):
    gw, _, beh = fake
    beh["body"] = sse(delta("Ya"), json.dumps({"error": {"message": "billing"}}), "[DONE]")
    with pytest.raises(CoreUnavailable):
        await collect(gw, "selam")


async def test_connection_refused_raises():
    gw = GatewayInfo("http://127.0.0.1:9", "tkn")
    with pytest.raises(CoreUnavailable):
        await collect(gw, "selam")


async def test_ping(fake):
    gw, _, _ = fake
    assert await ping(gw) is True
    assert await ping(GatewayInfo("http://127.0.0.1:9", "x")) is False


def test_token_not_in_repr():
    assert "tkn" not in repr(GatewayInfo("u", "tkn"))
    assert "tkn" not in str(GatewayInfo("u", "tkn"))


def test_load_gateway(tmp_path):
    p = tmp_path / "openclaw.json"
    p.write_text(json.dumps({"gateway": {"port": 18789, "auth": {"token": "abc"}}}))
    gw = load_gateway(p)
    assert gw.base_url == "http://127.0.0.1:18789"
    assert gw.token == "abc"

# ---- Son inceleme düzeltmeleri ----


async def test_hanging_gateway_times_out():
    async def hang(request):
        await asyncio.sleep(2)
        return web.Response()

    app = web.Application()
    app.router.add_post("/v1/chat/completions", hang)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    try:
        with pytest.raises(CoreUnavailable):
            await collect(GatewayInfo(f"http://127.0.0.1:{port}", "t"), "selam", timeout_s=0.5)
    finally:
        await runner.cleanup()
