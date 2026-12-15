from voice.metin import SentenceSplitter, clean_for_speech, is_echo

SPOKEN = ["Buradayım, Patron. Sistemler çevrimiçi."]


def test_clean_markdown():
    raw = "**Tamam** Patron. `kod` [link](http://x.y) 🔴\n- madde"
    assert clean_for_speech(raw) == "Tamam Patron. kod link madde"


def test_clean_codeblock():
    assert clean_for_speech("Bak:\n```py\nprint(1)\n```\nbitti") == "Bak: bitti"


def test_clean_headers_and_numbered_list():
    assert clean_for_speech("## Başlık\n1. bir\n2. iki") == "Başlık bir iki"


def test_split_streaming():
    s = SentenceSplitter()
    assert s.feed("Merhaba Pat") == []
    assert s.feed("ron. Nasılsın? İy") == ["Merhaba Patron.", "Nasılsın?"]
    assert s.flush() == ["İy"]


def test_split_no_break_on_decimal():
    s = SentenceSplitter()
    out = s.feed("Sıcaklık 3.5 derece. Tamam.") + s.flush()
    assert out == ["Sıcaklık 3.5 derece.", "Tamam."]


def test_split_ellipsis():
    s = SentenceSplitter()
    assert s.feed("Bekle… Geliyor.") + s.flush() == ["Bekle…", "Geliyor."]


def test_split_empty_dropped():
    s = SentenceSplitter()
    assert s.feed("Tamam. ** 🔴. ") + s.flush() == ["Tamam."]


def test_split_cleans_markdown():
    s = SentenceSplitter()
    assert s.feed("**Tamam** 🔴.") + s.flush() == ["Tamam."]


def test_is_echo_true():
    assert is_echo("buradayım patron sistemler", SPOKEN)


def test_is_echo_false():
    assert not is_echo("dur bir saniye", SPOKEN)


def test_is_echo_empty():
    assert is_echo("", SPOKEN)
    assert is_echo("  ...  ", SPOKEN)


# ---- Son inceleme düzeltmeleri ----


def test_split_skips_code_fence_and_list_numbers():
    s = SentenceSplitter()
    text = "Liste:\n1. Elma\n2. Armut\n```py\nprint('merhaba dünya')\nx = 5\n```\nBitti."
    out = []
    for i in range(0, len(text), 3):  # akış gibi parça parça
        out += s.feed(text[i:i + 3])
    out += s.flush()
    assert out == ["Liste:", "Elma", "Armut", "Bitti."]


def test_split_unclosed_fence_dropped():
    s = SentenceSplitter()
    assert s.feed("Kod:\n```\nx = 1\n") + s.flush() == ["Kod:"]


def test_is_echo_short_word_not_substring():
    assert not is_echo("dur", ["Durum şu an iyi."])


def test_is_echo_topical_followup_kept():
    assert not is_echo("hava yarın nasıl", ["Bugün hava güzel, yarın yağmur var."])


def test_is_echo_single_word_exact():
    assert is_echo("çevrimiçi", SPOKEN)

# ---- Dosya yolları sesli okunmaz ----


def test_clean_shortens_windows_paths():
    text = r"İşlem C:\Users\Aykut\Desktop\Githup Projeler\ULTRON-isleri\Sesli Bot içinde tamamlandı."
    assert clean_for_speech(text) == "İşlem Sesli Bot içinde tamamlandı."


def test_clean_shortens_unix_paths_but_keeps_plain_words():
    assert clean_for_speech("Dosya /home/aykut/projeler/bot/config.json içinde.") == "Dosya config.json içinde."
    assert clean_for_speech("Alış/satış farkı yüzde bir ve/veya iki.") == "Alış/satış farkı yüzde bir ve/veya iki."
