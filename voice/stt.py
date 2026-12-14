"""CPU'da Türkçe yazıya çevirme (faster-whisper, int8). GPU'ya model yüklenmez."""
import numpy as np

MIN_SAMPLES = 16000 // 4  # 250 ms altı ses çevrilmez


class Transcriber:
    def __init__(self, model_size: str = "small") -> None:
        from faster_whisper import WhisperModel

        self._model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe(self, pcm16: bytes) -> str:
        samples = np.frombuffer(pcm16, dtype=np.int16)
        if samples.size < MIN_SAMPLES:
            return ""
        audio = samples.astype(np.float32) / 32768.0
        segments, _ = self._model.transcribe(
            audio, language="tr", beam_size=1, vad_filter=False, condition_on_previous_text=False
        )
        return " ".join(s.text.strip() for s in segments).strip()
