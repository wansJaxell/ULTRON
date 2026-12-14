# ULTRON Sesli Arayüz — Tasarım

Tarih: 2026-12-14 · Durum: onay bekliyor

## Amaç ve neden

Patron, kişisel yapay zekâ asistanı ULTRON ile yazışmak yerine **karşılıklı, canlı, sesli** konuşmak istiyor. ULTRON onu sürekli dinlemeli, robotik ve filmdeki ULTRON'u andıran bir sesle cevap vermeli, ekranda da dinleme, düşünme ve konuşma hâllerini gösteren canlı bir holografik küre olmalı. Her şey Patron'un bilgisayarında, yerelde çalışmalı.

Bugünkü durum: ULTRON OpenClaw gateway'i üzerinde çalışıyor (`ollama/qwen3.5:9b`, kişilik dosyaları `~/.openclaw/workspace`, kaynakları `workspace/`). Telegram'da sesli mesaj var (Whisper ile yazıya dökme, Edge TTS `tr-TR-AhmetNeural` ile seslendirme), ama bu "gönder ve bekle" şeklinde çalışıyor, canlı sohbet değil.

## Hedefler

- Tarayıcıda açılan yerel bir ULTRON sayfası: tam ekran holografik küre ve HUD.
- Bir kez tıklayıp başlatma. Sonra mikrofon sürekli dinler, Patron konuşmayı bırakınca ULTRON cevaplar.
- **Söz kesme:** ULTRON konuşurken Patron konuşmaya başlarsa ULTRON susar ve dinler.
- Cevaplar cümle cümle seslendirilir. Cevabın tamamı beklenmeden konuşmaya başlanır.
- Robotik ULTRON sesi: Edge TTS + ffmpeg efekt zinciri (perde düşürme, metalik halka modülasyonu, kısa yankı, hafif flanger).
- Küre hâlleri: **dinliyor** (loş, sakin), **duyuyor** (Patron konuşurken mikrofon seviyesine hafif tepki), **düşünüyor** (dönen halkalar, hızlanan parçacıklar), **konuşuyor** (çıkan sesin şiddetiyle nabız gibi atan parlaklık).
- Beyin yine OpenClaw: aynı ULTRON kişiliği, aynı `MEMORY.md` ve workspace.

## Hedef dışı

- Kamera veya ekran görme (vision). Şu anki model yalnızca metin alıyor.
- Uyandırma kelimesi ("Hey ULTRON"). Sayfa açıkken dinler, kapanınca dinlemez.
- Sayfada ses ayar düğmesi veya ayar paneli. **Patron istemedi.** Ses parametreleri kodda/ayar dosyasında durur, birlikte ayarlanır.
- El hareketiyle kontrol (Sagar'ın MediaPipe özelliği). Bu sürümde yok.
- Telefon ya da uzaktan erişim. Yalnızca `127.0.0.1`.

## Başarısızlık sayılacak durumlar (çalışsa bile)

- ULTRON kendi sesini duyup kendine cevap veriyorsa.
- Patron sustuktan sonra ilk sesin gelmesi sürekli 6–8 saniyeyi aşıyorsa (GPU boştayken).
- Ses "Ahmet'in normal sesi" gibi duyuluyor, robotik ULTRON gibi değilse.
- Gateway token'ı tarayıcıya sızıyorsa veya sunucu `127.0.0.1` dışına açılıyorsa.
- Konuşma sırasında video üretimini çökertecek kadar GPU belleği tüketiliyorsa (STT GPU'ya girmemeli).

## Kısıtlar

- Windows 11, RTX 4060 Laptop 8 GB VRAM, 16 GB RAM. GPU sık sık video üretimiyle (Wan, ComfyUI) dolu. **Yazıya çevirme CPU'da çalışmalı.**
- Python 3.10 (`python` (3.10+)). Kurulu: `edge-tts 7.4.2`, `openai-whisper` (+ `~/.cache/whisper/small.pt`), `ctranslate2 4.6.0`, `uvicorn`, `websockets`, `aiohttp`, `numpy`, `torch`. ffmpeg 9 kurulu (WinGet).
- Edge TTS metni Microsoft'a gönderir (internet gerekir). Patron bunu kabul etti, Telegram'da da aynısı kullanılıyor. Yerel yedek ses bu sürümde yok.
- Ücretli servis yok.
- Sagar'ın `ultron-by-sagar-builds` reposu MIT lisanslı (Next.js + Three.js). Küre sahnesi (`lib/orbScene.ts`) ve HUD (`components/JarvisOrb.tsx`) taban alınacak. Lisans notu korunacak.

## Seçenekler

| Seçenek | Ne verir | Neden seçilmedi / seçildi |
|---|---|---|
| OpenClaw yerleşik **Browser Talk** | Hazır gerçek zamanlı ses | OpenAI realtime anahtarı ve ücret ister. Yerel değil. **Elendi.** |
| OpenClaw **Android Talk** (telefon uygulaması) | Yerel konuşma tanıma, hazır döngü | Konuşma telefonda olur, masaüstü küre deneyimi olmaz. **Elendi.** |
| **Yerel sayfa + Python ses sunucusu + OpenClaw HTTP API** | Tam kontrol: robotik ses, küre, CPU'da yazıya çevirme | **Seçildi.** Araçların çoğu kurulu, her parça yerelde. Ses zinciri istenildiği gibi ayarlanabilir. |

Yol seçimini Claude yaptı (Patron "nasıl"ı bıraktı, sonucu onayladı).

## Tasarım

### Parçalar

```
Tarayıcı (http://127.0.0.1:8765)            Python ses sunucusu (127.0.0.1:8765)         OpenClaw gateway (127.0.0.1:18789)
┌──────────────────────────────┐  WS   ┌─────────────────────────────────┐  HTTP SSE  ┌───────────────────────────┐
│ küre + HUD (Three.js)        │◄─────►│ ses parçalarını topla, VAD       │──────────►│ /v1/chat/completions       │
│ mikrofon (echoCancellation)  │       │ faster-whisper (CPU, int8)       │◄──────────│ ULTRON ajanı, qwen3.5:9b   │
│ ses çalma + seviye ölçümü    │       │ cümle böl → edge-tts → ffmpeg FX │           └───────────────────────────┘
└──────────────────────────────┘       └─────────────────────────────────┘
```

1. **Tarayıcı sayfası** (statik HTML/JS, Python sunucusu servis eder):
   - Sagar'ın küre sahnesi düz ES modülüne taşınır (Next.js yok). Three.js yerel dosya olarak projeye konur, internetten çekilmez.
   - Renk: ULTRON kırmızısı ve amber karışımı (çekirdek ve vurgular kırmızı, halkalar amber/turuncu).
   - HUD: "U.L.T.R.O.N." başlığı, durum etiketi (DİNLİYOR / DUYUYOR / DÜŞÜNÜYOR / KONUŞUYOR), son söylenen ve son cevap altyazısı.
   - Başlat ekranı: tarayıcı ses izni için tek tık ("SİSTEMİ BAŞLAT").
   - Mikrofon `getUserMedia({echoCancellation:true, noiseSuppression:true})`, 16 kHz mono PCM parçalar WebSocket ile sunucuya gider.
   - Sunucudan gelen ses dosyaları sırayla çalınır. `AnalyserNode` ile seviye ölçülüp küreye verilir.
2. **Python ses sunucusu** (`voice/` klasörü, tek süreç, `uvicorn`):
   - **VAD (konuşma algılama):** Silero VAD, CPU'da. Konuşma bitişi: yaklaşık 700 ms sessizlik.
   - **Yazıya çevirme:** `faster-whisper`, model `small` (gerekirse `medium`), `device="cpu"`, `compute_type="int8"`, `language="tr"`. Kurulması gereken tek yeni paket `faster-whisper` (ve VAD için gerekiyorsa `silero-vad`).
   - **Beyin:** OpenClaw `/v1/chat/completions`, `stream: true`, `model: "openclaw/default"`, sabit `user: "ultron-voice"`. Böylece sesli sohbetin kendi süren oturumu olur. Token sunucu tarafında `~/.openclaw/openclaw.json` dosyasından okunur, tarayıcıya asla gitmez.
   - Her istekte kısa bir kanal notu: "Bu sesli sohbet. Cevap seslendirilecek, SOUL.md'deki sesli yanıt kurallarını uygula." (`x-openclaw-message-channel: voice` başlığı ve/veya mesaj ön eki).
   - **Cümle bölme:** Akan metin `.`, `?`, `!` ve `…` işaretlerinde bölünür. Markdown işaretleri temizlenir.
   - **Ses:** Her cümle için `edge-tts` (`tr-TR-AhmetNeural`) → mp3 → ffmpeg efekt zinciri → wav/ogg → WebSocket ile tarayıcıya.
   - **Söz kesme:** ULTRON konuşurken VAD Patron'un sesini algılarsa sunucu tarayıcıya "sus" mesajı yollar (çalma durur, kuyruk boşalır), devam eden OpenClaw akışı ve TTS işleri iptal edilir, yeni söz dinlenir.
3. **Robotik ses zinciri** (`voice/ses_ayari.json` içinde parametreler; Patron'la birlikte ayarlanacak). Başlangıç değerleri:
   - Perde: −3 yarım ton (`asetrate` + `atempo` ile hız korunarak).
   - Halka modülasyonu: ~30–50 Hz, düşük karışım (metalik tını).
   - Flanger: hafif.
   - Yankı: kısa metalik oda (`aecho`, 40–60 ms).
   - Hafif bas vurgusu ve sıkıştırma.
   - Sonuç ffmpeg filtre dizesi olarak `ses_ayari.json`'dan üretilir. Bir **örnek üretme komutu** (`python voice/ornek_ses.py "metin"`) wav dosyası çıkarır, böylece ses bu sohbette dinlenip ayarlanır. Patron isterse örnek bir ses kaydı da verebilir, zincir ona yaklaştırılır.

### OpenClaw tarafındaki değişiklik

- `gateway.http.endpoints.chatCompletions.enabled = true`. Gateway yalnızca loopback'te kalır (`gateway.bind = loopback`, değişmez).
- `SOUL.md`'deki "Sesli yanıtlarda" bölümü zaten var. Gerekirse kısaltılır.

### Başlatma

- `ULTRON.bat` (proje kökünde): ses sunucusunu başlatır ve tarayıcıda `http://127.0.0.1:8765` açar.
- Gateway zaten Windows açılışında başlıyor. Sunucu başlarken gateway'e ulaşamazsa sayfada "ÇEKİRDEK ÇEVRİMDIŞI" yazar.

### Hata durumları

- Gateway kapalı veya model zaman aşımı → ULTRON kısa bir hazır sesli cümle söyler ("Çekirdeğe ulaşamıyorum, Patron."). Bu ses önceden üretilip önbelleğe alınır.
- İnternet yok (Edge TTS çalışmıyor) → cevap altyazı olarak gösterilir, HUD'da "SES MODÜLÜ ÇEVRİMDIŞI" yazar.
- Mikrofon izni yok → başlat ekranında açık bir uyarı çıkar.

### Klasör düzeni

```
18- ULTRON/
  workspace/            ULTRON kişilik dosyaları (var)
  voice/
    sunucu.py           FastAPI/uvicorn + WebSocket + boru hattı
    stt.py  tts.py  beyin.py  vad.py
    ses_ayari.json      robotik ses parametreleri
    ornek_ses.py        ses deneme komutu
    tests/
  web/
    index.html  ultron.js  orb.js  style.css
    vendor/three/       yerel Three.js (MIT)
    LICENSE-sagar.txt
  ULTRON.bat
```

## Patron'un kararları

- Görsel = kürenin canlanması (görme yok).
- Ayar düğmesi yok, ses sohbette ayarlanır. Örnek ses kaydı verebilir.
- Önerilen tasarımı onayladı: sürekli dinleme, söz kesme, cümle cümle seslendirme, aynı ULTRON beyni.
- Hoparlörle kullanılacak (kulaklık yok).

## Hoparlörle kullanım (Patron'un kararı)

ULTRON **dizüstü hoparlöründen** konuşacak, kulaklık varsayılmıyor. Bu yüzden yankı önleme katmanlı yapılır:

1. **Tarayıcı yankı engelleme:** `echoCancellation: true`. ULTRON'un sesi aynı sekmede Web Audio ile çalınır, böylece tarayıcı bu sesi referans olarak kullanabilir.
2. **Konuşma sırasında yüksek eşik:** ULTRON konuşurken VAD eşiği yükseltilir. Söz kesme için en az ~400 ms sürekli ve güçlü konuşma gerekir. Kısa sesler ve yankı kırıntıları yok sayılır.
3. **Metin karşılaştırma:** ULTRON konuşurken duyulan söz yazıya çevrilir ve çalınan cümleyle karşılaştırılır. Büyük ölçüde örtüşüyorsa ULTRON'un kendi sesidir, atılır.
4. **Kısa bekleme:** Her cümle bittikten sonra ~300 ms boyunca mikrofon yankı kuyruğu için yok sayılır.

Kabul edilen bedel: Hoparlörde söz kesmek için kulaklığa göre biraz daha net ve uzun konuşmak gerekir. Eşikler Patron'un gerçek dizüstünde test edilip ayarlanır. Bu iş planda ayrı bir adımdır.

## Claude'un kararları (Patron kontrol etsin)

- **GPU dolu iken:** Beyin (qwen3.5:9b) video üretimiyle GPU'yu paylaşmaya devam eder, Telegram'daki gibi. Ek bir GPU yönetimi yapılmaz. Ses sunucusu `nvidia-smi` ile GPU kullanımını okur. Kullanım yüksekse HUD'da "GPU MEŞGUL — YAVAŞ YANIT" yazar. 6–8 saniye hedefi yalnızca GPU boştayken geçerlidir.
- **Hız ve beyin:** Sesli yol aynı ULTRON ajanını ve modeli kullanır. Düşünme modu zaten kapalı (`thinking: false`). Telegram'ı da etkileyen ortak OpenClaw ayarlarına, `chatCompletions` uç noktasını açmak dışında dokunulmaz. Hedef tutmazsa bu ayrı bir karar olarak Patron'a sunulur.
- **Söz kesilince hafıza:** Gateway kesilen cevabın tamamını kaydedebilir. Bunu düzeltmek için bir sonraki mesajın başına kısa bir not eklenir: "[Patron seni şu cümleden sonra kesti: '…'. Sonrasını duymadı.]".
- **Sagar'ın kodu:** GitHub `SAGAR-TAMANG/ultron-by-sagar-builds`, `main` dalı. Çekildiği andaki commit numarası `web/LICENSE-sagar.txt` içine yazılır.

## Yapan kişiye bırakılanlar

- VAD'ın tarayıcıda mı sunucuda mı çalışacağı (öneri: sunucuda Silero), eşik değerleri.
- faster-whisper model boyutu (önce `small`, hız/kalite dengesine göre).
- Ses dosya biçimi (wav/ogg) ve WebSocket mesaj şeması.
- Küre kodunun sadeleştirilmesi (Sagar'ın 1200+ sprite'ı dizüstünde ağırsa azaltılabilir).
- Testler: boru hattı parçaları (cümle bölme, markdown temizleme, ffmpeg filtre dizesi üretimi, söz kesme durum makinesi) birim testli olmalı.
