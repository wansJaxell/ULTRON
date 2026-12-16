"""Çalışma klasörü düzeni: proje klasörleri kalıcı, günlük işler tarihli klasörde, eskiler silinir."""
from datetime import date

from voice import klasor

TODAY = date(2026, 12, 15)


def test_note_lists_projects_and_todays_folder(tmp_path):
    (tmp_path / "BinanceBot").mkdir()
    (tmp_path / "web-sitesi").mkdir()
    (tmp_path / ".openclaw").mkdir()
    (tmp_path / "gunluk" / "2026-12-14").mkdir(parents=True)
    (tmp_path / "not.txt").write_text("x")
    note = klasor.context_note(tmp_path, TODAY)
    assert "BinanceBot" in note and "web-sitesi" in note
    assert ".openclaw" not in note and "not.txt" not in note
    assert "gunluk/2026-12-15" in note


def test_note_without_projects(tmp_path):
    note = klasor.context_note(tmp_path / "yok", TODAY)
    assert "henüz proje yok" in note and "gunluk/2026-12-15" in note


def test_cleanup_removes_only_old_daily_folders(tmp_path):
    g = tmp_path / "gunluk"
    for name in ("2026-12-01", "2026-12-08", "2026-12-09", "2026-12-15", "notlarim", "2026-13-99"):
        (g / name).mkdir(parents=True)
        (g / name / "a.txt").write_text("x")
    (tmp_path / "BinanceBot").mkdir()
    removed = klasor.cleanup_daily(tmp_path, TODAY, keep_days=7)
    assert sorted(removed) == ["2026-12-01"]
    assert sorted(p.name for p in g.iterdir()) == ["2026-12-08", "2026-12-09", "2026-12-15", "2026-13-99", "notlarim"]
    assert (tmp_path / "BinanceBot").is_dir()


def test_cleanup_without_daily_folder(tmp_path):
    assert klasor.cleanup_daily(tmp_path, TODAY) == []



def test_system_folders_are_not_projects(tmp_path):
    for name in ("kasa", "arastirmalar", "gorseller", "gunluk", "BinanceBot"):
        (tmp_path / name).mkdir()
    assert klasor.projects(tmp_path) == ["BinanceBot"]
