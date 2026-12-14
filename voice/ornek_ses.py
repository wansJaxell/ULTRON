"""Ses deneme: python voice/ornek_ses.py "metin" [--ham]"""
import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from voice.efekt import load_settings  # noqa: E402
from voice.tts import synthesize  # noqa: E402

OUT = Path(__file__).with_name("ornekler")


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("metin")
    p.add_argument("--ham", action="store_true", help="efektsiz sürümü de yaz")
    p.add_argument("--etiket", default="")
    a = p.parse_args()
    OUT.mkdir(exist_ok=True)
    s = load_settings()
    stamp = time.strftime("%H%M%S")
    tag = f"_{a.etiket}" if a.etiket else ""
    robot = OUT / f"ornek_{stamp}{tag}.wav"
    robot.write_bytes(await synthesize(a.metin, s))
    print(robot)
    if a.ham:
        ham = OUT / f"ornek_{stamp}{tag}_ham.wav"
        ham.write_bytes(await synthesize(a.metin, s, fx=False))
        print(ham)


if __name__ == "__main__":
    asyncio.run(main())
