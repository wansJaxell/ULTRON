"""Dürüstlük denetimi ve etkinlik satırları."""
import pytest

from voice.denetim import RunStats, admits_failure, claims_action, verdict
from voice.etkinlik import describe, entry


@pytest.mark.parametrize("text", [
    "Config dosyasını oluşturuyorum, Patron.",
    "Dosyayı yazdım.",
    "Python scriptini hazırlıyorum.",
    "Projeye devam ediyorum, bitince haber veririm.",
    "Modeli eğitiyorum.",
    "Klasörü oluşturdum ve üç dosya ekledim.",
    "Hemen başlıyorum!",
    "YouTube'da lofi müzik arıyorum.",
    "Sayfayı açıyorum ve okuyorum.",
    "İlk videoları buluyorum.",
    "Sayfaya bakıyorum.",
    "Scripti çalıştıracağım.",
    "Dosya oluşturuldu ve içine merhaba yazıldı.",
    "Sesli Bot klasörü zaten oluşturulmuş, bot çalıştırıldı.",
    "Config dosyası kaydedildi, proje hazırlandı.",
])
def test_claims_action(text):
    assert claims_action(text)


@pytest.mark.parametrize("text", [
    "Saat on dört otuz, Patron.",
    "Bunu nasıl yapmamı istersin?",
    "İstersen config dosyası oluşturabilirim.",
    "Hava bugün güneşli.",
    "Bu kitap 1950'de yazıldı.",
    "İstanbul Boğazı köprüsü 1973'te tamamlandı.",
    "",
])
def test_no_action_claim(text):
    assert not claims_action(text)


def test_admits_failure():
    assert admits_failure("Bunu yapamıyorum, Patron.")
    assert admits_failure("Komutu çalıştırma yetkim yok.")
    assert admits_failure("Başaramadım, hata aldım.")
    assert not admits_failure("Dosyayı yazdım.")


def test_verdict_ok_with_tools():
    assert verdict("Dosyayı yazdım.", RunStats(tool_calls=1)) == "ok"
    assert verdict("Saat on dört otuz.", RunStats()) == "ok"


def test_verdict_unbacked_claim():
    assert verdict("Config dosyasını oluşturuyorum.", RunStats()) == "unbacked"


def test_verdict_struggle():
    assert verdict("Bunu yapamıyorum.", RunStats(tool_calls=2)) == "struggle"
    assert verdict("Deniyorum.", RunStats(tool_calls=4, tool_errors=3)) == "struggle"
    assert verdict("", RunStats(), error=True) == "struggle"
    # bir hata olup toparlandıysa zorlanma sayılmaz
    assert verdict("Dosyayı yazdım.", RunStats(tool_calls=3, tool_errors=1)) == "ok"


@pytest.mark.parametrize("tool,args,kind,target", [
    ("write", {"path": r"C:\Users\x\Desktop\Projeler\bot\config.json"}, "write", r"bot\config.json"),
    ("edit", {"file_path": "/home/x/proje/bot.py"}, "edit", "proje/bot.py"),
    ("read", {"path": "OKU.md"}, "read", "OKU.md"),
    ("exec", {"command": "python bot.py --hizli"}, "exec", "python bot.py --hizli"),
    ("web_search", {"query": "binance websocket api"}, "search", "binance websocket api"),
    ("web_fetch", {"url": "https://docs.binance.com/api/ws?x=1"}, "fetch", "docs.binance.com"),
    ("memory_search", {"query": "proje"}, "other", "memory_search: proje"),
    ("ls", {"path": "C:/x/Projeler/bot"}, "list", "Projeler/bot"),
    ("ls", {}, "list", "çalışma klasörü"),
    ("bilinmeyen_arac", {}, "other", "bilinmeyen_arac"),
    ("write", {}, "write", ""),
])
def test_describe(tool, args, kind, target):
    assert describe(tool, args) == (kind, target)


def test_describe_truncates_long_command():
    kind, target = describe("exec", {"command": "x" * 200})
    assert len(target) <= 64 and target.endswith("…")


def test_entry_labels():
    e = entry("c1", "write", {"path": "a/b/config.json"}, phase="start", who="YEREL", now="16:42:07")
    assert e == {"type": "activity", "id": "c1", "who": "YEREL", "kind": "write", "label": "yazıyor",
                 "target": "b/config.json", "phase": "start", "ok": True, "time": "16:42:07"}
    done = entry("c1", "write", {"path": "a/b/config.json"}, phase="end", who="YEREL", now="16:42:08")
    assert done["label"] == "yazdı" and done["ok"] is True
    err = entry("c2", "exec", {"command": "mkdir x"}, phase="end", ok=False, who="YARDIMCI", now="16:42:09")
    assert err["label"] == "HATA" and err["ok"] is False and err["who"] == "YARDIMCI"


def test_entry_labels_for_listing_and_unknown_tools():
    assert entry("c1", "ls", {"path": "bot"}, phase="start", who="YEREL", now="t")["label"] == "listeliyor"
    assert entry("c1", "ls", {"path": "bot"}, phase="end", who="YEREL", now="t")["label"] == "listeledi"
    unknown = entry("c2", "memory_search", {"query": "proje"}, phase="end", who="YEREL", now="t")
    assert unknown["label"] == "araç" and unknown["target"] == "memory_search: proje"



def test_research_labels():
    e = entry("d1", "deep_research", {"query": "elektrikli araç satışları"}, phase="start", who="YEREL", now="t")
    assert (e["kind"], e["label"], e["target"]) == ("research", "araştırıyor", "elektrikli araç satışları")
    assert entry("d1", "deep_research", {"query": "x"}, phase="end", who="YEREL", now="t")["label"] == "araştırdı"



def test_dispatch_action_wrapper_is_unwrapped():
    args = {"id": "browser", "args": {"action": "act", "kind": "type", "text": "lofi"}}
    assert describe("dispatch_action", args) == describe("browser", args["args"])



@pytest.mark.parametrize("args,label_start,label_end,target", [
    ({"action": "open", "url": "https://www.youtube.com/results?q=x"}, "açıyor", "açtı", "www.youtube.com"),
    ({"action": "navigate", "url": "https://example.org/a"}, "açıyor", "açtı", "example.org"),
    ({"action": "act", "kind": "click", "ref": "e12"}, "tıklıyor", "tıkladı", "e12"),
    ({"action": "act", "kind": "type", "ref": "e3", "text": "lofi müzik"}, "yazıyor", "yazdı", "lofi müzik"),
    ({"action": "act", "kind": "press", "key": "Enter"}, "basıyor", "bastı", "Enter"),
    ({"action": "snapshot"}, "okuyor", "okudu", "sayfa"),
    ({"action": "text"}, "okuyor", "okudu", "sayfa"),
    ({"action": "screenshot"}, "bakıyor", "baktı", "ekran görüntüsü"),
    ({"action": "start"}, "açıyor", "açtı", "tarayıcı"),
])
def test_browser_labels(args, label_start, label_end, target):
    s = entry("b", "browser", args, phase="start", who="YEREL", now="t")
    e = entry("b", "browser", args, phase="end", who="YEREL", now="t")
    assert (s["kind"], s["label"], e["label"], s["target"]) == ("browser", label_start, label_end, target)
