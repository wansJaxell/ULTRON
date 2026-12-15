import json
import os

from voice import ayar


def test_defaults_from_repo_file():
    cfg = ayar.load(local=None)
    assert cfg["sessizlik_sn"] == 3 and cfg["dinleme_sn"] == 30
    assert cfg["yardimci_modeller"] and all(m.startswith("nvidia") for m in cfg["yardimci_modeller"])
    assert os.path.isabs(cfg["calisma_klasoru"]) and "~" not in cfg["calisma_klasoru"]


def test_local_file_overrides(tmp_path):
    base = tmp_path / "ayar.json"
    base.write_text(json.dumps({"sessizlik_sn": 30, "calisma_klasoru": "~/a", "yardimci_modeller": ["m1", "m2"]}), encoding="utf-8")
    local = tmp_path / "yerel.json"
    local.write_text(json.dumps({"sessizlik_sn": 12, "calisma_klasoru": str(tmp_path / "isler")}), encoding="utf-8")
    cfg = ayar.load(base, local)
    assert cfg == {"sessizlik_sn": 12, "dinleme_sn": 30, "calisma_klasoru": str(tmp_path / "isler"), "yardimci_modeller": ["m1", "m2"]}


def test_missing_or_broken_local_file_is_ignored(tmp_path):
    base = tmp_path / "ayar.json"
    base.write_text(json.dumps({"sessizlik_sn": 30, "calisma_klasoru": "~/a", "yardimci_modeller": []}), encoding="utf-8")
    broken = tmp_path / "yerel.json"
    broken.write_text("{bozuk", encoding="utf-8")
    assert ayar.load(base, tmp_path / "yok.json")["sessizlik_sn"] == 30
    assert ayar.load(base, broken)["sessizlik_sn"] == 30


def test_bad_values_fall_back(tmp_path):
    base = tmp_path / "ayar.json"
    base.write_text(json.dumps({"sessizlik_sn": "çok", "calisma_klasoru": "", "yardimci_modeller": "tek/model"}), encoding="utf-8")
    cfg = ayar.load(base, None)
    assert cfg["sessizlik_sn"] == 3 and cfg["yardimci_modeller"] == ["tek/model"]
    assert cfg["calisma_klasoru"].endswith("ULTRON-isleri")


def test_helper_models_cleaned(tmp_path):
    base = tmp_path / "ayar.json"
    base.write_text(json.dumps({"yardimci_modeller": ["a/b", "", 5, "  c/d  "]}), encoding="utf-8")
    assert ayar.load(base, None)["yardimci_modeller"] == ["a/b", "c/d"]
