# ULTRON yetenek paketi — uygulama planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Arka plan işleri + kendiliğinden konuşma, derin araştırma, sesli onay geçidi, tarayıcı, not kasası, ComfyUI görseli ve onaylı fare/klavye.

**Architecture:** Oturum (`voice/oturum.py`) arka plan işlerini ayrı OpenClaw oturumlarında yürüten `voice/arka.py` yöneticisini ve bir duyuru kuyruğunu kullanır. Tarayıcı/masaüstü onayları yerel bir OpenClaw eklentisinin `before_tool_call` kancasıyla `plugin.approval.requested` olarak gelir; oturum bunları komut onayıyla aynı sesli akıştan geçirir. Not alma ve ComfyUI'nin GPU sırası kodda yapılır, modele bırakılmaz.

**Tech Stack:** Python 3.10 (asyncio, websockets), OpenClaw 2026.12.11 gateway WS v4, Node (yerel eklenti), ComfyUI (Pinokio).

**Spec:** `docs/superpowers/specs/2026-12-16-ultron-yetenekler-design.md`

## Global Constraints

- Patron'un sesli "evet"i olmadan tıklama, tuş, form gönderme, indirme ya da komut yok; 30 sn sessizlik = red.
- ULTRON kendi penceresine ("ULTRON") ve OpenClaw arayüzüne ("OpenClaw") tıklayamaz.
- Aynı anda en fazla 2 arka plan işi.
- Duyuru yalnızca: ULTRON konuşmuyor, Patron konuşmuyor, dikte tamponu boş, son sesten bu yana ≥1,5 sn.
- Tarayıcı: ayrı `openclaw` profili, Chrome, görünür, `evaluateEnabled:false`.
- Araştırma bütçesi: 12 model çağrısı, 8 arama, 16 sayfa, 300 sn; model = yardımcı.
- Kasa: `ULTRON-isleri\kasa`; araştırmalar `ULTRON-isleri\arastirmalar`; görseller `ULTRON-isleri\gorseller\<tarih>`.
- OpenClaw ayarı değişmeden önce yedek; varsayılan model yerel kalır.
- Commit'ler `yetenekler` dalına.

## Review Focus

1. Arka plan işi bitiyor ama Patron tam o anda dikte ediyor → duyuru dikte bitip iş gönderilene kadar bekler, kaybolmaz.
2. Arka plan işi komut onayı istiyor → soru duyuru kuyruğundan gelir, cevap o işin onayına gider; 30 sn sessizlik red.
3. Tarayıcı/masaüstü onay isteği ön planda değil arka planda gelirse → aynı.
4. Görsel istendiğinde video işi çalışıyorsa → sıraya alınır, GPU'ya dokunulmaz.
5. "ULTRON dur" arka plan işlerini durdurmaz; "araştırmayı durdur" yalnızca adı geçeni durdurur.

---

### Task 1: Arka plan işleri ve duyuru kuyruğu

**Files:** Create `voice/arka.py`, `voice/tests/test_arka.py`; Modify `voice/gecit.py`, `voice/oturum.py`, `voice/komut.py`, `voice/tests/test_oturum.py`, `voice/tests/test_gecit.py`, `voice/tests/test_komut.py`, `web/hud.js`, `web/index.html`.

**Interfaces:**
- `GatewayAgent.run(text, *, helper=False, notes=(), key: str | None = None)`: `key` verilirse o oturumda (ilk kullanımda `sessions.create`) çalışır. `GatewayAgent.abort(key: str | None = None)`: verilen oturumun etkin işini durdurur; `None` = son ön plan işi.
- `komut.background_request(text) -> tuple[bool, str]`: "bitince haber ver", "arka planda", "arka plana al" ifadelerini bulur, temizlenmiş görevi döner. `komut.jobs_query(text) -> bool` ("arka planda ne var"). `komut.stop_job(text) -> str | None` ("<ad>ı durdur/iptal et" → ad).
- `arka.Jobs(agent, *, limit=2)`: `start(text, name) -> Job | None` (sınır doluysa None), `list() -> list[Job]`, `find(name) -> Job | None`, `stop(job)`. `Job`: `id`, `name`, `key`, `task`. Olaylar oturuma geri çağrıyla: `on_event(job, AgentEvent)`, `on_done(job, report: str, ok: bool, tool_calls: int)`.
- Oturum: `_announce(text, kind="info", approval=None)` kuyruğa ekler; `_tick` koşullar sağlanınca okur. Uykudayken okunan duyurudan sonra mod `dictate` olur.
- HUD mesajı: `{"type":"jobs","items":[{"id","name","since"}]}`; etkinlik satırı `target` başına `[ad] `.

- [ ] Testler: başlatma + "Başladım, bitince haber vereceğim, Patron." + uyku; bitince "Patron, <ad> bitti." + rapor özeti; dikte sırasında beklemesi; sınır doluyken red cümlesi; "arka planda ne var"; "araştırmayı durdur"; "ULTRON dur" arka planı durdurmaz; arka plan onayı kuyruktan gelir ve doğru kimliğe gider; GPU uzun meşguliyet sonrası "Patron, ekran kartı boşaldı." duyurusu.
- [ ] RED → uygula → GREEN → tüm testler → commit.

### Task 2: Derin araştırma

**Files:** Modify `voice/komut.py` (`research_request(text) -> str | None`: "araştır", "araştırma yap"), `voice/arka.py` (araştırma işi), `voice/gecit.py` (`RESEARCH_PREFIX`), `voice/etkinlik.py` (`deep_research` etiketleri), `~/.openclaw/openclaw.json` (`plugins.entries.deep-research.llm.allowModelOverride/allowedModels`).

- Araştırma isteği her zaman arka plan işidir. İşe giden mesaj: `deep_research` aracını yardımcı modelle (`request.model`), bütçeyle çağır, raporu `arastirmalar/<tarih>-<konu>.md` dosyasına yaz, 3–4 cümlelik özet döndür.
- [ ] Testler (komut ayrıştırma, mesaj içeriği, etiketler) → uygula → canlı: küçük bütçeli bir araştırma → commit.

### Task 3: Sesli onay geçidi eklentisi

**Files:** Create `openclaw-eklenti/ultron-onay/` (manifest + `index.js` + `test.mjs`); Modify `voice/gecit.py` (`plugin.approval.requested` → `AgentEvent("approval", call_id=id, text=açıklama, tool="plugin")`, `resolve` için `plugin.approval.resolve`), `voice/oturum.py` (onay cümlesi açıklamaya göre: "Şunu yapayım mı, Patron? <açıklama>").

- Kanca kuralları (saf fonksiyon, Node testli): `computer` → `screenshot`, `list_apps`, `list_windows`, `get_window_state`, `wait` serbest; diğerleri onaylı; hedef pencere başlığı "ULTRON"/"OpenClaw" içeriyorsa onay sormadan engelle. `browser` → `act` içinde `kind` ∈ {click, type, fill, select, press} olup form gönderen / indirme başlatan eylemler ve tüm `evaluate` onaylı; gezinme, `open`, `snapshot`, `text`, `screenshot` serbest.
- [ ] Testler → eklentiyi yerel yoldan kur (`openclaw plugins install <yol> --link`) → canlı: onay isteği WS'te görülüyor → commit.

### Task 4: Tarayıcı

**Files:** `~/.openclaw/openclaw.json` (`browser.executablePath`, `browser.headless:false`, `browser.evaluateEnabled:false`), `voice/etkinlik.py` (`browser` eylem etiketleri: açtı/gezdi/tıkladı/yazdı/okudu).
- [ ] Etiket testleri → ayar → `openclaw browser --browser-profile openclaw doctor --deep` → canlı: "YouTube'u aç, … ara" → commit.

### Task 5: Not kasası

**Files:** Create `voice/kasa.py` (`note(folder, text, today) -> Path`: `kasa/gelen/<tarih>-<saat>.md`), Modify `voice/komut.py` (`note_request(text) -> str | None`: "not al", "şunu not et", "kasaya yaz"), `voice/oturum.py` (not isteği ajana gitmeden kodla yazılır, "Not aldım, Patron." ve derleme komutu), `~/.openclaw/openclaw.json` (`memory-wiki` aç, kasa yolu).
- [ ] Testler → uygula → `openclaw wiki status` → canlı: not al + "kasada X ne var" → commit.

### Task 6: ComfyUI

**Files:** Create `voice/comfy.py` (`ComfyGate`: `ensure_running()`, `stop_if_idle()`, `video_busy() -> bool`, Ollama boşaltma/yükleme), Modify `voice/oturum.py`/`voice/arka.py` (görsel isteği arka plan işi; video çalışıyorsa sıraya alır), OpenClaw: `@openclaw/comfy-provider@2026.12.11`, `plugins.entries.comfy.config`, `agents.defaults.mediaModels.image.primary`.
- Önkoşul: Patron Flux schnell iş akışını API biçiminde dışa aktarır.
- [ ] Testler (sıra kararı, boşaltma sırası) → kurulum → canlı tek görsel → commit.

### Task 7: Fare ve klavye

**Files:** OpenClaw: `cua-computer` aç, `qwen3.5:9b` tanımına `input:["text","image"]`; `voice/etkinlik.py` (`computer` etiketleri).
- [ ] Doctor denetimi → `computer.status` → canlı: "Not Defteri'ni aç, merhaba yaz" (her eylem onaylı) → commit.
