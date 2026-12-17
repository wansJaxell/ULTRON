# ULTRON — Yerel, sesli kişisel yapay zekâ ajanı

[English](README.md) · **Türkçe**

ULTRON senin bilgisayarında çalışır. "ULTRON" dersin, ne istediğini anlatırsın ve işi **gerçekten yapar**: dosya yazar, komut çalıştırır (önce sorar), internette arar, konu araştırır, not alır, görsel üretir. Yaptığı her gerçek işlemi holografik bir arayüzde gösterir. Robotik bir sesle konuşur, ekranda parlayan kırmızı bir küre olarak yaşar.

Beyni [OpenClaw](https://openclaw.ai) ve **yerel bir model** (Ollama, varsayılan `qwen3.5:9b`). Yerel model zorlanırsa ULTRON işi ücretsiz bir bulut modeline (NVIDIA) devredebilir, **ama yalnızca sen istersen**.

![ULTRON arayüzü, uyandırma kelimesini beklerken](docs/media/ultron-idle.png)

*Bekleme hâli: canlı CPU/RAM/GPU verisi, bekleyen etkinlik penceresi (OPERATIONS), durum çubuğunda "UYKUDA — ULTRON DE".*

---

## Demo

**Canlı web araması** (gerçek hız): "Can you check the weather for London?" → ULTRON arar (OPERATIONS panelinde `aradı London weather today`) ve sesli cevap verir.

![ULTRON gerçek zamanlı web araması yaparken](docs/media/ultron-web-search.webp)

**Dürüstlük denetimi ve yardımcı** (2× hız): yerel model hiçbir iş yapmadan cevap verir → panelde **İŞLEM YOK** çıkar → ULTRON "Bu işte zorlanıyorum, Patron. Yardımcıya vereyim mi?" der → yardımcı cevabı günlük klasöre yazar (`yazdı … YRD`).

![ULTRON araçsız iddiayı yakalayıp işi yardımcıya verirken](docs/media/ultron-helper.webp)

**Tam demo (11 dk, ULTRON'un sesiyle, Türkçe ve İngilizce):** [ultron-demo.mp4](https://github.com/wansJaxell/ULTRON/releases/download/v0.1.0/ultron-demo.mp4)

### Videodaki duraklamalar hakkında

Videoda ULTRON'un cevap vermeden önce birkaç saniye, bazen çok daha uzun beklediğini ve kürenin yer yer takıldığını göreceksin. Bu tasarımdan değil, üzerinde çalıştığı donanım ve modelden kaynaklanıyor:

- **Yerel model:** 32 bin bağlamlı `qwen3.5:9b` 8 GB ekran kartını neredeyse dolduruyor, bir kısmı işlemcide çalışıyor. Bir aradan sonraki ilk cevaba modelin yüklenmesi de ekleniyor.
- **Bilgisayar:** RTX 4060 (8 GB) ve 16 GB RAM'li bir dizüstü; aynı anda ekran kartında konuşma tanıma, tarayıcıda 3B arayüz, seslendirme ve kayıt sırasında ekran kaydedici çalışıyor. Boş RAM sık sık 1 GB'ın altına düştü.
- **Bulut yardımcısı:** NVIDIA'nın ücretsiz katmanı bazı saatlerde saniyeler içinde, bazı saatlerde hiç cevap vermiyor; ULTRON her model için en fazla 45 sn bekleyip sıradakine geçiyor.

ULTRON **çalıştığı cihaza göre ayarlanması — ya da cihazın sisteme göre boyutlandırılması — gereken** bir sistem. Bu dizüstünde çözüm ya daha hafif ayarlar (daha küçük bağlam, daha küçük konuşma tanıma modeli, daha hafif arayüz) ya da daha fazla bellek (32 GB+ RAM ile çok daha hızlı bir 30B MoE modeli yerelde çalışabilir). Ayrıntılar: [Durum ve sınırlar](#durum-ve-sınırlar).

---

## Neden

Küçük yerel modeller konuşmakta iyi, iş yapmakta kötüdür. 9 milyarlık bir model kendi hâline bırakılınca hiçbir araç çağırmadan "config dosyasını oluşturuyorum, %75 bitti" der. ULTRON bu sorun üzerine kuruldu:

- **İyi duymak:** ekran kartında konuşma tanıma, kişisel sözlük, gürültü ve uydurma eleme.
- **Anlatmak değil yapmak:** her tur denetlenir; arkasında araç çağrısı olmayan iş iddiası ekranda **İŞLEM YOK** olarak işaretlenir ve bir kez yeniden denenir.
- **Her şeyi göstermek:** her araç çağrısı, kimin yaptığıyla (yerel / yardımcı) ekranda görünür.
- **Yapmadan önce sormak:** komut çalıştırma, forma yazma, indirme ve her masaüstü tıklaması için sesli "evet" gerekir.
- **Kritik işleri kodla yapmak:** not alma, not kasasında arama, araştırma ve görsel üretimi modelin kararına bırakılmaz, kod yürütür.

---

## Nasıl konuşulur

| Sen | ULTRON |
|---|---|
| "**ULTRON**" | Uyanır. Ondan önce hiçbir söze tepki vermez. |
| İşi anlatırsın, duraksayabilirsin | Söylediklerini tek mesajda biriktirir, ekranda canlı gösterir. |
| **3 sn** susarsın (ya da "**HADİ**" dersin) | İşe başlar, komut dinlemeyi bırakır. |
| (çalışırken konuşma, öksürük, televizyon) | Yok sayar, iş kesilmez. |
| "**ULTRON dur**" | O anki işi durdurur. |
| "…, **bitince haber ver**" | İşi **arka planda** başlatır (en fazla 2), bitince kendisi haber verir. |
| "… **araştır**" | Arka planda çok kaynaklı araştırma yapar, kaynaklı rapor yazar, özetini okur. |
| "**Şunu not al**: …" | Notu Obsidian uyumlu kasaya yazar (model değil, kod yazar). |
| "**Kasada** X ne var?" | Kasayı arar, bulduğu notlarla cevap verir. |
| "… **çiz**" | ComfyUI (Flux schnell) ile arka planda görsel üretir. |
| "**Yardımcını çalıştır**" | Son işi bulut yardımcısına verir. |
| "Evet" / "Hayır" | "Yardımcıya vereyim mi?" ya da "Şu komutu çalıştırayım mı?" sorusunun cevabı. |

Cevaptan sonra ULTRON 30 saniye boyunca "ULTRON" demene gerek kalmadan dinler, sonra uyur.

---

## Nasıl çalışır

### Mimari

```mermaid
flowchart TB
    subgraph Tarayici["Tarayıcı — 127.0.0.1:8765"]
        MIC["Mikrofon<br/>AudioWorklet + süzgeç"]
        HUD["Küre + arayüz<br/>etkinlik penceresi, canlı veri"]
    end

    subgraph Ses["Python ses sunucusu"]
        VAD["Konuşma algılama<br/>Silero VAD + 320 ms ön kayıt"]
        STT["Konuşma tanıma<br/>faster-whisper large-v3-turbo (GPU)<br/>yedek: CPU small"]
        SES["Oturum<br/>uyku · dikte · çalışma · soru · onay"]
        KOD["Kodla yapılan işler<br/>not · kasa araması · araştırma · görsel"]
        TTS["Robotik ses<br/>Edge TTS + ffmpeg efektleri"]
    end

    subgraph OC["OpenClaw gateway — 127.0.0.1:18789"]
        YEREL["Yerel ajan<br/>Ollama qwen3.5:9b"]
        YARDIMCI["Yardımcı ajan<br/>NVIDIA ücretsiz, yalnızca izinle"]
        GECIT["ultron-onay eklentisi<br/>sesli onay geçidi"]
        ARAC["Araçlar<br/>dosya · komut · web arama · tarayıcı · masaüstü"]
    end

    COMFY["ComfyUI<br/>Flux schnell"]
    SEARX["SearXNG<br/>yerel web arama"]

    MIC -- "16 kHz ses, WebSocket" --> VAD --> STT --> SES
    SES -- "iş başlat / durdur / onay<br/>(WebSocket v4)" --> YEREL
    SES -. "yalnızca 'evet' sonrası" .-> YARDIMCI
    YEREL --> GECIT --> ARAC
    YARDIMCI --> GECIT
    ARAC -- "araç olayları" --> SES
    SES --> KOD
    KOD --> COMFY
    ARAC --> SEARX
    SES --> TTS -- "ses + etkinlik satırları" --> HUD
```

### Konuşma durumları

```mermaid
stateDiagram-v2
    [*] --> Uyku
    Uyku --> Dikte: "ULTRON"
    Dikte --> Dikte: söz devam ediyor (birikir)
    Dikte --> Uyku: "iptal" / 30 sn hiç söz yok
    Dikte --> Calisma: 3 sn sessizlik ya da "HADİ"
    Calisma --> Onay: ajan komut çalıştırmak / tıklamak / yazmak istiyor
    Onay --> Calisma: "evet" (bir kez izin)
    Onay --> Calisma: "hayır" ya da 30 sn sessizlik (red)
    Calisma --> Soru: yerel model zorlandı ya da araçsız iş iddia etti
    Soru --> Calisma: "evet" → işi yardımcı alır
    Soru --> Dikte: "hayır"
    Calisma --> Dikte: bitti → sesli rapor
    Calisma --> Dikte: "ULTRON dur"
```

### Bir iş, baştan sona

```mermaid
sequenceDiagram
    actor P as Patron
    participant U as ULTRON
    participant A as Yerel ajan (OpenClaw)
    participant G as Onay geçidi

    P->>U: "ULTRON, bot klasöründe config.json ve bot.py oluştur, sonra çalıştır"
    Note over U: 3 sn sessizlik → çalışma modu
    U->>A: görev + klasör bilgisi
    A-->>U: araç: bot/config.json yaz
    U-->>P: ekranda: ✎ yazdı bot/config.json
    A-->>U: araç: bot/bot.py yaz
    A->>G: komut "python bot.py"
    G-->>U: onay isteniyor
    U->>P: "Şu komutu çalıştırayım mı? python bot.py"
    P->>U: "Evet"
    U->>G: bir kez izin
    A-->>U: araç sonucu + son metin
    Note over U: dürüstlük denetimi: iddialar ve araç çağrıları
    U->>P: sesli rapor: "Bitti, bot BTCUSDT yazdırdı."
```

### Güvenlik geçitleri

```mermaid
flowchart TD
    T["Ajan bir araç seçer"] --> Q{"Hangi araç?"}
    Q -- "dosya yazma / düzenleme" --> F{"Çalışma klasörünün içinde mi?"}
    F -- evet --> OK["Çalışır"]
    F -- hayır --> NO["Reddedilir"]
    Q -- "komut çalıştırma" --> V["ULTRON sesli sorar"]
    Q -- "tarayıcı: yazma, form, seçim, betik, indirme" --> V
    Q -- "masaüstü: tıklama, yazma, tuş, uygulama aç/kapat" --> W{"Hedef ULTRON ya da OpenClaw mu?"}
    W -- evet --> NO
    W -- hayır --> V
    Q -- "tarayıcı: açma, okuma, tıklama / masaüstü: ekran görüntüsü" --> OK
    V -- "kısa 'evet'" --> OK
    V -- "'hayır' / 30 sn sessizlik" --> NO
```

- **Bulut yardımcısı izni:** "yardımcını çalıştır" demedikçe ya da ULTRON'un sorusuna "evet" demedikçe hiçbir şey buluta gitmez. Yalnızca görevin metni gider; sohbetin ve notların gitmez.
- **Arka plan duyuruları** ULTRON susunca, sen konuşmuyorken, dikte edilen bir şey yokken ve 1,5 sn geçince okunur.
- **Görsel üretimi** video işin çalışırken ekran kartına dokunmaz: bekler, sonra yerel dil modelini bellekten boşaltır, üretir ve ComfyUI'nin modellerini de boşaltır.

---

## Özellikler

- **Kulak:** ekran kartında `large-v3-turbo` (uzaktan konuşmada ölçüm: kelime hatası %38 → %10, 2 sn → 0,3 sn, 1,1 GB VRAM, yerel modeli yavaşlatmıyor). Ekran kartı yoksa ya da doluysa kendiliğinden CPU'da `small`. Kendi adlarını ve terimlerini `voice/sozluk.txt` dosyasına ekleyebilirsin.
- **Etkinlik penceresi:** her araç çağrısı saatiyle, hedefiyle ve kimin yaptığıyla (YEREL / YARDIMCI).
- **Dürüstlük denetimi:** araç çağrısı olmadan "yapıyorum / yaptım" → ekranda **İŞLEM YOK**, bir yeniden deneme, sonra yardımcı önerisi.
- **Arka plan işleri ve kendiliğinden konuşma:** uzun işler kendi oturumlarında sürer; bitince ya da uzun süre meşgul kalan ekran kartı boşalınca ULTRON kendisi söze girer.
- **Derin araştırma:** OpenClaw'ın `deep-research` eklentisi kaynakları toplar; bulgu çıkaramazsa ULTRON toplanan alıntıları yardımcıya kaynak işaretleriyle özetletir. Raporlar `ULTRON-isleri/arastirmalar/` klasörüne.
- **Not kasası:** Obsidian uyumlu (`ULTRON-isleri/kasa/`, OpenClaw `memory-wiki`). Araştırma raporları da kasaya girer.
- **Görseller:** ComfyUI ile Flux schnell (GGUF Q4, 4 adım, 1024²). Türkçe istek → İngilizce istem → görsel `ULTRON-isleri/gorseller/<tarih>/` altına.
- **Tarayıcı ve masaüstü (deneysel):** hesaplarına giriş yapılmamış ayrı bir Chrome profili ve `cua-computer` ile fare/klavye kontrolü. Her riskli işlem sesli onay geçidinden geçer. 9B yerel model bunları çok adımlı işlerde henüz güvenilir kullanamıyor.
- **Hafıza klasörlerde:** her proje çalışma klasöründe kendi klasöründe; gündelik işler tarihli `gunluk/` klasörüne, bir haftadan eskiler silinir.
- **Söz kesme ve hoparlörle kullanım:** ULTRON konuşurken araya girebilirsin; katmanlı yankı önleme sayesinde kulaklık gerekmez.
- **Robotik ses:** Edge TTS (`tr-TR-AhmetNeural`) ve ffmpeg efekt zinciri (`voice/ses_ayari.json`).

---

## Gereksinimler

- Windows 10/11 (Linux/macOS'ta da çalışması beklenir, denenmedi)
- Python 3.10+, [ffmpeg](https://ffmpeg.org) (PATH'te), Chrome ya da Edge
- [OpenClaw](https://openclaw.ai) 2026.12.11+ ve [Ollama](https://ollama.com) ile bir model (örn. `qwen3.5:9b`)
- İsteğe bağlı: NVIDIA ekran kartı (yerel modelle birlikte 8 GB yeter)
- İsteğe bağlı: yardımcı için ücretsiz [NVIDIA API anahtarı](https://build.nvidia.com)
- İsteğe bağlı: Flux schnell GGUF modelleriyle [ComfyUI](https://github.com/comfyanonymous/ComfyUI), yerel web arama için [SearXNG](https://github.com/searxng/searxng)
- İnternet: seslendirme (Edge TTS) ve kullanırsan yardımcı ve web arama için

Denendiği bilgisayar: i7-13650HX, RTX 4060 Laptop 8 GB, 16 GB RAM. Tarayıcı, ComfyUI ve video işi aynı anda çalışınca 16 GB RAM sıkışık.

## Kurulum

```powershell
git clone https://github.com/wansJaxell/ULTRON.git
cd ULTRON
python -m pip install -r voice/requirements.txt
python -m pip install -r voice/requirements-gpu.txt   # isteğe bağlı: ekran kartında konuşma tanıma
python -c "from faster_whisper.utils import download_model; download_model('large-v3-turbo'); download_model('small')"
Copy-Item workspace\*.md $env:USERPROFILE\.openclaw\workspace\   # kişilik; USER.md'yi doldur
openclaw plugins install .\openclaw-eklenti\ultron-onay --link   # sesli onay geçidi
```

### Ayarlar

Varsayılanlar `voice/ultron_ayar.json` dosyasında. Bilgisayarına özel değerleri depoya girmeyen `voice/ultron_ayar.yerel.json` dosyasına yaz:

```json
{
  "calisma_klasoru": "~/Desktop/Projelerim/ULTRON-isleri",
  "sessizlik_sn": 3,
  "dinleme_sn": 30
}
```

`sessizlik_sn`: söz söyledikten sonra işin başlaması için gereken sessizlik. `dinleme_sn`: hiç söz yokken ULTRON'un uyanık kalma (ve evet/hayır bekleme) süresi.

### Yardımcı (isteğe bağlı)

`NVIDIA_API_KEY` ortam değişkenini tanımla ve `~/.openclaw/openclaw.json` dosyasına yalnızca açıkça çağrılınca kullanılan bir sağlayıcı ekle (örnek için [İngilizce README](README.md#helper-optional)). Model sırası `voice/ultron_ayar.json` içindeki `yardimci_modeller` listesi. Ücretsiz katmanda modeller zaman zaman cevap vermez; ULTRON 45 sn bekleyip sıradakine geçer ve son çalışan modeli hatırlar. Yardımcı istemiyorsan listeyi boş bırak.

## Kullanım

`ULTRON.bat` dosyasına çift tıkla. Sistem hazır olunca Chrome (yoksa Edge) ayrı bir profille tam ekran açılır. Mikrofon izni yalnızca ilk açılışta sorulur. Tam ekrandan çıkış F11, kapatma Alt+F4.

Mikrofonsuz uçtan uca deneme (sözleri sentezleyip mikrofon gibi yollar):

```powershell
python -m voice.e2e_deneme "Ultron, deneme adında bir klasörde not.txt oluştur, içine selam yaz. Hadi."
```

## Dosyalar

Dosya listesi ve görevleri için [İngilizce README'deki tabloya](README.md#project-layout) bak; dosya adları iki dilde de aynı.

## Testler

```powershell
python -m pytest voice/tests -q          # 346 test
node --test web/tests openclaw-eklenti   # örnekleme süzgeci + onay kuralları
```

## Güvenlik ve gizlilik

- Ses sunucusu yalnızca `127.0.0.1`'de dinler ve başka sitelerden gelen bağlantıları reddeder. OpenClaw anahtarı yalnızca sunucuda okunur, tarayıcıya gönderilmez.
- Sesin ve yazıya çevrilmiş hâli bilgisayarından çıkmaz. Dışarı gidenler: ULTRON'un söyleyeceği metin (Edge TTS, Microsoft), arama sorguları (SearXNG üzerinden arama motorları) ve **yalnızca senin izninle** yardımcıya devredilen görevler ile araştırma soruları ve toplanan kaynak alıntıları.
- Dosya araçları çalışma klasörüyle sınırlı. Komutlar bu sınırın dışına çıkabilir, bu yüzden her komut için sesli "evet" gerekir. Onay verdiğin komut senin kullanıcı yetkinle çalışır.
- Tarayıcı hesaplarının hiçbirine giriş yapılmamış ayrı bir profil kullanır. ULTRON kendi penceresine ve OpenClaw arayüzüne tıklayamaz.

## Durum ve sınırlar

- 9B yerel model tek adımlık işlerde iyi, ama çok adımlı tarayıcı ve masaüstü işlerinde sık sık erken duruyor. Sıradaki adım daha güçlü bir yerel model (örneğin 32 GB+ RAM ile 30B'lik bir MoE model).
- NVIDIA ücretsiz katmanı günün saatine göre değişken.
- Türkçe öncelikli: komutlar, kişilik ve arayüz metinleri Türkçe.

## Teşekkür

- Küre sahnesi ve kaplama stilleri Sagar Tamang'ın [ultron-by-sagar-builds](https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds) projesinden uyarlandı (MIT).
- [Three.js](https://threejs.org) (MIT), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Silero VAD](https://github.com/snakers4/silero-vad), [edge-tts](https://github.com/rany2/edge-tts), [OpenClaw](https://openclaw.ai), [ComfyUI](https://github.com/comfyanonymous/ComfyUI), [SearXNG](https://github.com/searxng/searxng).

## Not

Bu bir hayran projesidir; Marvel ya da Disney ile ilgisi yoktur. "ULTRON" adı yalnızca esin kaynağı olarak kullanılmıştır.

## Lisans

MIT — ayrıntılar için [LICENSE](LICENSE).
