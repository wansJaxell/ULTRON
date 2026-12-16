"""ComfyUI ile görsel: GPU sırası, İngilizce istem, iş akışı gönderme, dosya kaydı."""
import asyncio
import json
from datetime import datetime
from pathlib import Path

import pytest

from voice.beyin import CoreUnavailable
from voice.gorsel import ImageMaker

WF = Path(__file__).resolve().parents[1] / "comfy" / "flux_schnell_api.json"
NOW = datetime(2026, 12, 16, 14, 5, 9)


class FakeComfy:
    def __init__(self, up=True, fail=False, output_dir=None):
        self.up = up
        self.fail = fail
        self.posted = []
        self.output_dir = output_dir
        self.polls = 0

    async def get(self, path):
        if path == "/system_stats":
            if not self.up:
                raise OSError("bağlanamadı")
            return {"system": {}}
        if path.startswith("/history/"):
            self.polls += 1
            if self.polls < 2:
                return {}
            pid = path.rsplit("/", 1)[-1]
            if self.fail:
                return {pid: {"status": {"status_str": "error", "messages": [["execution_error", {"exception_message": "OOM"}]]}, "outputs": {}}}
            (self.output_dir / "ultron_00007_.png").write_bytes(b"PNG")
            return {pid: {"status": {"status_str": "success"}, "outputs": {"9": {"images": [{"filename": "ultron_00007_.png", "subfolder": "", "type": "output"}]}}}}
        raise AssertionError(path)

    async def post(self, path, body):
        if path == "/free":
            self.freed = body
            return {}
        assert path == "/prompt"
        self.posted.append(body)
        return {"prompt_id": "p1"}


def make(tmp_path, comfy=None, video=lambda: False, started=None, **kw):
    out = tmp_path / "comfy_out"
    out.mkdir(exist_ok=True)
    comfy = comfy or FakeComfy(output_dir=out)
    comfy.output_dir = comfy.output_dir or out
    calls = {"unload": 0, "translate": [], "start": 0}

    async def translate(text):
        calls["translate"].append(text)
        return "a red robot in a dark room"

    async def unload():
        calls["unload"] += 1

    def start():
        calls["start"] += 1
        comfy.up = True

    maker = ImageMaker(comfy, workflow_path=str(WF), folder=str(tmp_path / "isler"), comfy_output=str(out),
                       translate=translate, unload_llm=unload, video_busy=video, start_comfy=start,
                       poll_s=0.001, wait_s=0.001, now=lambda: NOW, **kw)
    return maker, comfy, calls


async def collect(maker, text="karanlık odada kırmızı bir robot çiz"):
    return [e async for e in maker.run(text, key="agent:main:ultron-arka-x")]


async def test_generates_with_english_prompt_after_unloading_llm(tmp_path):
    maker, comfy, calls = make(tmp_path)
    events = await collect(maker)
    assert calls["translate"] == ["karanlık odada kırmızı bir robot çiz"] and calls["unload"] == 1
    wf = comfy.posted[0]["prompt"]
    assert wf["4"]["inputs"]["text"] == "a red robot in a dark room"
    assert isinstance(wf["7"]["inputs"]["seed"], int) and wf["1"]["inputs"]["unet_name"].endswith(".gguf")
    saved = tmp_path / "isler" / "gorseller" / "2026-12-16" / "140509-karanlik-odada-kirmizi.png"
    assert saved.read_bytes() == b"PNG"
    kinds = [(e.kind, e.tool) for e in events if e.kind != "text"]
    assert kinds == [("tool_start", "image_generate"), ("tool_end", "image_generate"), ("tool_start", "write"), ("tool_end", "write")]
    assert "görsel" in "".join(e.text for e in events if e.kind == "text").lower()


async def test_waits_while_video_job_runs(tmp_path):
    state = {"n": 0}

    def video():
        state["n"] += 1
        return state["n"] < 3

    maker, comfy, calls = make(tmp_path, video=video)
    events = await collect(maker)
    notes = [e.text for e in events if e.kind == "note"]
    assert len(notes) == 1 and "video" in notes[0].lower()
    assert comfy.posted  # video bitince üretildi


async def test_gives_up_if_video_never_finishes(tmp_path):
    maker, comfy, calls = make(tmp_path, video=lambda: True, max_wait_s=0.01)
    with pytest.raises(CoreUnavailable, match="video"):
        await collect(maker)
    assert comfy.posted == [] and calls["unload"] == 0  # GPU'ya hiç dokunulmadı


async def test_starts_comfy_when_closed(tmp_path):
    comfy = FakeComfy(up=False)
    maker, comfy, calls = make(tmp_path, comfy=comfy)
    await collect(maker)
    assert calls["start"] == 1 and comfy.posted


async def test_comfy_error_raises(tmp_path):
    maker, comfy, calls = make(tmp_path, comfy=FakeComfy(fail=True))
    with pytest.raises(CoreUnavailable, match="OOM"):
        await collect(maker)


async def test_translation_failure_falls_back_to_original_text(tmp_path):
    maker, comfy, calls = make(tmp_path)

    async def broken(text):
        raise CoreUnavailable("yok")

    maker._translate = broken
    await collect(maker)
    assert comfy.posted[0]["prompt"]["4"]["inputs"]["text"] == "karanlık odada kırmızı bir robot çiz"


def test_workflow_file_is_valid():
    wf = json.loads(WF.read_text(encoding="utf-8"))
    assert wf["9"]["class_type"] == "SaveImage" and wf["4"]["class_type"] == "CLIPTextEncode"



async def test_comfy_dying_mid_generation_raises_clear_error(tmp_path):
    class Dying(FakeComfy):
        async def get(self, path):
            if path.startswith("/history/"):
                raise OSError("bağlantı reddedildi")
            return await super().get(path)

    maker, comfy, calls = make(tmp_path, comfy=Dying())
    with pytest.raises(CoreUnavailable, match="kapandı"):
        await collect(maker)



async def test_models_are_freed_after_generation(tmp_path):
    maker, comfy, calls = make(tmp_path)
    await collect(maker)
    assert comfy.freed == {"unload_models": True, "free_memory": True}
