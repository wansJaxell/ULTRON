# ULTRON iş modu, kulak ve yardımcı — tasarım

## Neden

15 Aralık 2026 sesli oturumunda ULTRON 110 mesajda tek bir araç çağırdı (bir web araması) ve "config dosyası %75 hazır" gibi ilerlemeyi uydurdu. Aynı gün yapılan kontrollü testte aynı yerel model, net tarif edilmiş üç işin üçünü de yaptı. Yani sorun modelin araç kullanamaması değil:

1. **Kulak:** Whisper `small` (CPU) uzaktan konuşmada kelimelerin %38'ini yanlış duyuyor ("yapılan dırma", "konfik dosyası"); cümleler 700 ms duraksamada bölünüyor; rastgele sesler komut sanılıyor.
2. **Mimari:** Sistem soru-cevap. Arka planda iş ve bitince haber yok; düşünürken duyulan her ses işi iptal ediyor.
3. **Denetim yok:** "Yapıyorum" sözü ile gerçekten yapılan iş karşılaştırılmıyor; Patron ne yapıldığını göremiyor.

Patron'un hedefi: bilgisayarı Siri ile konuşur gibi konuşarak yönetmek; yerel model varsayılan kalsın, bulut yalnızca yardımcı olsun.

## Hedefler

- **Kulak:** mümkün olan en iyi yerel tanıma; proje kelimelerini bilen, gürültüyü ve kendi uydurmalarını eleyen.
- **Üç mod:** UYKU ("ULTRON" denene kadar tepkisiz) → DİKTE (söz tek mesajda birikir; "HADİ" ya da 30 sn sessizlik başlatır) → ÇALIŞMA (gürültü kesmez; yalnızca "ULTRON dur" keser) → sesli rapor → 30 sn dinleme → uyku.
- **Etkinlik penceresi:** ULTRON'un gerçekten yaptığı her iş (dosya, komut, arama), hangi klasörde ve kimin (YEREL / YARDIMCI) yaptığıyla görünür.
- **Dürüstlük denetimi:** iş iddiası var, araç çağrısı yoksa bir kez yeniden denetilir; pencerede "İŞLEM YOK" görünür.
- **Yardımcı (NVIDIA ücretsiz model):** yalnızca (a) Patron "yardımcını çalıştır / yardımcıya ver" derse, (b) ULTRON zorlanınca sorup Patron "evet" derse. Hiçbir iş sorulmadan yardımcıya gitmez.
- **Gizlilik sınırı:** yardımcıya yalnızca devredilen görevin metni ve o işte okuduğu dosyalar gider; sohbet geçmişi ve notlar yerelde kalır.

## Hedef olmayanlar

- Ayar paneli (karar: yok). Model hafızasını (num_ctx) düşürmek (karar: yok).
- Çalışan işe söz ekleme ("ULTRON, şunu da ekle"): bu sürümde ULTRON "Çalışıyorum" der; iş bitince söylenir.
- Uyandırma kelimesi için ayrı model: yazıya çevrilmiş metinde "ultron" aranır.
- Kısa sorularda HADİ'siz cevap: Patron'un tarifi HADİ / 30 sn; değer `sessizlik_sn` ile sohbetten ayarlanır.

## Başarısızlık sayılacak durumlar

- ULTRON yapmadığı işi yaptım der ve bu fark edilmez.
- Bir öksürük ya da arka plan konuşması süren işi iptal eder.
- Patron onaylamadan bir iş buluta gider.
- Video üretimi sırasında ULTRON ekran kartını kilitleyip sistemi çökertir (tanıma CPU'ya düşebilmeli).

## Ölçümler (15 Aralık 2026, i7-13650HX, RTX 4060 8 GB)

Ölçüm seti: 16 Türkçe + teknik terimli cümle × 3 koşul (temiz, uzak mikrofon benzetimi, gürültülü). Set Patron'un gerçek hatalarını birebir üretti.

| Tanıma | Temiz | Uzak | Gürültülü | Süre |
|---|---|---|---|---|
| small, CPU, ışın 1 (eski) | %22,7 | %37,5 | %58,0 | 2,0 sn |
| small, CPU, ışın 5 + sözlük | %18,2 | %30,7 | %38,6 | 2,2 sn |
| large-v3-turbo, GPU, ışın 5 + sözlük | %6,8 | %10,2 | %23,9 | 0,29 sn |

GPU paylaşımı: turbo `int8_float16` 1,1 GB VRAM kullanır; yerel model (qwen3.5:9b, 32k bağlam) yanında toplam 7,4 / 8 GB; yerel modelin hızı değişmedi (21,3 → 22,7 token/sn). `float16` 2,1 GB ister ve sığmaz (tanıma 0,87 sn'ye çıkar).

Sınır: set sentetik seslerle (iki TTS sesi) üretildi; Patron'un kendi sesiyle doğrulama canlı kullanımda yapılacak.

## Yaklaşımlar (beyin düzeni)

| Yol | Artı | Eksi |
|---|---|---|
| NVIDIA ana beyin, yerel yedek | En yetenekli | Her şey buluta gider; Patron yereli tercih ediyor |
| **Yerel varsayılan + NVIDIA yardımcı, onayla** (seçilen) | Sohbet yerelde; bulut yalnızca istenince; donanım güncellenince yardımcı da yerele alınır | Devir kararında bir soru-cevap turu |
| Yalnız yerel | Tam gizli | Ucu açık, çok adımlı işte güvenilmez |

Devir kararını yerel modelin serbest araç çağrısına bırakmıyoruz (öğleden sonra tam orada başarısız oldu). Karar kodda: sesli komut ya da denetimin "zorlanıyor" hükmü + Patron'un "evet"i.

## Tasarım

### Kulak (`voice/stt.py`, `voice/vad.py`, `web/ornekleme.js`, `voice/sozluk.txt`)
- Önce GPU'da `large-v3-turbo` (`int8_float16`, ışın 5); açılamazsa ya da çalışırken hata verirse (VRAM dolu) kalıcı olarak CPU `small`.
- `voice/sozluk.txt`: satır başına bir terim; tanımaya ipucu (`hotwords`) olarak verilir.
- Parça eleme: `avg_logprob < -1.3` ya da (`no_speech_prob > 0.6` ve `avg_logprob < -0.8`); bilinen uydurma kalıplar ("Altyazı M.K." vb.).
- Ön kayıt: konuşma algılanmadan önceki 320 ms de kayda girer ("hadi"nin "h"si kırpılmaz).
- Mikrofon indirgeme: pencereli sinc alçak geçiren (63 katsayı, 7,2 kHz) + örnek seçimi; 8 kHz üstü konuşma bandına katlanmaz.

### Oturum (`voice/oturum.py`, `voice/komut.py`)
- Modlar: `sleep`, `dictate`, `work`, `confirm`. Arayüz durumları: `sleep`, `listening`, `hearing`, `thinking`, `working`, `speaking`.
- "HADİ" yalnızca sözün son kelimesiyse komuttur. Dikte sırasında tek başına "iptal" dikteyi siler.
- Sessizlik sayacı ses çerçevelerini sayar (32 ms); ULTRON konuşurken ve iş sürerken saymaz.
- Çalışırken: uyandırma kelimesi olmayan söz yok sayılır; "ULTRON dur" işi iptal eder; "ULTRON …" başka söz "Çalışıyorum" cevabı alır. Söz kesme (barge-in) yalnızca sesi keser, işi kesmez.
- Yanıt bittikten sonraki konuşma için uyandırma kelimesi gerekmez (30 sn pencere).

### Denetim (`voice/denetim.py`)
- `verdict(metin, araç sayıları)`: `ok` / `unbacked` (iş iddiası var, araç yok) / `struggle` (hata, "yapamıyorum", ya da ≥3 araç hatası ve çağrıların yarısından fazlası).
- `unbacked`: pencereye "İŞLEM YOK", bir kez sistem notuyla yeniden deneme; yine olmazsa `struggle` gibi.
- `struggle`: "Bu işte zorlanıyorum, Patron. Yardımcıya vereyim mi?" → `confirm` modu; evet → yardımcı, hayır → "Peki", anlaşılmazsa söz yeni dikte sayılır.

### Yardımcı
- Aynı OpenClaw ajanı, o tur için NVIDIA modeliyle ve ayrı oturumda (`ultron-yardimci`) çalışır; görev metni dışında bağlam gitmez.
- Yardımcının raporu sonraki yerel tura not olarak eklenir ("Yardımcı ajan şu işi yaptı…").
- Kısa "yardımcını çalıştır" (≤6 kelime) son işi devreder; uzun söz kendi görev tarifini taşır.

### Etkinlik penceresi (`voice/etkinlik.py`, `web/hud.js`)
- Sol alt panel (eski ham veri): KLASÖR satırı + son 9 işlem (saat, simge, fiil, hedef, yardımcı etiketi) + "ÇALIŞIYOR mm:ss".
- Sunucu mesajları: `activity {id, who, kind, label, target, phase, ok, time}`, `work {active, who, folder}`, `dictation {text}`, `cue {name}`.

### Gateway bağlantısı ve yetkiler
Araştırma sonucuna göre bu belgenin sonundaki "Bağlantı" bölümünde.

## Claude'un kararları

- Uyandırma/işe başlama/uyku/iptal/soru için kısa bip sesleri (ekrana bakmadan durum anlaşılsın).
- Uyku sırasında konuşma algılansa da arayüz "UYKUDA" kalır (titreme olmasın).
- Bu sürümde işe söz ekleme yok; yanlış anlaşılmış yarım iş riski yerine net "dur + yeniden anlat".
- Yardımcıya not/sohbet gitmez; bedeli: yardımcı önceki konuşmayı bilmez, görev tek başına anlaşılır olmalı.

## Bağlantı ve yetkiler (araştırma ve canlı denemelerden sonra)

- **Gateway bağlantısı (`voice/gecit.py`):** HTTP yerine gateway WebSocket'i (protokol v4, paylaşılan anahtarla; cihaz eşleştirme gerekmiyor). `chat.send` ile iş başlar ve bağlantıdan bağımsız sürer; `chat` olayları metni, `agent`/`tool` olayları araç çağrılarını taşır; `chat.abort` durdurur.
- **Oturumlar:** Yerel oturum her açılışta yenidir (`agent:main:ultron-ses-<damga>`), yardımcı oturumu her işte yenidir (`agent:main:ultron-yardimci-<kimlik>`). Neden: canlı denemede yardımcı, eski oturum hafızasına dayanıp hiçbir araç çalıştırmadan "iş zaten bitmiş" dedi. Uzun süreli bilgi OpenClaw'ın hafıza dosyalarında kalır.
- **Klasör sınırı:** Oturumlar `cwd = çalışma klasörü`, `permissionMode = guarded` ile açılır; dosya araçları klasör dışına yazamaz.
- **Komut onayı:** Bağlantı `exec-approvals` yeteneğini bildirir; gateway `exec.approval.requested` gönderir, oturum `approve` moduna geçip sesli sorar, kısa "evet" `allow-once`, "hayır" ya da 30 sn sessizlik `deny` olur. Uzun bir cümlenin içindeki "tamam" onay sayılmaz (en fazla 5 kelime).
- **Yardımcı modeli:** OpenClaw'da yalnızca açıkça çağrılınca kullanılan ayrı sağlayıcı (`nvidia-yardimci`); kapalı duran NVIDIA eklentisine dokunulmadı, varsayılan model yerel kaldı. Modeller sırayla denenir; iş başlamadan 45 sn susan ya da hata veren atlanır (ekranda UYARI), iş başladıktan sonra hata olursa başka modele baştan yaptırılmaz. Son çalışan model `voice/.yardimci_son` dosyasında hatırlanır.
- **Araç çalıştırmayan yardımcı:** Devredilen iş araç gerektirir; yardımcı araçsız "bitti" derse ekranda İŞLEM YOK görünür ve ULTRON "yardımcı hiçbir işlem yapmadı" der.

### Canlı deneme sonuçları (15 Aralık 2026)

- Yerel model, sesle: "Ultron, … not.txt oluştur … Hadi." → dosya yazıldı, etkinlik satırları geldi, sesli rapor; söz bitişinden ilk sese 8,7 sn.
- Yardımcı, sesle: iki model cevap vermedi (atlandı), üçüncüsü iki dosyayı yazdı, `python betik.py` için sesli onay istedi, "Evet" ile çalıştırdı ve doğru rapor verdi.
- NVIDIA ücretsiz katman aynı gün içinde değişken: öğleden sonra `qwen4-35b-a3b` 0,9 sn'de cevap verirken akşam 150 sn'de cevap vermedi; `nemotron-3.5-lightning` 11 sn'de cevap verdi.
- Denenemeyenler: gerçek mikrofon ve hoparlörle kullanım (yankı, söz kesme, uyandırma kelimesinin gerçek sesle tanınması) ve `ULTRON.bat` ile tam ekran açılış. Bunlar Patron'un bilgisayarında, kendi sesiyle denenecek.
