"""ULTRON davranış ayarları: ultron_ayar.json (depoda) + ultron_ayar.yerel.json (yalnız bu bilgisayar).

Ayar paneli yoktur; değerler bu dosyalardan okunur ve ULTRON yeniden başlatılınca geçerli olur.
"""
import json
import logging
import os
from pathlib import Path

log = logging.getLogger("ultron.ayar")

DEFAULT_PATH = Path(__file__).with_name("ultron_ayar.json")
LOCAL_PATH = Path(__file__).with_name("ultron_ayar.yerel.json")
FALLBACK = {"sessizlik_sn": 3, "dinleme_sn": 30, "calisma_klasoru": "~/ULTRON-isleri", "yardimci_modeller": []}


def _read(path) -> dict:
    if path is None:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log.warning("ayar dosyası okunamadı (%s): %s", path, e)
        return {}
    return data if isinstance(data, dict) else {}


def load(path=DEFAULT_PATH, local=LOCAL_PATH) -> dict:
    raw = {**FALLBACK, **_read(path), **_read(local)}
    silence = raw.get("sessizlik_sn")
    if not isinstance(silence, (int, float)) or isinstance(silence, bool) or silence <= 0:
        silence = FALLBACK["sessizlik_sn"]
    listen = raw.get("dinleme_sn")
    if not isinstance(listen, (int, float)) or isinstance(listen, bool) or listen <= 0:
        listen = FALLBACK["dinleme_sn"]
    folder = raw.get("calisma_klasoru")
    if not isinstance(folder, str) or not folder.strip():
        folder = FALLBACK["calisma_klasoru"]
    folder = os.path.abspath(os.path.expandvars(os.path.expanduser(folder)))
    models = raw.get("yardimci_modeller")
    if isinstance(models, str):
        models = [models]
    if not isinstance(models, list):
        models = []
    models = [m.strip() for m in models if isinstance(m, str) and m.strip()]
    return {"sessizlik_sn": silence, "dinleme_sn": listen, "calisma_klasoru": folder, "yardimci_modeller": models}
