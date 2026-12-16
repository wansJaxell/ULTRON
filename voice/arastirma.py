"""Derin araştırma: OpenClaw `deep-research` eklentisini doğrudan (modele bırakmadan) yürütür.

Eklentinin kendi gateway yöntemleri kullanılır (`deep-research.view.v1.list/start/read/cancel`).
Raporu yardımcı (bulut) model yazar; rapor çalışma klasörüne kaydedilir, Patron'a kısa özet okunur.
"""
import asyncio
import contextlib
import re
import unicodedata
import uuid
from datetime import date
from pathlib import Path
from typing import AsyncIterator, Callable

from voice.ajan import AgentEvent
from voice.beyin import CoreUnavailable

BUDGET = {"modelCalls": 12, "searches": 8, "fetches": 16, "parallelism": 2, "durationMs": 300000}
TERMINAL = {"completed", "partial", "failed", "cancelled"}
SUMMARY_FINDINGS = 3
SOURCE_CHARS = 1500  # özet için kaynak başına alıntı
PROMPT_CHARS = 12000
SYNTH_PROMPT = (
    "Aşağıda bir araştırma sorusu ve internetten toplanmış kaynak alıntıları var. Yalnızca bu alıntılara "
    "dayanarak Türkçe, en fazla 4 kısa cümlelik bir özet yaz. Her cümlenin sonuna kaynağını [S1] biçiminde ekle. "
    "Alıntılarda olmayan hiçbir bilgi ekleme; kaynaklar çelişiyorsa bunu söyle. Markdown kullanma.\n\n"
)
_MARKER = re.compile(r"\\?<\\?<\\?<.*?\\?>\\?>\\?>\s*(?:Source:[^-]*---\s*)?", re.S)


def strip_markers(text: str) -> str:
    """Eklentinin "güvenilmeyen içerik" işaretlerini rapordan temizle."""
    return re.sub(r"[ \t]+", " ", _MARKER.sub("", text)).strip()


def _slug(text: str, words: int = 4) -> str:
    t = unicodedata.normalize("NFKD", text.replace("ı", "i").replace("İ", "i").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"[^a-z0-9\s]", "", t)
    return "-".join(t.split()[:words]) or "arastirma"


def _spoken(text: str) -> str:
    """Kaynak işaretlerini ([S1], [S2, S3]) seslendirilecek metinden çıkar; raporda kalırlar."""
    return re.sub(r"\s*\[S\d+(?:\s*[,;]\s*S\d+)*\]", "", text).strip()


def report_path(folder: str, question: str, today: date) -> Path:
    return Path(folder) / "arastirmalar" / f"{today.isoformat()}-{_slug(question)}.md"


def _finding_text(f) -> str:
    if isinstance(f, str):
        return f
    if isinstance(f, dict):
        for k in ("text", "claim", "statement", "summary", "finding"):
            if isinstance(f.get(k), str) and f[k].strip():
                return f[k]
    return ""


def speech_summary(job: dict, n: int = SUMMARY_FINDINGS) -> list[str]:
    texts = [strip_markers(_finding_text(f)) for f in job.get("findings") or []]
    return [t for t in texts if t][:n]


class Researcher:
    def __init__(
        self,
        gw,
        *,
        folder: str,
        models: Callable[[], list[str]],
        poll_s: float = 8.0,
        max_s: float = 900.0,
        today: Callable[[], date] = date.today,
        synthesize: Callable[[str], AsyncIterator[AgentEvent]] | None = None,
        on_report: Callable[[Path], None] | None = None,
    ) -> None:
        self._gw = gw
        self._folder = folder
        self._models = models
        self._poll = poll_s
        self._max = max_s
        self._today = today
        self._synthesize = synthesize
        self._on_report = on_report  # ör. raporu not kasasına derle

    async def run(self, question: str, *, key: str) -> AsyncIterator[AgentEvent]:
        await self._gw.call("sessions.create", {"key": key, "cwd": self._folder, "permissionMode": "guarded"})
        call_id = f"dr-{uuid.uuid4().hex[:6]}"
        yield AgentEvent("tool_start", call_id=call_id, tool="deep_research", args={"query": question})
        job = None
        models = self._models() or [None]
        for model in models:
            job = await self._one(question, key, model)
            if job.get("state") != "failed" or (job.get("counts") or {}).get("modelCalls"):
                break
            if model is not None:
                yield AgentEvent("note", text=f"{model.rsplit('/', 1)[-1]} araştırmayı yapamadı, sıradaki deneniyor")
        state = (job or {}).get("state")
        yield AgentEvent("tool_end", call_id=call_id, tool="deep_research", ok=state in ("completed", "partial"))
        if state not in ("completed", "partial"):
            raise CoreUnavailable(f"araştırma tamamlanamadı ({state})")
        path = report_path(self._folder, question, self._today())
        write_id = f"{call_id}-w"
        yield AgentEvent("tool_start", call_id=write_id, tool="write", args={"path": str(path)})
        report = strip_markers(str(job.get("report") or ""))
        findings = speech_summary(job)
        digest = ""
        if not findings and job.get("sources") and self._synthesize is not None:
            # Eklenti bulgu çıkaramadı ama kaynakları topladı: alıntıları yardımcıya özetlet.
            digest = await self._digest(question, job["sources"])
            if digest:
                report += f"\n\n## ULTRON özeti (kaynak alıntılarından)\n\n{digest}\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report, encoding="utf-8")
        yield AgentEvent("tool_end", call_id=write_id, tool="write")
        if self._on_report is not None:
            with contextlib.suppress(Exception):
                self._on_report(path)
        if findings:
            yield AgentEvent("text", text=_spoken(" ".join(f.rstrip(".") + "." for f in findings)))
        elif digest:
            yield AgentEvent("text", text=_spoken(digest))
        else:
            gap = strip_markers(str((job.get("gaps") or ["kaynaklar yetersizdi"])[0]))
            yield AgentEvent("text", text=f"Ama kaynaklı bir bulgu çıkmadı. Rapordaki not: {gap}")
        yield AgentEvent("text", text=" Rapor araştırmalar klasöründe.")

    async def _digest(self, question: str, sources: list) -> str:
        parts = [SYNTH_PROMPT, f"Soru: {question}\n"]
        for i, s in enumerate(sources):
            sid = s.get("id") or f"S{i + 1}"
            title = strip_markers(str(s.get("title") or ""))
            excerpt = strip_markers(str(s.get("excerpt") or ""))[:SOURCE_CHARS]
            block = f"\n[{sid}] {title} — {s.get('url', '')}\n{excerpt}\n"
            if sum(map(len, parts)) + len(block) > PROMPT_CHARS:
                break
            parts.append(block)
        said = []
        try:
            async for ev in self._synthesize("".join(parts)):
                if ev.kind == "text":
                    said.append(ev.text)
        except Exception:
            return ""
        return " ".join("".join(said).split())

    async def _one(self, question: str, key: str, model: str | None) -> dict:
        listing = await self._gw.call("deep-research.view.v1.list", {"sessionKey": key})
        request = {"question": question, "engine": "portable", "budget": dict(BUDGET)}
        if model:
            request["model"] = model
        started = await self._gw.call("deep-research.view.v1.start", {
            "sessionKey": key, "incarnation": listing["incarnation"], "request": request,
            "idempotencyKey": f"ultron-dr-{uuid.uuid4().hex[:10]}",
        })
        job_id = started["job"]["jobId"]
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._max
        try:
            while True:
                job = (await self._gw.call("deep-research.view.v1.read", {"sessionKey": key, "jobId": job_id}))["job"]
                if job.get("state") in TERMINAL or loop.time() > deadline:
                    return job
                await asyncio.sleep(self._poll)
        except asyncio.CancelledError:
            with contextlib.suppress(Exception):
                await self._gw.call("deep-research.view.v1.cancel", {"sessionKey": key, "jobId": job_id,
                                                                      "incarnation": listing["incarnation"]})
            raise
