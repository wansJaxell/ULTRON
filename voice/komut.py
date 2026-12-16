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


# --- arka plan işleri ---------------------------------------------------------
import re  # noqa: E402

_BG = re.compile(
    r"\b(?:bitince|bitirince|bittiğinde|bitirdiğinde)\s+(?:bana\s+)?haber\s+ver\w*"
    r"|(?:\bbunu\s+)?\barka\s+plana\s+al\w*"
    r"|\barka\s+planda\b",
    re.I,
)
_GENERIC = {"işini", "işi", "görevini", "görevi", "işlemi", "işlemini"}


def _lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def strip_wake(text: str) -> str:
    """Söz "ULTRON" ile başlıyorsa onu at (dinleme penceresinde "Ultron, şunu yap" denince)."""
    words = text.split()
    if not words:
        return text
    found, rest = find_wake(words[0])
    if not found:
        return text
    return " ".join([rest, *words[1:]]).strip(" ,.")


def background_request(text: str) -> tuple[bool, str]:
    """"…, bitince haber ver" / "arka planda …" -> (True, temizlenmiş görev)."""
    if not _BG.search(text):
        return False, text
    task = _BG.sub(" ", text)
    task = re.sub(r"\s+", " ", task).strip(" ,.:;")
    task = re.sub(r"\s+([,.:;])", r"\1", task)
    return True, task


def jobs_query(text: str) -> bool:
    t = _norm(text)
    return "arka planda" in t and any(k in t for k in ("ne var", "neler", "ne calis", "ne yapiyor", "durum"))


def stop_job(text: str) -> str | None:
    """"araştırmayı durdur" -> "araştırma"; "piyasa işini iptal et" -> "piyasa"."""
    words = [w.strip(".,!?:;") for w in _lower(text).split()]
    for i, w in enumerate(words):
        if w not in ("durdur", "iptal") or i == 0:
            continue
        j = i - 1
        if words[j] in _GENERIC and j > 0:
            j -= 1
        name = words[j]
        for suffix in ("yı", "yi", "yu", "yü", "nı", "ni", "nu", "nü"):
            if name.endswith(suffix) and len(name) > 4:
                return name[:-2]
        if name[-1:] in ("ı", "i", "u", "ü") and len(name) > 4:
            return name[:-1]
        return name
    return None



def research_request(text: str) -> str | None:
    """"…araştır", "araştırır mısın", "araştırma yap" -> araştırılacak soru (sözün kendisi)."""
    words = [w.strip(".,!?:;") for w in _lower(text).split()]
    if len(words) < 2 or stop_job(text) or any(w in ("durdur", "iptal") for w in words):
        return None
    if not any(w.startswith("araştır") for w in words):
        return None
    return text.strip()


def research_topic(text: str, words: int = 3) -> str:
    """Soru içinden "araştır…" ve dolgu kelimelerini atıp kısa konu adı çıkar."""
    skip = {"bana", "bir", "hakkında", "mısın", "misin", "yap", "et", "lütfen", "ultron"}
    kept = [w.strip(".,!?:;") for w in text.split()
            if not _lower(w).startswith("araştır") and _lower(w.strip(".,!?:;")) not in skip]
    return " ".join([w for w in kept if w][:words])



_NOTE = re.compile(
    r"^\s*(?:(?:şunu|bunu|şöyle)\s+)?(?:not\s+al|not\s+et|kasaya\s+(?:yaz|ekle|kaydet)|not\s+defterine\s+yaz)\b[\s,:;.-]*",
    re.I,
)


def note_request(text: str) -> str | None:
    """"şunu not al, …" / "kasaya yaz: …" -> notun metni (boşsa None)."""
    m = _NOTE.match(text)
    if not m:
        return None
    body = text[m.end():].strip(" ,:;.")
    return body or None



_VAULT = re.compile(r"^\s*(?:kasada|kasaya\s+bak|notlarda|notlarıma\s+bak|notlara\s+bak)\b[\s,:;]*", re.I)


def vault_query(text: str) -> str | None:
    """"kasada X hakkında ne var" -> "X hakkında" (aranacak konu)."""
    m = _VAULT.match(text)
    if not m:
        return None
    rest = text[m.end():].strip(" ?.!")
    rest = re.sub(r"\s+(?:ne\s+var|neler\s+var|ne\s+yazıyor)\s*$", "", rest, flags=re.I).strip(" ,")
    return rest or None


_IMAGE = re.compile(
    r"\b(?:çiz|çizer\s+misin|görsel\w*\s+(?:üret|oluştur|yap|çiz)\w*|resim\w*\s+(?:üret|oluştur|yap|çiz)\w*|"
    r"(?:üret|oluştur|yap)\w*\s+(?:bir\s+)?(?:görsel|resim))\b",
    re.I,
)


def image_request(text: str) -> str | None:
    """"… çiz", "… görseli üret", "… için resim oluştur" -> görsel tarifi (sözün kendisi)."""
    if len(text.split()) < 3 or not _IMAGE.search(text):
        return None
    return text.strip()



def image_topic(text: str, words: int = 3) -> str:
    """Görsel isteğinden kısa ad: komut ve dolgu kelimeleri atılır."""
    skip = ("çiz", "görsel", "resim", "üret", "oluştur", "yap")
    filler = {"bana", "bir", "için", "şu", "bu", "sahne", "lütfen", "ultron", "misin", "mısın"}
    kept = []
    for w in text.split():
        lw = _lower(w.strip(".,!?:;"))
        if not lw or lw in filler or lw.startswith(skip):
            continue
        kept.append(w.strip(".,!?:;"))
    return " ".join(kept[:words])
