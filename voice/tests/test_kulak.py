"""Kulak: model seçimi (GPU -> CPU yedeği), sözlük, gürültü ve uydurma eleme."""
from types import SimpleNamespace

import numpy as np

from voice import stt

PCM = (np.ones(16000, dtype=np.int16) * 500).tobytes()


def seg(text, logprob=-0.2, no_speech=0.05):
    return SimpleNamespace(text=text, avg_logprob=logprob, no_speech_prob=no_speech)


class FakeModel:
    def __init__(self, segments=None, fail=False):
        self.segments = segments or [seg(" Merhaba Patron.")]
        self.fail = fail
        self.calls = []

    def transcribe(self, audio, **kw):
        self.calls.append(kw)
        if self.fail:
            raise RuntimeError("CUDA out of memory")
        return iter(self.segments), None


def factory(models, log):
    def make(size, device, compute_type):
        log.append((size, device, compute_type))
        m = models[device]
        if isinstance(m, Exception):
            raise m
        return m

    return make


def test_prefers_gpu_large_model():
    log = []
    t = stt.Transcriber(model_factory=factory({"cuda": FakeModel(), "cpu": FakeModel()}, log))
    assert log == [("large-v3-turbo", "cuda", "int8_float16")]
    assert t.backend == "gpu"
    assert t.transcribe(PCM) == "Merhaba Patron."


def test_falls_back_to_cpu_when_gpu_unavailable():
    log = []
    t = stt.Transcriber(model_factory=factory({"cuda": RuntimeError("no cuda"), "cpu": FakeModel()}, log))
    assert log[-1] == ("small", "cpu", "int8")
    assert t.backend == "cpu"


def test_prefer_gpu_false_skips_gpu():
    log = []
    stt.Transcriber(prefer_gpu=False, model_factory=factory({"cpu": FakeModel()}, log))
    assert log == [("small", "cpu", "int8")]


def test_runtime_gpu_failure_switches_to_cpu_and_retries():
    log = []
    cpu = FakeModel([seg(" Yedek duydu.")])
    t = stt.Transcriber(model_factory=factory({"cuda": FakeModel(fail=True), "cpu": cpu}, log))
    assert t.transcribe(PCM) == "Yedek duydu."
    assert t.backend == "cpu"
    assert t.transcribe(PCM) == "Yedek duydu."
    assert len(cpu.calls) == 2


def test_uses_beam_and_vocabulary():
    gpu = FakeModel()
    t = stt.Transcriber(vocabulary="ULTRON, Binance", model_factory=factory({"cuda": gpu}, []))
    t.transcribe(PCM)
    kw = gpu.calls[0]
    assert kw["language"] == "tr" and kw["beam_size"] == 5
    assert kw["hotwords"] == "ULTRON, Binance"
    assert kw["condition_on_previous_text"] is False


def test_noise_segments_dropped():
    gpu = FakeModel([seg(" Nuh!", logprob=-1.6, no_speech=0.2), seg(" Projeye devam et."), seg(" ah", logprob=-0.9, no_speech=0.8)])
    t = stt.Transcriber(model_factory=factory({"cuda": gpu}, []))
    assert t.transcribe(PCM) == "Projeye devam et."


def test_known_hallucinations_dropped():
    for junk in ("Altyazı M.K.", "İzlediğiniz için teşekkür ederim.", "Abone olmayı unutmayın!"):
        gpu = FakeModel([seg(" " + junk)])
        t = stt.Transcriber(model_factory=factory({"cuda": gpu}, []))
        assert t.transcribe(PCM) == "", junk


def test_is_noise_thresholds():
    assert not stt.is_noise(-0.3, 0.1)
    assert stt.is_noise(-1.5, 0.1)  # model kendinden emin değil
    assert stt.is_noise(-0.9, 0.8)  # büyük olasılıkla konuşma yok
    assert not stt.is_noise(-0.4, 0.8)  # emin ama sessizlik sinyali yüksek: konuşma say


def test_load_vocabulary(tmp_path):
    p = tmp_path / "sozluk.txt"
    p.write_text("# proje kelimeleri\nULTRON\n\nBinance  \nWebSocket\n", encoding="utf-8")
    assert stt.load_vocabulary(p) == "ULTRON, Binance, WebSocket"
    assert stt.load_vocabulary(tmp_path / "yok.txt") == ""
