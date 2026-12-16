"""Arka plan işleri: her biri kendi OpenClaw oturumunda sürer; bitince oturuma haber verilir."""
import asyncio
import contextlib
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Awaitable, Callable

log = logging.getLogger("ultron.arka")

KEY_PREFIX = "agent:main:ultron-arka-"


@dataclass
class Job:
    id: str
    name: str
    key: str
    since: float = field(default_factory=time.time)
    task: asyncio.Task | None = None
    report: list[str] = field(default_factory=list)
    tool_calls: int = 0
    stopped: bool = False


def _lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


class Jobs:
    def __init__(
        self,
        agent,
        *,
        on_event: Callable[[Job, object], Awaitable[None]],
        on_done: Callable[[Job, str, bool], Awaitable[None]],
        limit: int = 2,
    ) -> None:
        self._agent = agent
        self._on_event = on_event
        self._on_done = on_done
        self._limit = limit
        self._running: list[Job] = []

    def list(self) -> list[Job]:
        return list(self._running)

    def start(self, text: str, name: str, notes=(), runner=None) -> Job | None:
        """runner(text, key=...) verilirse iş ajan yerine onunla yürür (ör. derin araştırma)."""
        if len(self._running) >= self._limit:
            return None
        job_id = uuid.uuid4().hex[:8]
        job = Job(id=job_id, name=name, key=f"{KEY_PREFIX}{job_id}")
        self._running.append(job)
        job.task = asyncio.create_task(self._run(job, text, list(notes), runner))
        return job

    def find(self, name: str) -> Job | None:
        name = _lower(name)
        if len(name) < 3:
            return None
        stem = name[:4]
        for job in self._running:
            if any(w.startswith(stem) or name.startswith(w[:4]) for w in _lower(job.name).split() if len(w) >= 3):
                return job
        return None

    async def stop(self, job: Job) -> None:
        job.stopped = True
        if job in self._running:
            self._running.remove(job)
        if job.task and not job.task.done():
            job.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await job.task
        with contextlib.suppress(Exception):
            await self._agent.abort(key=job.key)

    async def stop_all(self) -> None:
        for job in self.list():
            await self.stop(job)

    async def _run(self, job: Job, text: str, notes: list, runner=None) -> None:
        ok = True
        source = runner(text, key=job.key) if runner else self._agent.run(text, notes=notes, key=job.key)
        try:
            async for ev in source:
                if ev.kind == "text":
                    job.report.append(ev.text)
                elif ev.kind == "tool_start":
                    job.tool_calls += 1
                await self._on_event(job, ev)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # çekirdek yok, model hatası…
            log.warning("arka plan işi '%s' başarısız: %s", job.name, e)
            ok = False
        if job.stopped:
            return
        if job in self._running:
            self._running.remove(job)
        await self._on_done(job, "".join(job.report), ok)
