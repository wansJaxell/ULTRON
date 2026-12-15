"""Konuşma metni yardımcıları: seslendirme temizliği, akış içinde cümle bölme, yankı kontrolü."""
import re
import unicodedata
from difflib import SequenceMatcher

_CODE_BLOCK = re.compile(r"```.*?(```|$)", re.S)
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")
_LINE_MARK = re.compile(r"^\s*(?:#{1,6}\s+|>\s*|[-*+]\s+|\d+[.)]\s+)", re.M)
_EMPH = re.compile(r"[*_`~#]")
_SPACE = re.compile(r"\s+")
# Dosya yolları sesli okunmaz: yalnızca son parça (dosya ya da klasör adı) kalır.
_WIN_PATH = re.compile(r"[A-Za-z]:\\(?:[^\\\n\"'<>|]+\\)*([^\\\s\"'<>|]*)")
_UNIX_PATH = re.compile(r"(?<![\w/])/(?:[\w.\-]+/)+([\w.\-]+)")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([.,!?…:;])")


def _strip_symbols(text: str) -> str:
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat in ("So", "Cs", "Co") or ch in "‍️︎":
            continue
        out.append(ch)
    return "".join(out)


def clean_for_speech(text: str) -> str:
    t = _CODE_BLOCK.sub(" ", text)
    t = _LINK.sub(r"\1", t)
    t = _URL.sub(" ", t)
    t = _WIN_PATH.sub(r"\1", t)
    t = _UNIX_PATH.sub(r"\1", t)
    t = _LINE_MARK.sub(" ", t)
    t = _EMPH.sub("", t)
    t = _strip_symbols(t)
    t = _SPACE.sub(" ", t).strip()
    t = _SPACE_BEFORE_PUNCT.sub(r"\1", t)
    return t


def _speakable(sentence: str) -> bool:
    return any(ch.isalnum() for ch in sentence)


_SENTENCE_END = re.compile(r"([.?!…]+)\s+")
_LINE_PREFIX = re.compile(r"^\s*(?:\d+[.)]|[-*+>]|#{1,6})\s+")
_MAYBE_PREFIX = re.compile(r"\s*(?:\d+[.)]?|[-*+>]|#{1,6})?")


class SentenceSplitter:
    """Akan metni seslendirilecek cümlelere böler.

    Cümle sonu: . ? ! … ardından boşluk, ya da satır sonu. Kod blokları (```) tamamen atlanır;
    satır başındaki liste/başlık işaretleri ("1. ", "- ", "## ") cümle sonu sayılmaz.
    """

    def __init__(self) -> None:
        self._line = ""  # içinde bulunulan satırın henüz gönderilmemiş kısmı
        self._fresh = True  # satır başı işareti henüz işlenmedi
        self._fence = False

    def _emit(self, raw: str, out: list[str]) -> None:
        s = clean_for_speech(raw)
        if _speakable(s):
            out.append(s)

    def _take_prefix(self) -> bool:
        """Satır başı işaretini at. Karar verilemiyorsa (işaret yarım) False döner."""
        if not self._fresh:
            return True
        stripped = self._line.lstrip()
        if stripped.startswith("`"):
            return False  # kod bloğu olabilir: satır bitene kadar bekle
        m = _LINE_PREFIX.match(self._line)
        if m:
            self._line = self._line[m.end():]
        elif _MAYBE_PREFIX.fullmatch(self._line):
            return False
        self._fresh = False
        return True

    def _split_partial(self, out: list[str]) -> None:
        start = 0
        for m in _SENTENCE_END.finditer(self._line):
            self._emit(self._line[start:m.end(1)], out)
            start = m.end()
        self._line = self._line[start:]

    def _end_line(self, out: list[str]) -> None:
        line, self._line, self._fresh = self._line, "", True
        if line.strip().startswith("```"):
            self._fence = not self._fence
            return
        if self._fence:
            return
        self._line = line
        self._fresh = True
        self._take_prefix()
        self._split_partial(out)
        self._emit(self._line, out)
        self._line, self._fresh = "", True

    def feed(self, chunk: str) -> list[str]:
        out: list[str] = []
        parts = chunk.split("\n")
        for i, part in enumerate(parts):
            self._line += part
            if i < len(parts) - 1:
                self._end_line(out)
            elif not self._fence and self._take_prefix():
                self._split_partial(out)
        return out

    def flush(self) -> list[str]:
        out: list[str] = []
        if not self._fence:
            line = self._line.strip()
            if not line.startswith("```"):
                self._end_line(out)
        self._line, self._fresh, self._fence = "", True, False
        return out


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.replace("İ", "i").replace("I", "ı").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"[^\w\s]", " ", t)
    return _SPACE.sub(" ", t).strip()


MIN_SUBSTRING_CHARS = 15


def is_echo(heard: str, spoken: list[str], threshold: float = 0.6) -> bool:
    """Duyulan söz, ULTRON'un az önce söylediği cümlelerin yankısı mı?

    Kısa sözlerde eşik yükselir (2 kelimeye kadar tüm kelimeler, 5'e kadar %80),
    çünkü "dur", "hava yarın nasıl" gibi gerçek araya girmeler kaybolmamalı.
    """
    h = _norm(heard)
    if not h:
        return True
    ref = _norm(" ".join(spoken))
    if not ref:
        return False
    words = h.split()
    if len(words) <= 2:
        need = 1.0
    elif len(words) < 5:
        need = max(threshold, 0.8)
    else:
        need = threshold
    ref_words = set(ref.split())
    overlap = sum(w in ref_words for w in words) / len(words)
    if overlap >= need:
        return True
    if len(h) < MIN_SUBSTRING_CHARS:
        return False
    m = SequenceMatcher(None, h, ref).find_longest_match(0, len(h), 0, len(ref))
    return m.size / len(h) >= need
