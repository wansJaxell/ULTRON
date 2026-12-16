"""Not kasası: Patron'un "şunu not al" dediği notları kod yazar (model uydurmasın).

Notlar çalışma klasöründeki Obsidian uyumlu kasaya düşer: kasa/gelen/<tarih>-<saat>.md
OpenClaw'ın memory-wiki eklentisi kasayı derler; ULTRON "kasada X ne var" sorularında wiki_search kullanır.
"""
from datetime import datetime
from pathlib import Path

INBOX = ("kasa", "gelen")


def note(folder: str, text: str, now: datetime | None = None) -> Path:
    now = now or datetime.now()
    inbox = Path(folder).joinpath(*INBOX)
    inbox.mkdir(parents=True, exist_ok=True)
    stem = now.strftime("%Y-%m-%d-%H%M%S")
    path = inbox / f"{stem}.md"
    n = 2
    while path.exists():
        path = inbox / f"{stem}-{n}.md"
        n += 1
    body = (
        f"---\ntur: not\ntarih: {now.strftime('%Y-%m-%d %H:%M')}\nkaynak: ULTRON sesli\n---\n\n"
        f"# Not — {now.strftime('%d.%m.%Y %H:%M')}\n\n{text.strip()}\n"
    )
    path.write_text(body, encoding="utf-8")
    return path


# --- arama: "kasada X ne var" sorularında kodun bulduğu notlar modele verilir -------------
import re  # noqa: E402
import unicodedata  # noqa: E402

SKIP_FILES = {"index.md", "inbox.md", "wiki.md", "agents.md"}
SKIP_DIRS = {"reports", "_views", "_attachments", ".obsidian"}
STOP = {"ne", "var", "hakkında", "ile", "ilgili", "olacak", "mi", "mı", "bir", "bu", "şu", "ve", "de", "da",
        "kasada", "notlarda", "yazmıştık", "neydi", "nedir", "the"}
SNIPPET = 300


def _words(text: str) -> list[str]:
    t = unicodedata.normalize("NFKD", text.replace("İ", "i").replace("I", "ı").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9ıçğöşü]+", t)


def search(folder: str, query: str, limit: int = 5) -> list[tuple[str, str]]:
    """Kasadaki notlarda basit kelime araması: (dosya yolu, kısa alıntı) en iyiler önce."""
    keys = [w for w in _words(query) if w not in STOP and len(w) >= 3]
    if not keys:
        return []
    root = Path(folder) / "kasa"
    scored = []
    for path in root.rglob("*.md") if root.exists() else []:
        if path.name.lower() in SKIP_FILES or any(part in SKIP_DIRS for part in path.relative_to(root).parts[:-1]):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        words = _words(text)
        # Türkçe ek farkları için kök eşleşmesi: ilk 5 harf
        hits = sum(1 for k in keys if any(w.startswith(k[:5]) for w in words))
        if hits:
            body = re.sub(r"^---.*?---\s*", "", text, flags=re.S)
            body = re.sub(r"^#.*$", "", body, flags=re.M)
            scored.append((hits, path.stat().st_mtime, str(path), " ".join(body.split())[:SNIPPET]))
    scored.sort(key=lambda s: (-s[0], -s[1]))
    best = scored[0][0] if scored else 0
    return [(p, snip) for hits, _, p, snip in scored if hits == best][:limit]
