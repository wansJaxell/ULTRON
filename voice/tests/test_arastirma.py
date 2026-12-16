"""Derin araştırma: eklentinin kendi yöntemleriyle iş başlatma, izleme, rapor dosyası ve sesli özet."""
from datetime import date

import pytest

from voice.arastirma import Researcher, report_path, speech_summary, strip_markers
from voice.beyin import CoreUnavailable

KEY = "agent:main:ultron-arka-abc"


class FakeGw:
    def __init__(self, jobs):
        self.jobs = list(jobs)  # her start için sırayla dönecek "read" durumları listesi
        self.calls = []
        self._reads = []

    async def call(self, method, params):
        self.calls.append((method, params))
        if method == "sessions.create":
            return {"ok": True}
        if method == "deep-research.view.v1.list":
            return {"incarnation": "inc-1", "jobs": []}
        if method == "deep-research.view.v1.start":
            self._reads = list(self.jobs.pop(0))
            return {"job": {"jobId": f"job-{len(self.calls)}", "state": "queued"}}
        if method == "deep-research.view.v1.read":
            return {"job": self._reads.pop(0) if len(self._reads) > 1 else self._reads[0]}
        if method == "deep-research.view.v1.cancel":
            return {"job": {"state": "cancelled"}}
        raise AssertionError(method)


DONE = {"state": "completed", "counts": {"modelCalls": 6}, "report": "# Başlık\n\n## Findings\n- Satışlar arttı [S1]\n",
        "findings": [{"text": "Satışlar 2026'da yüzde 40 arttı."}, {"text": "Togg pazar lideri oldu."}], "gaps": []}
RUNNING = {"state": "running", "phase": "gathering", "counts": {"modelCalls": 1}}


def make(tmp_path, jobs, models=("nv/a/bir", "nv/b/iki"), synthesize=None):
    gw = FakeGw(jobs)
    return gw, Researcher(gw, folder=str(tmp_path), models=lambda: list(models), poll_s=0.001,
                          today=lambda: date(2026, 12, 16), synthesize=synthesize)


async def collect(r, q="Türkiye'de elektrikli araç satışları"):
    return [e async for e in r.run(q, key=KEY)]


async def test_starts_with_helper_model_budget_and_writes_report(tmp_path):
    gw, r = make(tmp_path, [[RUNNING, DONE]])
    events = await collect(r)
    start = [p for m, p in gw.calls if m == "deep-research.view.v1.start"][0]
    assert start["sessionKey"] == KEY and start["incarnation"] == "inc-1"
    req = start["request"]
    assert req["model"] == "nv/a/bir" and req["engine"] == "portable"
    assert req["budget"] == {"modelCalls": 12, "searches": 8, "fetches": 16, "parallelism": 2, "durationMs": 300000}
    kinds = [(e.kind, e.tool) for e in events if e.kind != "text"]
    assert kinds == [("tool_start", "deep_research"), ("tool_end", "deep_research"), ("tool_start", "write"), ("tool_end", "write")]
    path = report_path(str(tmp_path), "Türkiye'de elektrikli araç satışları", date(2026, 12, 16))
    assert path.read_text(encoding="utf-8").startswith("# Başlık")
    said = "".join(e.text for e in events if e.kind == "text")
    assert "Satışlar 2026'da yüzde 40 arttı." in said and "Togg pazar lideri oldu." in said


async def test_failed_model_without_progress_tries_next(tmp_path):
    failed = {"state": "failed", "counts": {"modelCalls": 0}, "gaps": ["model yok"]}
    gw, r = make(tmp_path, [[failed], [DONE]])
    events = await collect(r)
    models = [p["request"]["model"] for m, p in gw.calls if m == "deep-research.view.v1.start"]
    assert models == ["nv/a/bir", "nv/b/iki"]
    assert any(e.kind == "note" and "bir" in e.text for e in events)


async def test_all_models_failing_raises(tmp_path):
    failed = {"state": "failed", "counts": {"modelCalls": 0}, "gaps": []}
    gw, r = make(tmp_path, [[failed], [failed]])
    with pytest.raises(CoreUnavailable):
        await collect(r)


async def test_partial_report_without_findings_says_so(tmp_path):
    partial = {"state": "partial", "counts": {"modelCalls": 3}, "report": "# Soru\n", "findings": [],
               "gaps": ["The model did not produce a complete response."]}
    gw, r = make(tmp_path, [[partial]])
    said = "".join(e.text for e in await collect(r) if e.kind == "text")
    assert "kaynaklı bir bulgu çıkmadı" in said


async def test_cancel_on_stop(tmp_path):
    import asyncio

    gw, r = make(tmp_path, [[RUNNING]])
    task = asyncio.create_task(collect(r))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert any(m == "deep-research.view.v1.cancel" for m, _ in gw.calls)


def test_strip_markers_and_summary():
    raw = '[S1] \\<\\<\\<EXTERNAL\\_UNTRUSTED\\_CONTENT id="5b"\\>\\>\\> Source: Web Fetch --- Başlık \\<\\<\\<END\\_EXTERNAL\\_UNTRUSTED\\_CONTENT id="5b"\\>\\>\\>'
    assert strip_markers(raw) == "[S1] Başlık"
    assert speech_summary({"findings": [{"text": "A bir."}, {"text": "B iki."}, {"text": "C üç."}, {"text": "D dört."}]}) == ["A bir.", "B iki.", "C üç."]


def test_report_path_slug(tmp_path):
    p = report_path(str(tmp_path), "Türkiye'de elektrikli araç satışları ne durumda?", date(2026, 12, 16))
    assert p.parent.name == "arastirmalar" and p.name == "2026-12-16-turkiyede-elektrikli-arac-satislari.md"



SOURCES = [{"id": "S1", "title": "Habertürk", "url": "https://h.example/1", "excerpt": "Togg dört aydır pazar lideri. " * 200},
           {"id": "S2", "title": "ODMD", "url": "https://o.example/2", "excerpt": "Ekimde 14.380 elektrikli otomobil satıldı."}]


async def test_no_findings_but_sources_are_summarized_by_helper(tmp_path):
    from voice.ajan import AgentEvent

    prompts = []

    async def synth(prompt):
        prompts.append(prompt)
        yield AgentEvent("text", text="Togg dört aydır pazar lideri [S1]. Ekimde 14.380 elektrikli otomobil satıldı [S2].")

    partial = {"state": "partial", "counts": {"modelCalls": 2}, "report": "# Soru\n", "findings": [],
               "gaps": ["The model did not produce a complete response."], "sources": SOURCES}
    gw, r = make(tmp_path, [[partial]], synthesize=synth)
    said = "".join(e.text for e in await collect(r) if e.kind == "text")
    assert "Togg dört aydır pazar lideri." in said and "kaynaklı bir bulgu çıkmadı" not in said
    assert "[S1]" not in said  # kaynak işaretleri sesli okunmaz
    p = prompts[0]
    assert "Türkiye'de elektrikli araç satışları" in p and "[S1]" in p and "[S2]" in p and "https://o.example/2" in p
    assert len(p) < 14000  # alıntılar kırpılır
    report = report_path(str(tmp_path), "Türkiye'de elektrikli araç satışları", date(2026, 12, 16)).read_text(encoding="utf-8")
    assert "## ULTRON özeti" in report and "Ekimde 14.380" in report and "[S2]" in report  # raporda kalır


async def test_failed_summary_falls_back_to_gap_message(tmp_path):
    async def synth(prompt):
        raise CoreUnavailable("yardımcı yok")
        yield  # pragma: no cover

    partial = {"state": "partial", "counts": {"modelCalls": 2}, "report": "# Soru\n", "findings": [], "gaps": ["x"], "sources": SOURCES}
    gw, r = make(tmp_path, [[partial]], synthesize=synth)
    said = "".join(e.text for e in await collect(r) if e.kind == "text")
    assert "kaynaklı bir bulgu çıkmadı" in said



async def test_report_is_handed_to_the_vault(tmp_path):
    seen = []
    gw = FakeGw([[DONE]])
    r = Researcher(gw, folder=str(tmp_path), models=lambda: ["nv/a/bir"], poll_s=0.001,
                   today=lambda: date(2026, 12, 16), on_report=seen.append)
    await collect(r)
    assert seen == [report_path(str(tmp_path), "Türkiye'de elektrikli araç satışları", date(2026, 12, 16))]
