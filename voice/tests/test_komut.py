"""Sesli komutlar: uyandırma kelimesi, HADİ, dur, iptal, yardımcı, evet/hayır."""
import pytest

from voice.komut import (
    background_request,
    find_wake,
    helper_command,
    image_request,
    image_topic,
    is_cancel,
    is_stop,
    jobs_query,
    note_request,
    research_request,
    split_go,
    stop_job,
    vault_query,
    yes_no,
)


@pytest.mark.parametrize("text,rest", [
    ("Ultron", ""),
    ("ULTRON, bana bir dosya oluştur.", "bana bir dosya oluştur."),
    ("Hey Ultron saat kaç?", "saat kaç?"),
    ("ULTRONDUR", "dur"),
    ("Ultron'u çağır", "çağır"),
    ("Altron, dinle", "dinle"),
    ("ultran bak", "bak"),
    ("Ultronn devam et", "devam et"),
])
def test_wake_found(text, rest):
    assert find_wake(text) == (True, rest)


@pytest.mark.parametrize("text", ["", "Bugün hava güzel.", "ultra hızlı bir araba", "oturun lütfen", "sultan geldi", "Elton John"])
def test_wake_not_found(text):
    assert find_wake(text) == (False, text)


@pytest.mark.parametrize("text,out", [
    ("Hadi.", ("", True)),
    ("HADİ", ("", True)),
    ("config dosyasını yaz, hadi", ("config dosyasını yaz,", True)),
    ("Projeye devam et haydi!", ("Projeye devam et", True)),
    ("hadi bakalım önce şunu konuşalım", ("hadi bakalım önce şunu konuşalım", False)),
    ("Hadise konserine gidelim", ("Hadise konserine gidelim", False)),
    ("", ("", False)),
])
def test_split_go(text, out):
    assert split_go(text) == out


@pytest.mark.parametrize("text", ["dur", "Dur!", "durdur şunu", "tamam dur", "iptal et", "kes artık", "sus"])
def test_is_stop(text):
    assert is_stop(text)


@pytest.mark.parametrize("text", ["", "durum raporu ver", "kesinlikle devam et", "şunu da ekle", "duruma bak"])
def test_is_not_stop(text):
    assert not is_stop(text)


def test_is_cancel():
    assert is_cancel("İptal.") and is_cancel("vazgeç") and is_cancel("boş ver")
    assert not is_cancel("iptal etme sakın devam et şunu yaz") and not is_cancel("")


@pytest.mark.parametrize("text", [
    "Yardımcını çalıştır.", "Bu işi yardımcıya ver", "yardımcıyla yap şunu", "Yardımcı yapsın",
    "yardımcına devret", "Yardımcıyı kullan", "yardımcıya sor",
])
def test_helper_command(text):
    assert helper_command(text)


@pytest.mark.parametrize("text", ["", "bana yardımcı ol", "yardım et", "yardımcı kim", "çalıştır şunu",
                                  "ne yaptı yardımcı", "yardımcı ne durumda", "yardımcı işi bitirdi mi"])
def test_not_helper_command(text):
    assert not helper_command(text)


@pytest.mark.parametrize("text,out", [
    ("Evet, yardımcıya ver", True), ("olur", True), ("Tamam ver", True), ("aynen", True),
    ("Hayır", False), ("yok kalsın", False), ("gerek yok", False), ("verme", False), ("istemiyorum", False),
    ("bilmem ki", None), ("", None), ("Hayır evet değil", False),
])
def test_yes_no(text, out):
    assert yes_no(text) is out


def test_yes_must_be_a_short_answer():
    assert yes_no("evet çalıştır") is True
    assert yes_no("tamam geliyorum bir dakika bekle çayı da getir") is None
    assert yes_no("hayır hayır sakın çalıştırma onu şimdi bekle biraz") is False  # hayır her uzunlukta geçerli



@pytest.mark.parametrize("text,out", [
    ("piyasayı incele, bitince haber ver", (True, "piyasayı incele")),
    ("Bitince bana haber ver: config yaz", (True, "config yaz")),
    ("şu raporu arka planda hazırla", (True, "şu raporu hazırla")),
    ("bunu arka plana al ve videoları listele", (True, "ve videoları listele")),
    ("config yaz", (False, "config yaz")),
    ("bitince ne olacak anlat", (False, "bitince ne olacak anlat")),
])
def test_background_request(text, out):
    assert background_request(text) == out


def test_jobs_query():
    assert jobs_query("arka planda ne var") and jobs_query("Arka planda neler çalışıyor?")
    assert not jobs_query("arka planda yap şunu") and not jobs_query("ne var ne yok")


@pytest.mark.parametrize("text,out", [
    ("araştırmayı durdur", "araştırma"), ("Piyasa işini iptal et", "piyasa"), ("raporu durdur", "rapor"),
    ("durdur", None), ("bunu yap", None), ("ULTRON dur", None),
])
def test_stop_job(text, out):
    assert stop_job(text) == out



@pytest.mark.parametrize("text,out", [
    ("Türkiye'de elektrikli araç satışlarını araştır", "Türkiye'de elektrikli araç satışlarını araştır"),
    ("yapay zekâ çiplerini araştırır mısın", "yapay zekâ çiplerini araştırır mısın"),
    ("bana kuantum bilgisayarlar hakkında bir araştırma yap", "bana kuantum bilgisayarlar hakkında bir araştırma yap"),
    ("internette ara bugün hava nasıl", None),
    ("araştır", None),
    ("araştırmayı durdur", None),
])
def test_research_request(text, out):
    assert research_request(text) == out



@pytest.mark.parametrize("text,out", [
    ("not al: Binance botunda risk yüzde iki", "Binance botunda risk yüzde iki"),
    ("şunu not al, yarın Ahmet'i ara", "yarın Ahmet'i ara"),
    ("bunu not et toplantı cuma saat üçte", "toplantı cuma saat üçte"),
    ("kasaya yaz: video projesinde 4K kullanma", "video projesinde 4K kullanma"),
    ("Not al", None),
    ("notları oku", None),
    ("kasada ne var", None),
])
def test_note_request(text, out):
    assert note_request(text) == out



@pytest.mark.parametrize("text,out", [
    ("kasada video çözünürlüğü hakkında ne var", "video çözünürlüğü hakkında"),
    ("notlarda Binance ile ilgili ne var?", "Binance ile ilgili"),
    ("kasaya bak, Ahmet hakkında ne yazmıştık", "Ahmet hakkında ne yazmıştık"),
    ("kasa nedir", None),
    ("video çözünürlüğü ne olacak", None),
])
def test_vault_query(text, out):
    assert vault_query(text) == out



@pytest.mark.parametrize("text,out", [
    ("karanlık odada kırmızı bir robot çiz", "karanlık odada kırmızı bir robot çiz"),
    ("bana uzayda süzülen bir gemi görseli üret", "bana uzayda süzülen bir gemi görseli üret"),
    ("şu sahne için resim oluştur: yağmurlu İstanbul gecesi", "şu sahne için resim oluştur: yağmurlu İstanbul gecesi"),
    ("görsel", None),
    ("bu kodu çalıştır", None),
    ("resmi kasaya kaydet", None),
])
def test_image_request(text, out):
    assert image_request(text) == out



def test_image_topic():
    assert image_topic("karanlık odada kırmızı bir robot çiz") == "karanlık odada kırmızı"
    assert image_topic("bana uzayda süzülen bir gemi görseli üret") == "uzayda süzülen gemi"
