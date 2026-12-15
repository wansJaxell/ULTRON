"""Konuşma uç nokta tespiti (Silero VAD, CPU) + hoparlör yankısına karşı kurallar."""
import math
from collections import deque
from typing import Callable

import numpy as np

SAMPLE_RATE = 16000
FRAME_SAMPLES = 512
FRAME_BYTES = FRAME_SAMPLES * 2
FRAME_MS = FRAME_SAMPLES * 1000 / SAMPLE_RATE  # 32 ms

VadEvent = tuple[str, bytes | None]


def _silero_prob_fn() -> Callable[[np.ndarray], float]:
    import torch
    from silero_vad import load_silero_vad

    torch.set_num_threads(1)
    model = load_silero_vad()

    def prob(samples: np.ndarray) -> float:
        x = torch.from_numpy(samples.astype(np.float32) / 32768.0)
        with torch.no_grad():
            return float(model(x, SAMPLE_RATE).item())

    return prob


def _frames(ms: float) -> int:
    return math.ceil(ms / FRAME_MS)


class Endpointer:
    def __init__(
        self,
        prob_fn: Callable[[np.ndarray], float] | None = None,
        *,
        threshold: float = 0.5,
        speaking_threshold: float = 0.8,
        silence_ms: float = 700,
        min_speech_ms: float = 250,
        barge_min_ms: float = 400,
        deaf_ms: float = 300,
        pre_roll_ms: float = 320,
    ) -> None:
        self._prob = prob_fn or _silero_prob_fn()
        self.threshold = threshold
        self.speaking_threshold = speaking_threshold
        self._silence_frames = _frames(silence_ms)
        self._min_frames = _frames(min_speech_ms)
        self._barge_frames = _frames(barge_min_ms)
        self._deaf_total = _frames(deaf_ms)
        self._pre_roll_ms = pre_roll_ms
        # Ön kayıt: algılama eşiği aşılmadan önceki ses ("h", "s" gibi yumuşak başlangıçlar) kırpılmasın.
        self._pre: deque[bytes] = deque(maxlen=_frames(pre_roll_ms) + max(self._min_frames, self._barge_frames))
        self._speaking = False
        self._deaf_left = 0
        self._reset()

    def _reset(self) -> None:
        self._in_speech = False
        self._buf: list[bytes] = []
        self._pre.clear()
        self._voiced_run = 0
        self._silent_run = 0

    def set_speaking(self, on: bool) -> None:
        if on != self._speaking and not self._in_speech:
            self._reset()  # eşik altında biriken yankı yeni moda taşınmasın
        self._speaking = on

    def mark_playback_ended(self) -> None:
        self._deaf_left = self._deaf_total
        if not self._in_speech:
            self._reset()

    def feed(self, frame: bytes) -> list[VadEvent]:
        if len(frame) != FRAME_BYTES:
            raise ValueError(f"çerçeve {FRAME_BYTES} bayt olmalı, {len(frame)} geldi")
        if self._deaf_left > 0:
            self._deaf_left -= 1
            return []
        samples = np.frombuffer(frame, dtype=np.int16)
        thr = self.speaking_threshold if self._speaking else self.threshold
        voiced = self._prob(samples) >= thr

        if self._in_speech:
            self._buf.append(frame)
            self._silent_run = 0 if voiced else self._silent_run + 1
            if self._silent_run >= self._silence_frames:
                audio = b"".join(self._buf)
                self._reset()
                return [("utterance", audio)]
            return []

        self._pre.append(frame)
        if not voiced:
            self._voiced_run = 0
            return []
        self._voiced_run += 1
        needed = self._barge_frames if self._speaking else self._min_frames
        if self._voiced_run >= needed:
            self._in_speech = True
            self._silent_run = 0
            keep = _frames(self._pre_roll_ms) + self._voiced_run
            self._buf = list(self._pre)[-keep:]
            self._pre.clear()
            return [("barge_in" if self._speaking else "speech_start", None)]
        return []
