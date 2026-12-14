import asyncio
import subprocess
import time

import numpy as np
import pytest

from voice.efekt import load_settings
from voice.stt import Transcriber
from voice.tts import synthesize


def to_pcm16k(wav: bytes) -> bytes:
    return subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
         "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
        input=wav, capture_output=True, check=True,
    ).stdout


@pytest.mark.slow
def test_transcribes_turkish():
    wav = asyncio.run(synthesize("Merhaba Patron, bugün hava çok güzel.", load_settings(), fx=False))
    pcm = to_pcm16k(wav)
    t = Transcriber()
    start = time.perf_counter()
    text = t.transcribe(pcm)
    took = time.perf_counter() - start
    print(f"\nSTT: {text!r} ({took:.2f}s)")
    assert "merhaba" in text.lower()


def test_empty_audio_returns_empty():
    t = Transcriber.__new__(Transcriber)  # model yüklemeden
    t._model = None
    assert t.transcribe(b"") == ""
    assert t.transcribe(np.zeros(100, dtype=np.int16).tobytes()) == ""
