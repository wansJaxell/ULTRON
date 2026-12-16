"""Çalışma klasörü düzeni: ULTRON'un kalıcı hafızası klasörlerdir.

- Her proje çalışma klasöründe kendi adını taşıyan bir alt klasördedir ve kalıcıdır.
- Belli bir projeye ait olmayan gündelik işler `gunluk/YYYY-AA-GG/` altına yazılır.
- Bir haftadan eski günlük klasörler ULTRON açılırken silinir.
"""
import logging
import re
import shutil
from datetime import date, timedelta
from pathlib import Path

log = logging.getLogger("ultron.klasor")

DAILY = "gunluk"
SYSTEM_DIRS = {DAILY, "kasa", "arastirmalar", "gorseller"}  # proje sayılmaz
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def projects(folder) -> list[str]:
    try:
        return sorted(p.name for p in Path(folder).iterdir() if p.is_dir() and p.name not in SYSTEM_DIRS and not p.name.startswith("."))
    except OSError:
        return []


def context_note(folder, today: date | None = None) -> str:
    """Her işle birlikte ajana giden kısa not: hangi projeler var, gündelik iş nereye yazılır."""
    today = today or date.today()
    names = projects(folder)
    listed = ", ".join(names[:40]) if names else "henüz proje yok"
    return (
        f"Çalışma klasöründeki projeler: {listed}. Patron bir projeyi adıyla anarsa (ad yanlış duyulmuş olabilir, "
        f"en yakın klasörü seç) o klasörde çalış ve önce içindeki dosyalara bak. Yeni proje isterse adını taşıyan "
        f"yeni bir klasör aç. Projeye ait olmayan gündelik işleri {DAILY}/{today.isoformat()} klasörüne yaz."
    )


def cleanup_daily(folder, today: date | None = None, keep_days: int = 7) -> list[str]:
    """`gunluk/` altında, adı tarih olan ve keep_days günden eski klasörleri sil. Başka hiçbir şeye dokunmaz."""
    today = today or date.today()
    limit = today - timedelta(days=keep_days)
    removed = []
    root = Path(folder) / DAILY
    try:
        entries = list(root.iterdir())
    except OSError:
        return removed
    for p in entries:
        if not p.is_dir() or not _DATE.match(p.name):
            continue
        try:
            day = date.fromisoformat(p.name)
        except ValueError:
            continue
        if day < limit:
            shutil.rmtree(p, ignore_errors=True)
            removed.append(p.name)
    if removed:
        log.info("eski günlük klasörler silindi: %s", ", ".join(sorted(removed)))
    return removed
