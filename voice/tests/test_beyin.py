import json

from voice.beyin import GatewayInfo, load_gateway


def test_token_not_in_repr():
    assert "tkn" not in repr(GatewayInfo("u", "tkn"))
    assert "tkn" not in str(GatewayInfo("u", "tkn"))


def test_load_gateway(tmp_path):
    p = tmp_path / "openclaw.json"
    p.write_text(json.dumps({"gateway": {"port": 18789, "auth": {"token": "abc"}}}))
    gw = load_gateway(p)
    assert gw.base_url == "http://127.0.0.1:18789"
    assert gw.ws_url == "ws://127.0.0.1:18789"
    assert gw.token == "abc"
