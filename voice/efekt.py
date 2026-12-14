"""Robotik ULTRON ses zinciri: ses_ayari.json -> ffmpeg -af filtre dizesi."""
import json
from pathlib import Path

DEFAULT_PATH = Path(__file__).with_name("ses_ayari.json")
SAMPLE_RATE = 24000


def load_settings(path: Path = DEFAULT_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_filter(s: dict) -> str:
    parts = []
    factor = 2 ** (s.get("pitch_semitones", 0) / 12)
    if factor != 1:
        parts.append(
            f"asetrate={SAMPLE_RATE}*{factor:.4f},aresample={SAMPLE_RATE},atempo={1 / factor:.4f}"
        )
    mix = s.get("ring_mix", 0)
    if mix:
        hz = s.get("ring_hz", 40)
        parts.append(f"aeval=exprs='val(0)*(1-{mix}+{mix}*sin(2*PI*{hz}*t))'")
    fl = s.get("flanger")
    if fl:
        parts.append(f"flanger=delay={fl['delay']}:depth={fl['depth']}:speed={fl['speed']}")
    ec = s.get("echo")
    if ec:
        parts.append(f"aecho={ec['in_gain']}:{ec['out_gain']}:{ec['delay_ms']}:{ec['decay']}")
    bass = s.get("bass_gain_db", 0)
    if bass:
        parts.append(f"bass=g={bass}")
    if s.get("compress"):
        parts.append("acompressor=threshold=0.1:ratio=4")
    return ",".join(parts)
