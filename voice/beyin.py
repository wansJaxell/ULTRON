"""OpenClaw gateway adresi ve erişim anahtarı (yalnızca sunucuda; tarayıcıya asla gitmez)."""
import json
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_PATH = Path.home() / ".openclaw" / "openclaw.json"


class CoreUnavailable(Exception):
    """Ajan çalıştırılamadı: gateway kapalı, model yok ya da iş hatayla bitti."""


@dataclass(frozen=True)
class GatewayInfo:
    base_url: str
    token: str = field(repr=False)

    @property
    def ws_url(self) -> str:
        return "ws" + self.base_url[len("http"):]

    def __repr__(self) -> str:
        return f"GatewayInfo(base_url={self.base_url!r}, token='***')"

    __str__ = __repr__


def load_gateway(path: Path = CONFIG_PATH) -> GatewayInfo:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    gw = cfg.get("gateway", {})
    port = gw.get("port", 18789)
    token = gw.get("auth", {}).get("token", "")
    return GatewayInfo(f"http://127.0.0.1:{port}", token)
