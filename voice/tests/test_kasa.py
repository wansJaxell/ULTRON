"""Not kasası: notu kod yazar (Obsidian uyumlu Markdown), model uydurmasın."""
from datetime import datetime

from voice.kasa import note, search

NOW = datetime(2026, 12, 16, 14, 5, 9)


def test_note_is_written_to_inbox(tmp_path):
    p = note(str(tmp_path), "Binance botunda risk oranı yüzde iki olacak.", NOW)
    assert p == tmp_path / "kasa" / "gelen" / "2026-12-16-140509.md"
    body = p.read_text(encoding="utf-8")
    assert body.startswith("---\ntur: not\ntarih: 2026-12-16 14:05\nkaynak: ULTRON sesli\n---\n")
    assert "Binance botunda risk oranı yüzde iki olacak." in body


def test_same_second_does_not_overwrite(tmp_path):
    a = note(str(tmp_path), "bir", NOW)
    b = note(str(tmp_path), "iki", NOW)
    assert a != b and a.read_text(encoding="utf-8") != b.read_text(encoding="utf-8")



def test_search_finds_notes_by_words(tmp_path):
    note(str(tmp_path), "Video projelerinde varsayılan çözünürlük 1080p olacak.", NOW)
    note(str(tmp_path), "Binance botunda risk yüzde iki.", datetime(2026, 12, 16, 15, 0, 0))
    hits = search(str(tmp_path), "video çözünürlüğü ne olacak")
    assert len(hits) == 1 and "1080p" in hits[0][1] and hits[0][0].endswith("2026-12-16-140509.md")
    assert search(str(tmp_path), "uzay gemisi") == []


def test_search_skips_generated_index_pages(tmp_path):
    (tmp_path / "kasa" / "sources").mkdir(parents=True)
    (tmp_path / "kasa" / "index.md").write_text("video video video", encoding="utf-8")
    (tmp_path / "kasa" / "sources" / "a.md").write_text("Video kurgusu cuma bitecek.", encoding="utf-8")
    hits = search(str(tmp_path), "video kurgusu")
    assert [h[0].replace("\\", "/").split("/")[-1] for h in hits] == ["a.md"]
