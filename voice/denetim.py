"""Dürüstlük denetimi: ULTRON 'yapıyorum' dedi mi, gerçekten bir araç çalıştı mı, zorlanıyor mu?"""
import re
from dataclasses import dataclass

from voice.metin import _norm

# Birinci tekil şahıs iş iddiası: "oluşturdum", "yazıyorum", "çalıştıracağım"… (aksansız, küçük harf)
_STEMS = "olustur|yaz|hazırl|calıstır|kur|egit|basl|tamaml|guncell|kaydet|ekl|duzenl|devam ed|gonder|indir|yukl"
_CLAIM = re.compile(rf"\b(?:{_STEMS})\w*?(?:d[ıiu]m|t[ıiu]m|yorum|cag[ıi]m|ceg[ıi]m)\b")
# Şimdiki zaman iş iddiası: "arıyorum", "açıyorum", "okuyorum", "buluyorum", "bakıyorum" (aksansız).
_DOING = re.compile(r"\b(?:arıyor|acıyor|okuyor|buluyor|bakıyor|inceliyor|topluyor|indiriyor)um\b")
# Edilgen iddia: "dosya oluşturuldu", "bot çalıştırıldı"… Yalnızca bir iş nesnesiyle birlikte sayılır
# ("Bu kitap 1950'de yazıldı" iddia değildir).
_PASSIVE = re.compile(
    r"\b(?:olustur|yaz|hazırl|calıstır|kur|egit|tamaml|guncell|kaydet|kayded|ekl|duzenl|gonder|indir|yukl)"
    r"\w*?(?:[ıiu]ld[ıiu]|nd[ıiu]|[ıiu]lm[ıiu]s|nm[ıiu]s)\b"
)
_WORK_NOUN = re.compile(r"\b(?:dosya|klasor|script|betik|kod|proje|config|komut|program|uygulama|bot)\w*")
_FAIL = re.compile(
    r"yapam[aı]|basaram|beceremed|olusturam|calıstıram|yazam[aı]|mumkun degil|elimden gelm|"
    r"yetkim yok|iznim yok|izin yok|hata ald|basarısız"
)


@dataclass
class RunStats:
    tool_calls: int = 0
    tool_errors: int = 0


def claims_action(text: str) -> bool:
    t = _norm(text)
    return bool(_CLAIM.search(t) or _DOING.search(t)) or bool(_PASSIVE.search(t) and _WORK_NOUN.search(t))


def admits_failure(text: str) -> bool:
    return bool(_FAIL.search(_norm(text)))


def verdict(text: str, stats: RunStats, *, error: bool = False) -> str:
    """'ok' | 'unbacked' (iş iddiası var, araç çağrısı yok) | 'struggle' (zorlanıyor: yardımcı sorulmalı)."""
    if error or admits_failure(text):
        return "struggle"
    if stats.tool_errors >= 3 and stats.tool_errors * 2 >= stats.tool_calls:
        return "struggle"
    if stats.tool_calls == 0 and claims_action(text):
        return "unbacked"
    return "ok"
