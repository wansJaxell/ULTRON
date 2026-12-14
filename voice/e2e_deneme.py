"""Uçtan uca deneme (mikrofonsuz): sorulan cümleyi seslendirip sunucuya mikrofon gibi yollar,
gelen mesajları zaman çizelgesiyle basar.

    python -m voice.e2e_deneme "Kendini bir cümleyle tanıt."
"""
import argparse
import asyncio
import json
import subprocess
import time

import websockets

from voice.efekt import load_settings
from voice.tts import synthesize
from voice.vad import FRAME_BYTES

URL = "ws://127.0.0.1:8765/ws"


def to_pcm16k(wav: bytes) -> bytes:
    return subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
         "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
        input=wav, capture_output=True, check=True,
    ).stdout


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("soru")
    p.add_argument("--zaman-asimi", type=float, default=180)
    a = p.parse_args()

    pcm = to_pcm16k(await synthesize(a.soru, load_settings(), fx=False))
    pcm += b"\x00" * (len(pcm) % FRAME_BYTES and FRAME_BYTES - len(pcm) % FRAME_BYTES)
    silence = b"\x00" * FRAME_BYTES

    async with websockets.connect(URL, max_size=None) as ws:
        await ws.send(json.dumps({"type": "hello"}))
        t0 = time.perf_counter()
        stamp = lambda: f"{time.perf_counter() - t0:6.2f}s"  # noqa: E731

        async def sender():
            for i in range(0, len(pcm), FRAME_BYTES):
                await ws.send(pcm[i:i + FRAME_BYTES])
                await asyncio.sleep(0.032)
            print(f"{stamp()}  >> konuşma bitti, sessizlik gönderiliyor")
            sender.end = time.perf_counter()
            while True:
                await ws.send(silence)
                await asyncio.sleep(0.032)

        sender.end = None
        task = asyncio.create_task(sender())
        first_audio = None

        async def receive():
            nonlocal first_audio
            got_audio = False
            async for raw in ws:
                m = json.loads(raw)
                t = m["type"]
                if t == "audio":
                    if first_audio is None:
                        first_audio = time.perf_counter()
                    got_audio = True
                    print(f"{stamp()}  ULTRON[{m['id']}]: {m['text']}")
                    await asyncio.sleep(0.2)
                    await ws.send(json.dumps({"type": "playback", "event": "ended", "id": m["id"]}))
                elif t == "state":
                    print(f"{stamp()}  durum: {m['state']}")
                    if m["state"] == "listening" and got_audio:
                        return
                else:
                    rest = {k: v for k, v in m.items() if k != "type"}
                    print(f"{stamp()}  {t}: {json.dumps(rest, ensure_ascii=False)}")

        try:
            await asyncio.wait_for(receive(), a.zaman_asimi)
        finally:
            task.cancel()
    if first_audio and sender.end:
        print(f"\nKonuşma bitişi -> ilk ses: {first_audio - sender.end:.2f} s (700 ms sessizlik bekleme dahil)")


if __name__ == "__main__":
    asyncio.run(main())
