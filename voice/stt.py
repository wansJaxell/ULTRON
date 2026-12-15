"""Türkçe yazıya çevirme (faster-whisper).

Tercih: ekran kartında large-v3-turbo (ölçüm: uzaktan konuşmada kelime hatası %38 -> %10, ~0,3 sn,
1,1 GB VRAM; yerel dil modelinin hızını değiştirmiyor). Ekran kartı yoksa ya da doluysa CPU'da small.
"""
import logging
import os
import re
import site
from pathlib import Path
from typing import Callable

import numpy as np

log = logging.getLogger("ultron.kulak")

MIN_SAMPLES = 16000 // 4  # 250 ms altı ses çevrilmez
GPU_MODEL = ("large-v3-turbo", "cuda", "int8_float16")
CPU_MODEL = ("small", "cpu", "int8")
VOCAB_PATH = Path(__file__).with_name("sozluk.txt")

# Whisper'ın sessizlikte/gürültüde uydurduğu bilinen kalıplar (video altyazılarından öğrenilmiş).
_HALLUCINATIONS = (
    "altyazı m.k",
    "altyazı mk",
    "izlediğiniz için teşekkür",
    "abone olmayı unutmayın",
    "bir sonraki videoda görüşmek üzere",
)


def is_noise(avg_logprob: float, no_speech_prob: float) -> bool:
    """Parça konuşma değil mi? Model emin değilse ya da 'konuşma yok' diyorsa at."""
    if avg_logprob < -1.3:
        return True
    return no_speech_prob > 0.6 and avg_logprob < -0.8


def is_hallucination(text: str) -> bool:
    t = text.replace("İ", "i").replace("I", "ı").lower()
    t = re.sub(r"\s+", " ", t)
    return any(h in t for h in _HALLUCINATIONS)


def load_vocabulary(path: Path = VOCAB_PATH) -> str:
    """Sözlük dosyası (satır başına bir terim, # yorum) -> tanıma ipucu dizesi."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    return ", ".join(s for s in (ln.strip() for ln in lines) if s and not s.startswith("#"))


def _add_gpu_dll_dirs() -> None:
    """pip ile kurulan cuBLAS/cuDNN DLL'lerini Windows'ta bulunur yap."""
    if os.name != "nt":
        return
    for sp in [*site.getsitepackages(), site.getusersitepackages()]:
        for sub in (("nvidia", "cublas", "bin"), ("nvidia", "cudnn", "bin")):
            d = os.path.join(sp, *sub)
            if os.path.isdir(d) and d not in os.environ.get("PATH", ""):
                os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
                os.add_dll_directory(d)


def _default_factory(size: str, device: str, compute_type: str):
    from faster_whisper import WhisperModel

    if device == "cuda":
        _add_gpu_dll_dirs()
    model = WhisperModel(size, device=device, compute_type=compute_type)
    if device == "cuda":  # DLL eksikse hata ilk çalıştırmada çıkar: şimdi dene
        list(model.transcribe(np.zeros(16000, dtype=np.float32), language="tr", beam_size=1)[0])
    return model


class Transcriber:
    def __init__(
        self,
        prefer_gpu: bool = True,
        vocabulary: str | None = None,
        model_factory: Callable | None = None,
    ) -> None:
        self._factory = model_factory or _default_factory
        self._vocab = load_vocabulary() if vocabulary is None else vocabulary
        self._model = None
        self.backend = "cpu"
        if prefer_gpu:
            try:
                self._model = self._factory(*GPU_MODEL)
                self.backend = "gpu"
            except Exception as e:  # sürücü yok, VRAM dolu, DLL eksik…
                log.warning("ekran kartında tanıma açılamadı, CPU'ya geçiliyor: %s", str(e)[:160])
        if self._model is None:
            self._model = self._factory(*CPU_MODEL)
        log.info("kulak: %s", "ekran kartı (large-v3-turbo)" if self.backend == "gpu" else "CPU (small)")

    def _run(self, audio: np.ndarray) -> str:
        segments, _ = self._model.transcribe(
            audio,
            language="tr",
            beam_size=5,
            hotwords=self._vocab or None,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        parts = []
        for s in segments:
            text = s.text.strip()
            if not text or is_noise(s.avg_logprob, s.no_speech_prob) or is_hallucination(text):
                continue
            parts.append(text)
        return " ".join(parts).strip()

    def transcribe(self, pcm16: bytes) -> str:
        samples = np.frombuffer(pcm16, dtype=np.int16)
        if samples.size < MIN_SAMPLES:
            return ""
        audio = samples.astype(np.float32) / 32768.0
        try:
            return self._run(audio)
        except Exception as e:
            if self.backend != "gpu":
                raise
            # Çalışırken ekran kartı doldu (ör. video üretimi başladı): CPU modeline kalıcı geç.
            log.warning("ekran kartında tanıma hatası, CPU'ya geçiliyor: %s", str(e)[:160])
            self._model = self._factory(*CPU_MODEL)
            self.backend = "cpu"
            return self._run(audio)
