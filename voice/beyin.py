"""OpenClaw gateway istemcisi: /v1/chat/completions akışı (SSE)."""
import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator

import aiohttp

CONFIG_PATH = Path.home() / ".openclaw" / "openclaw.json"
VOICE_PREFIX = (
    "[Sesli sohbet: cevabın seslendirilecek, SOUL.md'deki sesli yanıt kurallarını uygula.]"
)


class CoreUnavailable(Exception):
    pass


@dataclass(frozen=True)
class GatewayInfo:
    base_url: str
    token: str = field(repr=False)

    def __repr__(self) -> str:
        return f"GatewayInfo(base_url={self.base_url!r}, token='***')"

    __str__ = __repr__


def load_gateway(path: Path = CONFIG_PATH) -> GatewayInfo:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    gw = cfg.get("gateway", {})
    port = gw.get("port", 18789)
    token = gw.get("auth", {}).get("token", "")
    return GatewayInfo(f"http://127.0.0.1:{port}", token)


def _headers(gw: GatewayInfo) -> dict:
    return {
        "Authorization": f"Bearer {gw.token}",
        "x-openclaw-message-channel": "voice",
        "Content-Type": "application/json",
    }


def build_user_content(text: str, interrupted_after: str | None) -> str:
    note = ""
    if interrupted_after:
        note = (
            f"[Patron seni şu cümleden sonra kesti: '{interrupted_after}'. "
            "Sonrasını duymadı.]\n"
        )
    return f"{note}{VOICE_PREFIX}\n{text}"


async def stream_reply(
    gw: GatewayInfo,
    text: str,
    interrupted_after: str | None = None,
    timeout_s: float = 120,
) -> AsyncIterator[str]:
    body = {
        "model": "openclaw/default",
        "user": "ultron-voice",
        "stream": True,
        "messages": [{"role": "user", "content": build_user_content(text, interrupted_after)}],
    }
    # Toplam süre değil "sessizlik" süresi: uzun cevap kesilmesin, donmuş çekirdek yakalansın.
    timeout = aiohttp.ClientTimeout(total=None, sock_connect=5, sock_read=timeout_s)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.post(
                f"{gw.base_url}/v1/chat/completions", json=body, headers=_headers(gw)
            ) as r:
                if r.status != 200:
                    raise CoreUnavailable(f"HTTP {r.status}")
                async for raw in r.content:
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        return
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if "error" in obj:
                        raise CoreUnavailable(str(obj["error"].get("message", "hata"))[:200])
                    for ch in obj.get("choices", []):
                        piece = (ch.get("delta") or {}).get("content")
                        if piece:
                            yield piece
    except (aiohttp.ClientError, asyncio.TimeoutError, TimeoutError) as e:
        raise CoreUnavailable(type(e).__name__) from e


async def ping(gw: GatewayInfo) -> bool:
    try:
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.get(f"{gw.base_url}/v1/models", headers=_headers(gw)) as r:
                return r.status == 200
    except (aiohttp.ClientError, asyncio.TimeoutError, TimeoutError):
        return False
