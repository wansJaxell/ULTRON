# ULTRON Sesli Arayüz — Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tarayıcıda çalışan, hoparlörle sürekli dinleyip robotik ULTRON sesiyle cümle cümle cevap veren, holografik küreli yerel sesli arayüz.

**Architecture:** Starlette + uvicorn tek Python süreci (`voice/`) hem statik sayfayı (`web/`) servis eder hem `/ws` WebSocket'inde ses boru hattını yürütür: Silero VAD → faster-whisper (CPU) → OpenClaw `/v1/chat/completions` (SSE) → cümle bölme → edge-tts → ffmpeg robotik efekt → tarayıcı. Tarayıcı mikrofonu 16 kHz PCM16 olarak yollar, gelen wav'ları Web Audio ile çalar ve seviyeyi küreye verir.

**Tech Stack:** Python 3.10, starlette 1.3, uvicorn, faster-whisper, silero-vad (torch CPU), edge-tts 7.4, ffmpeg 9, aiohttp, pytest + pytest-asyncio + httpx; tarayıcıda Three.js (yerel kopya), AudioWorklet, Web Audio.

**Spec:** `docs/superpowers/specs/2026-12-14-ultron-voice-design.md`

## Global Constraints

- Python yorumlayıcı: `python` (3.10+) (aşağıda `PY`). Testler: `PY -m pytest voice/tests -q` (proje kökünden).
- Sunucu yalnızca `127.0.0.1:8765`. Gateway `http://127.0.0.1:18789`. Gateway token yalnızca `~/.openclaw/openclaw.json` → `gateway.auth.token` alanından okunur, **tarayıcıya hiçbir mesajda gönderilmez**, log'a yazılmaz.
- STT CPU'da: `WhisperModel("small", device="cpu", compute_type="int8")`, `language="tr"`. GPU'ya hiçbir model yüklenmez (torch CPU sürümü zaten kurulu).
- TTS sesi: `tr-TR-AhmetNeural`. Ücretli servis yok.
- OpenClaw isteği: `model: "openclaw/default"`, `user: "ultron-voice"`, `stream: true`, başlık `x-openclaw-message-channel: voice`.
- Sayfada ses ayar düğmesi/paneli **yok**. Ses parametreleri yalnızca `voice/ses_ayari.json`.
- Tüm kullanıcıya görünen metinler Türkçe. HUD durum etiketleri tam olarak: `DİNLİYOR`, `DUYUYOR`, `DÜŞÜNÜYOR`, `KONUŞUYOR`. Uyarılar: `ÇEKİRDEK ÇEVRİMDIŞI`, `SES MODÜLÜ ÇEVRİMDIŞI`, `GPU MEŞGUL — YAVAŞ YANIT`.
- Proje git deposu değil. Task 1 `git init` yapar; commit adımları ancak Patron commit'e onay verdiyse çalıştırılır.
- Sagar'ın kodu: `SAGAR-TAMANG/ultron-by-sagar-builds` `main`, MIT; commit SHA `web/LICENSE-sagar.txt`'ye yazılır.

## WebSocket Mesaj Şeması (tüm görevler bunu kullanır)

Tarayıcı → sunucu:
- İkili çerçeve: PCM16 LE mono 16 kHz, tam **512 örnek (1024 bayt)**.
- `{"type":"hello"}` bağlantı sonrası.
- `{"type":"playback","event":"ended","id":<int>}` bir cümlenin çalması bitince.

Sunucu → tarayıcı (hepsi JSON metin):
- `{"type":"state","state":"listening"|"hearing"|"thinking"|"speaking"}`
- `{"type":"transcript","text":str}` Patron'un söylediği.
- `{"type":"audio","id":int,"text":str,"wav_b64":str}` çalınacak cümle.
- `{"type":"caption","text":str}` seslendirilemeyen cümle (TTS çevrimdışı), yalnızca altyazı.
- `{"type":"stop"}` çalmayı hemen kes, kuyruğu boşalt.
- `{"type":"status","core":bool,"tts":bool,"gpu_busy":bool}`

## Review Focus

1. **ULTRON'un kendi sesi hoparlörden mikrofona dönüyor** → kendi cümlesini "söz kesme" sayıp susmamalı, kendine cevap vermemeli. (Task 4 ve Task 6 testleri)
2. **Patron ULTRON düşünürken (henüz ses yokken) konuşuyor** → eski istek iptal edilmeli, yeni söz işlenmeli; iki cevap üst üste çalmamalı. (Task 6 testi)
3. **Model cevabı markdown, liste, emoji ya da kod içeriyor** → seslendirilecek metinde `*`, `#`, `` ` ``, link URL'si, 🔴 okunmamalı. (Task 2 testi)
4. **Gateway kapalı / 401 / zaman aşımı** → önbellekteki "Çekirdeğe ulaşamıyorum, Patron." çalınmalı, sunucu çökmemeli. (Task 3 ve Task 6 testleri)
5. **İnternet yok, edge-tts hata veriyor** → cevap `transcript`/altyazı olarak gösterilmeli, `status.tts=false`, döngü dinlemeye dönmeli. (Task 6 testi)

---

### Task 1: Kurulum ve robotik ses zinciri

Patron sesi erkenden dinleyip ayarlayabilsin diye ilk görev bu.

**Files:**
- Create: `voice/__init__.py`, `voice/ses_ayari.json`, `voice/efekt.py`, `voice/tts.py`, `voice/ornek_ses.py`, `voice/tests/__init__.py`, `voice/tests/test_efekt.py`, `voice/requirements.txt`, `.gitignore`

**Interfaces:**
- Produces:
  - `efekt.load_settings(path: Path = DEFAULT_PATH) -> dict`
  - `efekt.build_filter(s: dict) -> str` (ffmpeg `-af` dizesi)
  - `async tts.synthesize(text: str, settings: dict) -> bytes` (robotik wav, 24 kHz mono PCM16). Hata durumunda `tts.TTSUnavailable` fırlatır.

- [ ] **Step 1: Ortam.** `git init`; `.gitignore`: `__pycache__/`, `*.wav`, `voice/ornekler/`. `voice/requirements.txt`: `faster-whisper`, `silero-vad`, `httpx`, `pytest-asyncio`. Çalıştır: `PY -m pip install -r voice/requirements.txt`. Beklenen: hatasız biter; `PY -c "import faster_whisper, silero_vad, httpx"` çıktı vermez.
- [ ] **Step 2: `voice/ses_ayari.json`** başlangıç değerleri (spec'ten):
  ```json
  {"voice":"tr-TR-AhmetNeural","rate":"-5%","pitch_semitones":-3,
   "ring_hz":40,"ring_mix":0.35,
   "flanger":{"delay":2,"depth":2,"speed":0.3},
   "echo":{"in_gain":0.8,"out_gain":0.6,"delay_ms":45,"decay":0.3},
   "bass_gain_db":4,"compress":true}
  ```
- [ ] **Step 3: Failing test** `test_efekt.py`:
  - `test_pitch_minus3`: `build_filter(s)` içinde `asetrate=24000*0.8409` ve `atempo=1.1892` geçer (2^(−3/12), 4 hane).
  - `test_ring_mod`: `aeval=` ve `sin(2*PI*40*t)` ve `0.35` geçer.
  - `test_order`: filtreler sırası pitch → aeval → flanger → aecho → bass → acompressor (`index` karşılaştırmasıyla).
  - `test_optional_off`: `ring_mix=0` iken `aeval` yok; `compress=false` iken `acompressor` yok.
- [ ] **Step 4:** `PY -m pytest voice/tests/test_efekt.py -q` → FAIL (modül yok).
- [ ] **Step 5: `efekt.build_filter`.** Pitch: `asetrate=24000*{f:.4f},aresample=24000,atempo={1/f:.4f}`; halka modülasyonu: `aeval=exprs='val(0)*(1-{m}+{m}*sin(2*PI*{hz}*t))'`; `flanger=delay=..:depth=..:speed=..`; `aecho={in}:{out}:{ms}:{decay}`; `bass=g={db}`; `acompressor=threshold=0.1:ratio=4`.
- [ ] **Step 6:** test → PASS.
- [ ] **Step 7: `tts.synthesize`.** `edge_tts.Communicate(text, voice, rate=...)` ile mp3 baytlarını topla; `ffmpeg -hide_banner -loglevel error -i pipe:0 -af <filter> -ac 1 -ar 24000 -f wav pipe:1` ile `asyncio.create_subprocess_exec` üzerinden işle. edge-tts ağ hatası veya ffmpeg sıfırdan farklı çıkış kodu → `TTSUnavailable`.
- [ ] **Step 8: `ornek_ses.py`.** `PY voice/ornek_ses.py "Buradayım, Patron. Sistemler çevrimiçi."` → `voice/ornekler/ornek_<zaman>.wav` yazar ve yolu basar. `--ham` bayrağı efekt uygulamadan aynı cümleyi ayrıca yazar (karşılaştırma için).
- [ ] **Step 9: Doğrulama.** Komutu çalıştır; çıkan wav `ffprobe` ile 24000 Hz, 1 kanal, süre > 1 s. Dosyayı Patron'a gönder (SendUserFile), sesi birlikte ayarla. `ses_ayari.json` son hâli Patron'un onayıyla kalır.
- [ ] **Step 10: Commit** (onay varsa): `git add voice .gitignore && git commit -m "ses: robotik ULTRON ses zinciri ve örnek üretici"`

### Task 2: Konuşma metni yardımcıları

**Files:**
- Create: `voice/metin.py`, `voice/tests/test_metin.py`

**Interfaces:**
- Produces:
  - `metin.clean_for_speech(text: str) -> str`
  - `class metin.SentenceSplitter: feed(chunk: str) -> list[str]; flush() -> list[str]`
  - `metin.is_echo(heard: str, spoken: list[str], threshold: float = 0.6) -> bool`

- [ ] **Step 1: Failing tests:**
  - `test_clean_markdown`: `clean_for_speech("**Tamam** Patron. `kod` [link](http://x.y) 🔴\n- madde")` → `"Tamam Patron. kod link madde"` (fazla boşluk tek boşluğa iner).
  - `test_clean_codeblock`: ```` ```py\nprint(1)\n``` ```` bloğu tamamen atılır.
  - `test_split_streaming`: `feed("Merhaba Pat")` → `[]`; `feed("ron. Nasılsın? İy")` → `["Merhaba Patron.", "Nasılsın?"]`; `flush()` → `["İy"]`.
  - `test_split_no_break_on_decimal`: `feed("Sıcaklık 3.5 derece. Tamam.")` → `["Sıcaklık 3.5 derece.", "Tamam."]`.
  - `test_split_ellipsis`: `"Bekle… Geliyor."` → iki cümle.
  - `test_split_empty_dropped`: yalnızca boşluk/markdown kalan cümleler listeye girmez.
  - `test_is_echo_true`: `is_echo("buradayım patron sistemler", ["Buradayım, Patron. Sistemler çevrimiçi."])` → True.
  - `test_is_echo_false`: `is_echo("dur bir saniye", [...aynı...])` → False.
  - `test_is_echo_empty`: `is_echo("", [...])` → True (boş duyum yok sayılır).
- [ ] **Step 2:** `PY -m pytest voice/tests/test_metin.py -q` → FAIL.
- [ ] **Step 3: Uygula.** Bölme: `.?!…` sonrası boşluk veya metin sonu; iki rakam arasındaki `.` bölmez. `is_echo`: küçük harf, noktalama silinmiş; `difflib.SequenceMatcher` oranı veya duyulan kelimelerin konuşulanlarda geçme oranı ≥ threshold ise True.
- [ ] **Step 4:** test → PASS.
- [ ] **Step 5: Commit:** `git commit -m "ses: metin temizleme, cümle bölme, yankı kontrolü"`

### Task 3: OpenClaw beyin istemcisi ve uç noktanın açılması

**Files:**
- Create: `voice/beyin.py`, `voice/tests/test_beyin.py`
- Modify (komutla): `~/.openclaw/openclaw.json`

**Interfaces:**
- Produces:
  - `beyin.load_gateway(path: Path = ~/.openclaw/openclaw.json) -> GatewayInfo` (`dataclass(base_url: str, token: str)`, `__repr__` token'ı `***` gösterir)
  - `async beyin.stream_reply(gw: GatewayInfo, text: str, interrupted_after: str | None = None, timeout_s: float = 120) -> AsyncIterator[str]` (içerik delta'ları)
  - `async beyin.ping(gw) -> bool` (`GET /v1/models` 200 mü)
  - `beyin.CoreUnavailable` (bağlantı hatası, 4xx/5xx, SSE `error`, zaman aşımı)

- [ ] **Step 1: Failing tests** (aiohttp test sunucusuyla sahte SSE, `pytest-asyncio`):
  - `test_stream_deltas`: sahte sunucu `data: {"choices":[{"delta":{"content":"Mer"}}]}` ve `"haba."` sonra `data: [DONE]` → toplanan `["Mer","haba."]`.
  - `test_request_shape`: sahte sunucu gelen isteği kaydeder: `Authorization: Bearer tkn`, `x-openclaw-message-channel: voice`, gövde `model=="openclaw/default"`, `user=="ultron-voice"`, `stream is True`, son mesaj `role=="user"`.
  - `test_interrupted_note`: `interrupted_after="Sistemler çevrimiçi."` → kullanıcı içeriği `"[Patron seni şu cümleden sonra kesti: 'Sistemler çevrimiçi.'. Sonrasını duymadı.]\n"` ile başlar.
  - `test_voice_prefix`: kullanıcı içeriği `"[Sesli sohbet: cevabın seslendirilecek, SOUL.md'deki sesli yanıt kurallarını uygula.]"` satırını içerir.
  - `test_http_401_raises`: 401 → `CoreUnavailable`.
  - `test_sse_error_raises`: `data: {"error":{...}}` → `CoreUnavailable`.
  - `test_token_not_in_repr`: `"tkn" not in repr(GatewayInfo("u","tkn"))`.
- [ ] **Step 2:** → FAIL. **Step 3:** aiohttp `ClientSession` ile uygula. **Step 4:** → PASS.
- [ ] **Step 5: Uç noktayı aç.** `$env:NODE_NO_WARNINGS=1; openclaw config set gateway.http.endpoints.chatCompletions.enabled true`. Sonra `openclaw gateway restart`. Doğrulama: `PY -c "import asyncio,voice.beyin as b;print(asyncio.run(b.ping(b.load_gateway())))"` → `True`. `gateway.bind` hâlâ `loopback`.
- [ ] **Step 6: Canlı duman testi (GPU boşken):** küçük betik `stream_reply(gw,"Kendini bir cümleyle tanıt.")` ilk delta süresini ve tam metni basar. Beklenen: Türkçe, ULTRON tonunda cevap.
- [ ] **Step 7: Commit:** `git commit -m "ses: OpenClaw akış istemcisi"`

### Task 4: Konuşma algılama (VAD) ve yazıya çevirme

**Files:**
- Create: `voice/vad.py`, `voice/stt.py`, `voice/tests/test_vad.py`, `voice/tests/test_stt.py`

**Interfaces:**
- Produces:
  - `class vad.Endpointer(prob_fn: Callable[[np.ndarray], float] | None = None, *, threshold=0.5, speaking_threshold=0.8, silence_ms=700, min_speech_ms=250, barge_min_ms=400, deaf_ms=300)`
    - `feed(frame: bytes) -> list[VadEvent]`; `VadEvent = ("speech_start", None) | ("barge_in", None) | ("utterance", bytes)`
    - `set_speaking(on: bool) -> None` (ULTRON konuşuyor mu; eşik ve barge kuralı değişir)
    - `mark_playback_ended() -> None` (deaf_ms boyunca kareleri yok say)
    - Çerçeve 512 örnek = 32 ms. `prob_fn` None ise Silero (`silero_vad.load_silero_vad()`, CPU) kullanılır.
  - `class stt.Transcriber(model_size="small")`: `transcribe(pcm16: bytes) -> str` (senkron; çağıran `asyncio.to_thread` ile kullanır). `beam_size=1`, `vad_filter=False`, `language="tr"`.

- [ ] **Step 1: Failing tests** (`test_vad.py`, sahte `prob_fn` kare içeriğine göre olasılık döner; konuşma karesi = sabit 1000 genlikli, sessiz = sıfır):
  - `test_utterance_after_silence`: 20 konuşma + 22 sessiz kare (≥700 ms) → `speech_start` sonra tek `utterance`; bayt uzunluğu ≥ 20×1024.
  - `test_short_blip_ignored`: 5 konuşma karesi (160 ms < 250) + sessizlik → olay yok.
  - `test_speaking_raises_threshold`: `set_speaking(True)`, olasılık 0.6 olan kareler → olay yok.
  - `test_barge_in_needs_400ms`: `set_speaking(True)`, 0.95 olasılıklı 10 kare (320 ms) → `barge_in` yok; 13 kare (416 ms) → tam bir `barge_in`, ardından sessizlikte `utterance`.
  - `test_deaf_window`: `mark_playback_ended()` sonrası ilk 9 kare (288 ms) konuşma bile olsa sayılmaz.
  - `test_frame_size_validated`: 1000 baytlık kare → `ValueError`.
- [ ] **Step 2:** → FAIL. **Step 3:** durum makinesi olarak uygula. **Step 4:** → PASS.
- [ ] **Step 5: `test_stt.py`** (`@pytest.mark.slow`): `tts.synthesize` ile "Merhaba Patron" üret, ffmpeg ile 16 kHz PCM16'ya çevir, `Transcriber().transcribe` sonucu küçük harfle `"merhaba"` içerir. Çalıştır: `PY -m pytest voice/tests/test_stt.py -q -m slow` → PASS; süre çıktıya yazılır (CPU'da < 4 s beklenir).
- [ ] **Step 6: Commit:** `git commit -m "ses: VAD uç nokta tespiti ve CPU STT"`

### Task 5: GPU durumu

**Files:**
- Create: `voice/gpu.py`, `voice/tests/test_gpu.py`

**Interfaces:**
- Produces: `gpu.parse_util(csv_line: str) -> int | None`; `async gpu.is_busy(threshold: int = 70) -> bool` (`nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits`; komut yoksa/hata → False)

- [ ] **Step 1: Failing tests:** `parse_util("100\n") == 100`; `parse_util("garbage") is None`; `is_busy` için `nvidia-smi` çıktısı monkeypatch ile `"85"` → True, `"10"` → False, komut bulunamadı → False.
- [ ] **Step 2–4:** FAIL → uygula → PASS.
- [ ] **Step 5: Commit:** `git commit -m "ses: GPU meşguliyet kontrolü"`

### Task 6: Oturum orkestrasyonu (döngünün kalbi)

**Files:**
- Create: `voice/oturum.py`, `voice/tests/test_oturum.py`

**Interfaces:**
- Consumes: `Endpointer`, `Transcriber.transcribe`, `stream_reply`, `CoreUnavailable`, `SentenceSplitter`, `clean_for_speech`, `is_echo`, `tts.synthesize`, `TTSUnavailable`, `gpu.is_busy`.
- Produces: `class oturum.Session(send: Callable[[dict], Awaitable[None]], *, endpointer, transcribe: Callable[[bytes], str], reply_stream, synthesize, gw, settings, fallback_wav: bytes)`
  - `async on_audio(frame: bytes)`, `async on_message(msg: dict)`, `async close()`
  - Durum alanı `state` ∈ `listening|hearing|thinking|speaking`; her değişimde `{"type":"state",...}` gönderir.

Davranış (spec'ten):
- `speech_start` → `hearing`. `utterance` → yazıya çevir; boşsa `listening`.
- `speaking` iken gelen `barge_in` (VAD katmanları zaten yükseltilmiş eşik + 400 ms süzgecinden geçmiş): gecikme olmasın diye hemen `{"type":"stop"}` gönderilir, yanıt görevi iptal edilir, kesilen son cümle `interrupted_after` olarak saklanır. Ardından gelen `utterance` yankıysa (`is_echo` True) atılır ve `listening`'e dönülür (cevap tekrar başlatılmaz, bu kabul edilen bedel).
- `thinking` iken yeni `utterance` → önceki yanıt görevi iptal, yenisi başlar (asla iki görev aynı anda).
- Yanıt: `thinking` → ilk ses hazır olunca `speaking`; her cümle `clean_for_speech` → `synthesize` → `audio` mesajı (artan `id`). Gönderilen cümleler `spoken` listesine.
- Tüm cümlelerin `playback ended` olayı gelince `listening`, `endpointer.set_speaking(False)`; her `ended`'da `mark_playback_ended()`.
- `CoreUnavailable` → `fallback_wav` ("Çekirdeğe ulaşamıyorum, Patron.") gönderilir, `status.core=false`.
- `TTSUnavailable` → `audio` yerine `{"type":"caption","text":...}` gönderilir, `status.tts=false`; döngü sürer.
- Her cevap başında `gpu.is_busy()` sonucu `status.gpu_busy` olarak gönderilir.

- [ ] **Step 1: Failing tests** (tüm bağımlılıklar sahte; `send` mesajları listeye yazar; sahte endpointer olay dizisi döner):
  - `test_happy_path`: utterance → mesaj sırası `state:thinking`, `transcript`, `state:speaking`, `audio id=1`, `audio id=2`; iki `playback ended` → `state:listening`.
  - `test_barge_in_stops_and_notes`: speaking'te `barge_in` → `stop` gönderilir, yanıt görevi `cancelled()`; sonraki gerçek utterance için `reply_stream` `interrupted_after` = son gönderilen cümleyle çağrılır.
  - `test_echo_utterance_dropped` (Review Focus 1): speaking'te utterance metni son cümlenin yankısı → `reply_stream` tekrar çağrılmaz, durum `listening`.
  - `test_new_utterance_while_thinking` (Review Focus 2): ilk yanıt yavaş sahte akış; ikinci utterance → ilk görev iptal, toplam yalnızca ikinci yanıtın `audio`'ları gelir.
  - `test_markdown_not_spoken` (Review Focus 3): akış `"**Tamam** 🔴."` → `synthesize` `"Tamam."` ile çağrılır.
  - `test_core_down_fallback` (Review Focus 4): `reply_stream` `CoreUnavailable` fırlatır → `audio` içeriği `fallback_wav`, `status.core == False`, sonra `listening`.
  - `test_tts_down_caption` (Review Focus 5): `synthesize` `TTSUnavailable` → `caption` mesajı, `status.tts == False`, döngü `listening`'e döner.
- [ ] **Step 2:** → FAIL. **Step 3:** asyncio ile uygula (tek `asyncio.Task` yanıt görevi; iptal `task.cancel()` + `await`). **Step 4:** → PASS.
- [ ] **Step 5: Commit:** `git commit -m "ses: oturum orkestrasyonu, söz kesme ve yankı"`

### Task 7: Sunucu ve başlatıcı

**Files:**
- Create: `voice/sunucu.py`, `voice/tests/test_sunucu.py`, `ULTRON.bat`

**Interfaces:**
- Consumes: `Session`, tüm Task 1–5 parçaları.
- Produces: `sunucu.create_app(session_factory=None) -> Starlette`; `/` → `web/index.html`, `/static/*` → `web/`; `/ws` WebSocket. `PY -m voice.sunucu` → uvicorn `127.0.0.1:8765`.

- [ ] **Step 1: Failing tests** (Starlette `TestClient`, sahte session_factory):
  - `test_index_served`: `GET /` 200, gövdede `U.L.T.R.O.N.`.
  - `test_ws_routes_binary_and_json`: ws'e 1024 bayt ve `{"type":"hello"}` gönder → sahte session `on_audio` ve `on_message` aldı.
  - `test_hello_returns_status`: gerçek factory yerine sahte ama `status` dönen → ilk mesaj `type=="status"`.
  - `test_no_token_leak`: sahte gw token `"SECRET123"`; ws boyunca gelen hiçbir mesajda ve `GET /` gövdesinde `SECRET123` yok.
- [ ] **Step 2–4:** FAIL → uygula → PASS. Başlangıçta: `load_gateway`, `Transcriber` (bir kez yüklenir, `to_thread`), `fallback_wav = await synthesize("Çekirdeğe ulaşamıyorum, Patron.")` önbelleğe; `ping` sonucu `status.core`.
- [ ] **Step 5: `ULTRON.bat`:** proje köküne `cd /d`, `start "" http://127.0.0.1:8765`, `PY -m voice.sunucu`.
- [ ] **Step 6: Commit:** `git commit -m "ses: sunucu ve başlatıcı"`

### Task 8: Holografik küre (görsel)

**Files:**
- Create: `web/index.html`, `web/style.css`, `web/orb.js`, `web/vendor/three/` (three.module.js + addons: OrbitControls, EffectComposer, RenderPass, UnrealBloomPass, ShaderPass ve bağımlılıkları), `web/LICENSE-sagar.txt`

**Interfaces:**
- Produces (`orb.js`, ES modülü): `createOrb(canvas: HTMLCanvasElement) -> { setState(s: "listening"|"hearing"|"thinking"|"speaking"): void, setLevel(x: number /*0..1*/): void, dispose(): void }`

- [ ] **Step 1: Kaynak.** Sagar reposunun `main` commit SHA'sını `gh api repos/SAGAR-TAMANG/ultron-by-sagar-builds/commits/main --jq .sha` ile al; `lib/orbScene.ts`, `components/JarvisOrb.tsx`, `app/globals.css`, `LICENSE` dosyalarını raw ile ayrı bir indirme klasörüne çek, oku. Three.js'i `package.json`'daki sürümle (`0.185.x`) npm tarball'ından `web/vendor/three/`'e kopyala (sadece gereken dosyalar). `LICENSE-sagar.txt` = MIT metni + repo URL + SHA.
- [ ] **Step 2: Port.** `orbScene.ts` → `orb.js` (TS tipleri silinir, import yolları `./vendor/three/...`). El izleme ve OrbitControls kaldırılır. Renk: çekirdek/ışık `0xff2a1a` (ULTRON kırmızısı), sıcak çekirdek `0xff5533`, halkalar Sagar'ın amber tonları (`0xffaa30`, `0xdd7700`, `0x884400`) kalır. Dizüstü performansı için metin sprite sayısı ~300'e, enkaz 120'ye iner.
- [ ] **Step 3: Hâller.** `listening`: bloom 1.0, dönüş yavaş. `hearing`: bloom 1.0 + `level×0.8`. `thinking`: halka dönüş hızı ×4, tarama halkaları hızlı, renk biraz daha kırmızı. `speaking`: bloom ve çekirdek ölçeği `1 + level×0.6` (yumuşatılmış, ~80 ms).
- [ ] **Step 4: `index.html` + `style.css`.** Tam ekran canvas; HUD: başlık `U.L.T.R.O.N.`, durum etiketi, altyazı satırları (Patron / ULTRON), uyarı alanı; vinyet + tarama çizgileri (Sagar'ın globals.css'inden). Başlat katmanı: `SİSTEMİ BAŞLAT` düğmesi, mikrofon izni hatası için `MİKROFON İZNİ GEREKLİ` metni. Ayar düğmesi **yok**.
- [ ] **Step 5: Doğrulama.** Sunucuyu başlat, built-in browser'da `http://127.0.0.1:8765` aç; konsoldan `window.__orb.setState(...)` ile dört hâli sırayla çağır, her biri için ekran görüntüsü al; konsol hatası yok. FPS'yi `requestAnimationFrame` sayacıyla ölç: GPU boşken ≥ 30.
- [ ] **Step 6: Commit:** `git commit -m "web: ULTRON holografik küre ve HUD"`

### Task 9: Tarayıcı ses istemcisi

**Files:**
- Create: `web/ultron.js`, `web/mikrofon-worklet.js`

**Interfaces:**
- Consumes: `createOrb`, WebSocket şeması (yukarıda) + `caption`.

- [ ] **Step 1: Mikrofon.** `getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}})`. `AudioWorklet` (`mikrofon-worklet.js`) girişten 16 kHz'e indirir (lineer), Float32 → PCM16, tam 512 örneklik çerçeveleri `port.postMessage` ile yollar; `ultron.js` bunları ws'e ikili gönderir. Aynı zincirde `AnalyserNode` mikrofon seviyesi → `hearing` iken `orb.setLevel`.
- [ ] **Step 2: Çalma.** Tek `AudioContext`; `audio` mesajı → `decodeAudioData` → sıraya; sırayla `AudioBufferSourceNode` → `AnalyserNode` → hedef. Bitince `{"type":"playback","event":"ended","id"}`. `stop` → çalan kaynak `stop()`, kuyruk boşalır (çalmamış id'ler için `ended` gönderilmez; sunucu `stop` sonrası onları beklemez).
- [ ] **Step 3: HUD bağlama.** `state` → etiket + `orb.setState`; `transcript` → Patron satırı; `audio.text`/`caption` → ULTRON satırı; `status` → uyarılar (`core=false` → `ÇEKİRDEK ÇEVRİMDIŞI`, `tts=false` → `SES MODÜLÜ ÇEVRİMDIŞI`, `gpu_busy` → `GPU MEŞGUL — YAVAŞ YANIT`). Ws koparsa 2 s'de bir yeniden bağlan, HUD `ÇEKİRDEK ÇEVRİMDIŞI`.
- [ ] **Step 4: Doğrulama (built-in browser).** Mikrofon izni ver; `SİSTEMİ BAŞLAT`; sunucu logunda saniyede ~31 kare geldiği görülür; sahte `audio` mesajı (konsoldan ws'e değil, `window.__test.playWav(b64)`) çalınır ve küre `speaking`'te nabız atar.
- [ ] **Step 5: Commit:** `git commit -m "web: mikrofon, çalma kuyruğu ve HUD bağlantısı"`

### Task 10: Uçtan uca, hoparlörde ayar

Gerçek dizüstünde, **video üretimi çalışmıyorken**, Patron'la birlikte.

- [ ] **Step 1:** `ULTRON.bat` ile başlat. Patron "Merhaba ULTRON, kendini tanıt" der. Ölç (sunucu logu zaman damgaları): konuşma bitişi → ilk `audio` gönderimi. Hedef ≤ 6–8 s. Aşıyorsa dökümü (STT / ilk delta / TTS süreleri) Patron'a sun; ortak OpenClaw ayarı değişikliği ayrı karar.
- [ ] **Step 2: Yankı.** ULTRON uzun bir cevap verirken Patron susar → ULTRON kendini kesmemeli, cevap bitince `listening`. Keserse `speaking_threshold`, `barge_min_ms`, `deaf_ms` ve `is_echo` eşiğini artır. Yeni değerler `vad.Endpointer` / `is_echo` varsayılanlarına yazılır (`ses_ayari.json` yalnızca ses tınısı içindir), test beklentileri buna göre güncellenir.
- [ ] **Step 3: Söz kesme.** ULTRON konuşurken Patron normal sesle "Dur" + bir cümle söyler → ≤ 1 s içinde susar, yeni söze cevap verir ve kesildiği yeri bilir.
- [ ] **Step 4: Hata yolları.** `openclaw gateway stop` → bir soru sor → "Çekirdeğe ulaşamıyorum, Patron." duyulur, HUD uyarısı çıkar; `openclaw gateway start` sonra normal döner.
- [ ] **Step 5:** Tüm testler: `PY -m pytest voice/tests -q` → hepsi PASS (slow dahil: `-m "slow or not slow"`).
- [ ] **Step 6: Commit:** `git commit -m "ses: hoparlör ayarları ve uçtan uca doğrulama"`
