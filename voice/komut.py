"""Sesli komutlar: uyandırma kelimesi, HADİ, dur, iptal, yardımcı, evet/hayır.

Hepsi yazıya çevrilmiş metin üzerinde çalışır; büyük/küçük harf, noktalama ve Türkçe ek farkları yok sayılır.
"""
from voice.metin import _norm

WAKE = "ultron"
_WAKE_VARIANTS = {"ultran", "altron", "oltron", "ultrom", "ultrun", "ultıron", "ultro"}


def _set(*words: str) -> set[str]:
    return {_norm(w) for w in words}


_GO = _set("hadi", "haydi")
_STOP = _set("dur", "durdur", "sus", "kes", "iptal", "yeter")
_CANCEL = _set("iptal", "iptal et", "vazgeç", "vazgeçtim", "boş ver", "boşver", "sil", "sil baştan")
# Yalnızca emir/istek kipleri: "ne yaptı yardımcı?" gibi sorular komut sayılmasın.
_HELPER_VERBS = _set(
    "çalıştır", "çalıştırsın", "çalıştıralım", "ver", "versin", "verelim", "yap", "yapsın", "devret", "devredelim",
    "kullan", "kullanalım", "sor", "soralım", "başlat", "başlasın", "çağır", "gönder", "aktar", "baksın", "halletsin",
)
_YES = _set("evet", "olur", "tamam", "ver", "aynen", "tabii", "tabi", "onaylıyorum", "onay", "peki", "yap", "çalıştır", "hadi")
_NO = _set("hayır", "yok", "olmaz", "verme", "kalsın", "gerek", "istemiyorum", "istemem", "dur", "vazgeç", "iptal", "boşver")
_HELPER = _norm("yardımcı")
MAX_YES_WORDS = 5


def _lev1(a: str, b: str) -> bool:
    """Düzenleme uzaklığı en fazla 1 mi?"""
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = j = diff = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        diff += 1
        if diff > 1:
            return False
        if len(a) == len(b):
            i += 1
        j += 1
    return diff + (len(b) - j) + (len(a) - i) <= 1


def _is_wake(token: str) -> bool:
    return token.startswith(WAKE) or token in _WAKE_VARIANTS or (5 <= len(token) <= 7 and _lev1(token, WAKE))


def find_wake(text: str) -> tuple[bool, str]:
    """'ULTRON' geçiyor mu? Geçiyorsa (True, ondan sonraki söz); geçmiyorsa (False, metnin kendisi)."""
    words = text.split()
    for idx, word in enumerate(words):
        tokens = _norm(word).split()
        if not tokens or not _is_wake(tokens[0]):
            continue
        rest = " ".join(words[idx + 1:])
        suffix = tokens[0][len(WAKE):] if tokens[0].startswith(WAKE) else ""
        if suffix in _STOP:  # "Ultron dur" bitişik duyulursa: "ULTRONDUR"
            rest = f"{suffix} {rest}".strip()
        return True, rest
    return False, text


def split_go(text: str) -> tuple[str, bool]:
    """Söz 'HADİ' ile bitiyorsa (söz, True). Cümle içindeki 'hadi' komut sayılmaz."""
    words = text.split()
    if words and _norm(words[-1]) in _GO:
        return " ".join(words[:-1]), True
    return text, False


def is_stop(text: str) -> bool:
    """'dur', 'durdur', 'kes', 'iptal'… (uyandırma kelimesinden sonraki söz için)."""
    return any(w in _STOP for w in _norm(text).split()[:3])


def is_cancel(text: str) -> bool:
    """Dikte sırasında tek başına söylenen 'iptal' / 'vazgeç' / 'boş ver'."""
    return _norm(text) in _CANCEL


def helper_command(text: str) -> bool:
    """'Yardımcını çalıştır', 'bu işi yardımcıya ver', 'yardımcı yapsın'…"""
    words = _norm(text).split()
    mentioned = False
    for i, w in enumerate(words):
        if not w.startswith(_HELPER):
            continue
        if w == _HELPER and i + 1 < len(words) and words[i + 1].startswith("ol"):
            continue  # "bana yardımcı ol": yardımcı ajan kastedilmiyor
        mentioned = True
    if not mentioned:
        return False
    return any(w in _HELPER_VERBS for w in words)


def yes_no(text: str) -> bool | None:
    """Onay sorusuna cevap: True (evet), False (hayır), None (anlaşılmadı). İlk geçen kelime belirler."""
    words = _norm(text).split()
    for w in words:
        if w in _NO:
            return False
        if w in _YES:
            # Onay kısa bir cevap olmalı: başkasıyla konuşurken geçen "tamam" bir komutu onaylamasın.
            return True if len(words) <= MAX_YES_WORDS else None
    return None
