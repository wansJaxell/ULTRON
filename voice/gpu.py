"""GPU meşguliyeti (nvidia-smi). Hata durumunda 'meşgul değil' sayılır."""
import asyncio


def parse_util(csv_line: str) -> int | None:
    try:
        return int(csv_line.strip().splitlines()[0].strip())
    except (ValueError, IndexError):
        return None


async def _query() -> str:
    proc = await asyncio.create_subprocess_exec(
        "nvidia-smi",
        "--query-gpu=utilization.gpu",
        "--format=csv,noheader,nounits",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    out, _ = await asyncio.wait_for(proc.communicate(), timeout=3)
    return out.decode(errors="replace")


async def is_busy(threshold: int = 70) -> bool:
    try:
        util = parse_util(await _query())
    except (OSError, asyncio.TimeoutError):
        return False
    return util is not None and util >= threshold
