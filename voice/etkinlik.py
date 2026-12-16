"""Etkinlik penceresi satırları: ajan araç çağrılarını kısa, okunur Türkçe satırlara çevirir."""
import re
from urllib.parse import urlparse

MAX_TARGET = 64

_KIND = {
    "write": "write", "edit": "edit", "apply_patch": "edit", "read": "read", "ls": "list", "list": "list", "glob": "list",
    "exec": "exec", "process": "exec", "web_search": "search", "web_fetch": "fetch", "browser": "fetch", "deep_research": "research",
}
_LABEL = {  # tür -> (sürerken, bitince)
    "write": ("yazıyor", "yazdı"),
    "edit": ("düzenliyor", "düzenledi"),
    "read": ("okuyor", "okudu"),
    "list": ("listeliyor", "listeledi"),
    "research": ("araştırıyor", "araştırdı"),
    "exec": ("çalıştırıyor", "çalıştırdı"),
    "search": ("arıyor", "aradı"),
    "fetch": ("açıyor", "açtı"),
}


def _first(args: dict, *keys: str) -> str:
    for k in keys:
        v = args.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _short_path(path: str) -> str:
    sep = "\\" if "\\" in path else "/"
    parts = [p for p in re.split(r"[\\/]", path) if p]
    return sep.join(parts[-2:])


def _clip(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_TARGET else text[: MAX_TARGET - 1] + "…"


def describe(tool: str, args: dict) -> tuple[str, str]:
    """(tür, hedef): hedef dosya adı, komut, arama sözü ya da site adıdır."""
    args = args if isinstance(args, dict) else {}
    if tool == "dispatch_action" and isinstance(args.get("id"), str):  # OpenClaw'ın araç sarmalayıcısı
        return describe(args["id"], args.get("args") if isinstance(args.get("args"), dict) else {})
    kind = _KIND.get(tool, "other")
    if kind in ("write", "edit", "read"):
        return kind, _clip(_short_path(_first(args, "path", "file_path", "filePath", "file")))
    if kind == "exec":
        return kind, _clip(_first(args, "command", "cmd"))
    if kind in ("search", "research"):
        return kind, _clip(_first(args, "query", "q", "question"))
    if kind == "list":
        return kind, _clip(_short_path(_first(args, "path", "dir", "directory", "pattern"))) or "çalışma klasörü"
    if kind == "fetch":
        url = _first(args, "url", "targetUrl")
        return kind, _clip(urlparse(url).netloc or url)
    hint = next((v.strip() for v in args.values() if isinstance(v, str) and v.strip()), "")
    return kind, _clip(f"{tool}: {hint}") if hint else tool


def folder_of(tool: str, args: dict) -> str:
    """Yazılan/düzenlenen dosyanın klasörü (panel başlığındaki KLASÖR satırı için)."""
    if _KIND.get(tool) not in ("write", "edit") or not isinstance(args, dict):
        return ""
    path = _first(args, "path", "file_path", "filePath", "file")
    parts = [p for p in re.split(r"[\\/]", path) if p]
    return "…\\" + "\\".join(parts[-3:-1]) if len(parts) >= 2 else ""


def entry(call_id: str, tool: str, args: dict, *, phase: str, who: str, now: str, ok: bool = True) -> dict:
    kind, target = describe(tool, args)
    doing, done = _LABEL.get(kind, ("araç", "araç"))
    label = "HATA" if not ok else (doing if phase == "start" else done)
    return {"type": "activity", "id": call_id, "who": who, "kind": kind, "label": label,
            "target": target, "phase": phase, "ok": ok, "time": now}
