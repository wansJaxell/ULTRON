"""Uçtan uca deneme (mikrofonsuz): verilen sözleri seslendirip sunucuya mikrofon gibi yollar,
gelen mesajları zaman çizelgesiyle basar. Her söz, ULTRON önceki turu bitirip dinlemeye geçince yollanır.

    python -m voice.e2e_deneme "Ultron, saat kaç? Hadi."
    python -m voice.e2e_deneme "Ultron, botu çalıştır. Hadi." "Evet." --port 8766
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

QUIET = ("telemetry", "info", "status", "metrics")


def to_pcm16k(wav: bytes) -> bytes:
    return subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
         "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
        input=wav, capture_output=True, check=True,
    ).stdout


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("sozler", nargs="+", help="sırayla söylenecek sözler")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--zaman-asimi", type=float, default=240, help="her tur için saniye")
    a = p.parse_args()

    settings = load_settings()
    clips = []
    for soz in a.sozler:
        pcm = to_pcm16k(await synthesize(soz, settings, fx=False))
        clips.append(pcm + b"\x00" * (-len(pcm) % FRAME_BYTES))
    silence = b"\x00" * FRAME_BYTES

    async with websockets.connect(f"ws://127.0.0.1:{a.port}/ws", max_size=None) as ws:
        await ws.send(json.dumps({"type": "hello"}))
        t0 = time.perf_counter()
        stamp = lambda: f"{time.perf_counter() - t0:6.2f}s"  # noqa: E731
        speech: asyncio.Queue = asyncio.Queue()
        turn_done = asyncio.Event()
        mark = {"spoke_at": None, "first_audio": None, "got_audio": False, "asked": False, "question": False}

        async def microphone():
            while True:
                try:
                    pcm = speech.get_nowait()
                except asyncio.QueueEmpty:
                    await ws.send(silence)
                    await asyncio.sleep(0.032)
                    continue
                for i in range(0, len(pcm), FRAME_BYTES):
                    await ws.send(pcm[i:i + FRAME_BYTES])
                    await asyncio.sleep(0.032)
                mark["spoke_at"] = time.perf_counter()
                print(f"{stamp()}  >> söz bitti")

        async def receive():
            async for raw in ws:
                m = json.loads(raw)
                t = m["type"]
                if t in QUIET:
                    continue
                if t == "audio":
                    if mark["first_audio"] is None and mark["spoke_at"]:
                        mark["first_audio"] = time.perf_counter() - mark["spoke_at"]
                    mark["got_audio"] = True
                    mark["question"] = mark["asked"]  # soru bipinden sonra gelen ses: sorunun kendisi
                    print(f"{stamp()}  ULTRON: {m['text']}")
                    await asyncio.sleep(0.2)
                    await ws.send(json.dumps({"type": "playback", "event": "ended", "id": m["id"]}))
                elif t == "state":
                    print(f"{stamp()}  durum: {m['state']}")
                    # Tur bitti: ULTRON konuşup dinlemeye geçti, ya da sorusunu sorup cevap bekliyor.
                    if (m["state"] in ("listening", "sleep") and mark["got_audio"]) or (m["state"] == "asking" and mark["question"]):
                        turn_done.set()
                elif t == "cue":
                    mark["asked"] = mark["asked"] or m["name"] == "ask"
                    print(f"{stamp()}  bip: {m['name']}")
                elif t == "activity":
                    who = " [YARDIMCI]" if m["who"] == "YARDIMCI" else ""
                    print(f"{stamp()}  etkinlik{who}: {m['label']} {m['target']}")
                elif t == "work":
                    print(f"{stamp()}  iş: {json.dumps({k: v for k, v in m.items() if k != 'type'}, ensure_ascii=False)}")
                else:
                    rest = {k: v for k, v in m.items() if k != "type"}
                    print(f"{stamp()}  {t}: {json.dumps(rest, ensure_ascii=False)}")

        tasks = [asyncio.create_task(microphone()), asyncio.create_task(receive())]
        try:
            for soz, pcm in zip(a.sozler, clips):
                turn_done.clear()
                mark.update(spoke_at=None, first_audio=None, got_audio=False, asked=False, question=False)
                print(f"{stamp()}  PATRON: {soz}")
                await speech.put(pcm)
                await asyncio.wait_for(turn_done.wait(), a.zaman_asimi)
                if mark["first_audio"] is not None:
                    print(f"{stamp()}  -- söz bitişi -> ilk ses: {mark['first_audio']:.1f} sn")
                await asyncio.sleep(1.0)
        finally:
            for task in tasks:
                task.cancel()


if __name__ == "__main__":
    asyncio.run(main())
