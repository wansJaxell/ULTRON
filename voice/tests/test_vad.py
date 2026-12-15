import numpy as np
import pytest

from voice.vad import FRAME_BYTES, Endpointer

LOUD = (np.full(512, 1000, dtype=np.int16)).tobytes()
MID = (np.full(512, 600, dtype=np.int16)).tobytes()
QUIET = (np.zeros(512, dtype=np.int16)).tobytes()


def prob(samples: np.ndarray) -> float:
    peak = float(np.abs(samples).max())
    if peak >= 1000:
        return 0.95
    if peak >= 600:
        return 0.6
    return 0.0


def run(ep, frames):
    events = []
    for f in frames:
        events += ep.feed(f)
    return events


def kinds(events):
    return [k for k, _ in events]


def test_frame_bytes():
    assert FRAME_BYTES == 1024


def test_utterance_after_silence():
    ep = Endpointer(prob)
    ev = run(ep, [LOUD] * 20 + [QUIET] * 22)
    assert kinds(ev) == ["speech_start", "utterance"]
    assert len(ev[1][1]) >= 20 * FRAME_BYTES


def test_no_utterance_before_700ms_silence():
    ep = Endpointer(prob)
    ev = run(ep, [LOUD] * 20 + [QUIET] * 20)  # 640 ms
    assert kinds(ev) == ["speech_start"]


def test_short_blip_ignored():
    ep = Endpointer(prob)
    ev = run(ep, [LOUD] * 5 + [QUIET] * 30)
    assert ev == []


def test_speaking_raises_threshold():
    ep = Endpointer(prob)
    ep.set_speaking(True)
    assert run(ep, [MID] * 30 + [QUIET] * 30) == []


def test_barge_in_needs_400ms():
    ep = Endpointer(prob)
    ep.set_speaking(True)
    assert run(ep, [LOUD] * 10 + [QUIET] * 30) == []
    ev = run(ep, [LOUD] * 13)
    assert kinds(ev) == ["barge_in"]
    ev = run(ep, [LOUD] * 5 + [QUIET] * 22)
    assert kinds(ev) == ["utterance"]
    assert len(ev[0][1]) >= 18 * FRAME_BYTES


def test_deaf_window():
    ep = Endpointer(prob)
    ep.mark_playback_ended()
    assert run(ep, [LOUD] * 9) == []
    ev = run(ep, [LOUD] * 10 + [QUIET] * 22)
    assert kinds(ev) == ["speech_start", "utterance"]
    assert len(ev[1][1]) < 19 * FRAME_BYTES + 22 * FRAME_BYTES


def test_frame_size_validated():
    with pytest.raises(ValueError):
        Endpointer(prob).feed(b"\x00" * 1000)


# ---- Son inceleme düzeltmeleri ----


def test_state_reset_when_speaking_stops():
    ep = Endpointer(prob)
    ep.set_speaking(True)
    assert run(ep, [LOUD] * 10) == []  # baraj altında kalan yankı
    ep.set_speaking(False)
    assert run(ep, [LOUD] * 3 + [QUIET] * 22) == []


def test_state_reset_on_playback_end():
    ep = Endpointer(prob)
    ep.set_speaking(True)
    run(ep, [LOUD] * 10)
    ep.mark_playback_ended()
    run(ep, [QUIET] * 10)  # sağırlık penceresi
    assert run(ep, [LOUD] * 3 + [QUIET] * 22) == []

# ---- Kulak: ön kayıt (konuşmanın ilk hecesi kırpılmasın) ----


def test_preroll_keeps_audio_before_detection():
    ep = Endpointer(prob, pre_roll_ms=320)
    lead = [(np.full(512, 7 + i, dtype=np.int16)).tobytes() for i in range(12)]  # sessiz sayılan "h" sesi
    ev = run(ep, lead + [LOUD] * 20 + [QUIET] * 22)
    audio = ev[1][1]
    assert lead[-1] in audio and lead[-10] in audio  # son 320 ms içeride
    assert lead[0] not in audio  # daha eskisi değil
    assert audio.index(lead[-1]) < audio.index(LOUD)


def test_preroll_not_carried_across_playback_end():
    ep = Endpointer(prob, pre_roll_ms=320)
    marker = (np.full(512, 9, dtype=np.int16)).tobytes()
    run(ep, [marker] * 10)
    ep.mark_playback_ended()
    run(ep, [QUIET] * 10)  # sağırlık penceresi
    ev = run(ep, [QUIET] * 12 + [LOUD] * 20 + [QUIET] * 22)
    assert marker not in ev[1][1]
