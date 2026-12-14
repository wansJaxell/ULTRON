"""Edge TTS + ffmpeg robotik efekt -> wav (24 kHz mono PCM16)."""
import asyncio

import edge_tts

from voice.efekt import SAMPLE_RATE, build_filter


class TTSUnavailable(Exception):
    pass


async def _edge_mp3(text: str, settings: dict) -> bytes:
    com = edge_tts.Communicate(text, settings["voice"], rate=settings.get("rate", "+0%"))
    chunks = []
    try:
        async for item in com.stream():
            if item["type"] == "audio":
                chunks.append(item["data"])
    except Exception as e:  # ağ, servis, kimlik hataları
        raise TTSUnavailable(str(e)) from e
    if not chunks:
        raise TTSUnavailable("edge-tts ses döndürmedi")
    return b"".join(chunks)


async def apply_fx(audio: bytes, settings: dict | None) -> bytes:
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0"]
    if settings is not None:
        f = build_filter(settings)
        if f:
            args += ["-af", f]
    args += ["-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "wav", "pipe:1"]
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate(audio)
    if proc.returncode != 0:
        raise TTSUnavailable(f"ffmpeg: {err.decode(errors='replace')[:300]}")
    return out


async def synthesize(text: str, settings: dict, fx: bool = True) -> bytes:
    mp3 = await _edge_mp3(text, settings)
    return await apply_fx(mp3, settings if fx else None)
