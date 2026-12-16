# ULTRON — Yerel, sesli kişisel yapay zekâ asistanı

Bilgisayarında çalışan, "ULTRON" deyince uyanan, söylediğin işi **gerçekten yapan** ve ne yaptığını ekranda gösteren kişisel asistan. Robotik bir sesle konuşur, ekranda holografik bir küre olarak yaşar. Beyni [OpenClaw](https://openclaw.ai) + yerel bir model (Ollama); zorlandığında, sen izin verirsen ücretsiz bir bulut modelini yardımcı olarak kullanır.

> *English: A local, voice-first personal AI agent with a holographic HUD. Wake word, dictation ("HADİ" = go), a work mode that noise cannot interrupt, a live activity panel of real tool calls, an honesty check that catches "I did it" claims with no tool call behind them, spoken approval for shell commands, and an opt-in cloud helper. GPU speech-to-text (faster-whisper large-v3-turbo), OpenClaw + Ollama as the brain, robotic voice via Edge TTS + ffmpeg. Turkish-first.*

## Nasıl konuşulur

| Sen | ULTRON |
|---|---|
| "**ULTRON**" | Uyanır, dinlemeye başlar. Ondan önce hiçbir söze tepki vermez. |
| İşi anlatırsın, duraksayabilirsin | Söylediklerini tek mesajda biriktirir, ekranda canlı gösterir. |
| 3 sn susarsın (ya da beklemeden "**HADİ**" dersin) | İşe başlar. Dinlemeyi kapatır. |
| (çalışırken konuşma, öksürük, televizyon) | Yok sayar; iş kesilmez. |
| "**ULTRON dur**" | İşi durdurur. |
| "Yardımcını çalıştır" / "Bu işi yardımcıya ver … hadi" | İşi yardımcı (bulut) modele verir. |
| "Evet" / "Hayır" | ULTRON'un sorusuna cevap: "Yardımcıya vereyim mi?", "Şu komutu çalıştırayım mı?" |
| Dikte sırasında tek başına "iptal" | Söylenenleri siler, uykuya döner. |

| "…, **bitince haber ver**" / "**arka planda** …" | İşi arka planda başlatır (en fazla 2); sen başka şeyler konuşabilirsin, bitince kendisi haber verir. |
| "Arka planda ne var?" / "araştırmayı durdur" | Çalışan arka plan işlerini sayar / adı geçeni durdurur. |
| "… **araştır**" | Derin araştırma: kaynakları tarar, kaynaklı rapor yazar (`arastirmalar/`), bitince özetini okur. |
| "… **çiz**" / "… görseli üret" | ComfyUI ile görsel üretir (Flux schnell), `gorseller/<tarih>/` altına kaydeder. Video işin çalışıyorsa sırada bekler. |
| "Şunu **not al**: …" / "kasaya yaz: …" | Notu not kasasına (`kasa/`, Obsidian uyumlu) yazar. |
| "**Kasada** X hakkında ne var?" | Kasayı arar, bulunan notlarla cevap verir. |

İş bitince ULTRON kısa bir sesli rapor verir ve 30 saniye boyunca "ULTRON" demene gerek kalmadan seni dinler; ses gelmezse uyur.

## Özellikler

- **Kulak:** Konuşma tanıma ekran kartında `large-v3-turbo` ile çalışır (ölçüm: uzaktan konuşmada kelime hatası %38 → %10, 0,3 sn; 1,1 GB VRAM). Ekran kartı yoksa ya da doluysa kendiliğinden CPU'daki küçük modele döner. `voice/sozluk.txt` dosyasına kendi proje adlarını ve terimlerini ekleyebilirsin. Gürültü ve Whisper'ın bilinen uydurmaları ("Altyazı M.K.") elenir.
- **Etkinlik penceresi:** ULTRON'un çalıştırdığı her araç (dosya yazma, komut, arama) saatiyle, hedefiyle ve kimin yaptığıyla (yerel / yardımcı) ekranda görünür.
- **Dürüstlük denetimi:** ULTRON "yapıyorum / oluşturdum" deyip hiçbir araç çalıştırmadıysa ekranda **İŞLEM YOK** görünür ve bir kez yeniden denetilir. Yine olmazsa ya da zorlanıyorsa sana sorar: "Yardımcıya vereyim mi?"
- **Yardımcı yalnızca izinle:** Hiçbir iş sen söylemeden ya da "evet" demeden buluta gitmez. Yardımcıya yalnızca görevin metni ve o işte okuduğu dosyalar gider; sohbetin yerelde kalır. Yardımcı modeller sırayla denenir; cevap vermeyen atlanır ve bu ekranda görünür.
- **Çalışma klasörü ve komut onayı:** Dosya araçları yalnızca çalışma klasörünün içinde yazabilir. ULTRON bir komut çalıştırmak isterse önce sesli sorar; cevap gelmezse çalıştırmaz.
- **Söz kesme ve hoparlörle kullanım:** ULTRON konuşurken araya girersen susar. Kendi sesini duyup kendine cevap vermemesi için katmanlı yankı önleme vardır; kulaklık gerekmez.
- **Kendiliğinden konuşma:** Arka plandaki iş bitince, sen konuşmuyorken araya girer; uzun süre meşgul olan ekran kartı boşalınca haber verir.
- **Tarayıcı ve masaüstü (deneysel):** Ayrı, giriş yapılmamış bir Chrome profili ve fare/klavye kontrolü. `openclaw-eklenti/ultron-onay` eklentisi yazma, form, betik, indirme ve her masaüstü tıklaması/tuşu için sesli onay ister; ULTRON kendi penceresine ve OpenClaw arayüzüne dokunamaz. Yerel 9B model bu araçları çok adımlı işlerde henüz güvenilir kullanamıyor.
- **Robotik ses:** Edge TTS (`tr-TR-AhmetNeural`) + ffmpeg efekt zinciri. Ayarlar `voice/ses_ayari.json` dosyasında.
- **Holografik HUD:** Three.js küre ve üç dikey yörünge; CPU/RAM, GPU/VRAM, mikrofon dalga formu, ses spektrumu ve gecikme ölçümleri canlıdır.
- **Kişilik:** `workspace/` klasöründe ULTRON'un ruhu (`SOUL.md`), kimliği ve çalışma kuralları.

## Gereksinimler

- Windows 10/11 (Linux/macOS'ta da çalışması beklenir, denenmedi)
- Python 3.10+, [ffmpeg](https://ffmpeg.org) (PATH'te), Chrome veya Edge
- [OpenClaw](https://openclaw.ai) 2026.12.11+ ve [Ollama](https://ollama.com) ile bir model (örn. `qwen3.5:9b`)
- İsteğe bağlı: NVIDIA ekran kartı (iyi konuşma tanıma için; yerel modelle birlikte 8 GB yeter)
- İsteğe bağlı: ücretsiz [NVIDIA API anahtarı](https://build.nvidia.com) (yardımcı için)
- İnternet: seslendirme (Edge TTS) ve kullanırsan yardımcı için

## Kurulum

```powershell
git clone https://github.com/wansJaxell/ULTRON.git
cd ULTRON
python -m pip install -r voice/requirements.txt
```

Konuşma tanımayı ekran kartında çalıştırmak için (isteğe bağlı, ~1 GB):

```powershell
python -m pip install -r voice/requirements-gpu.txt
```

Tanıma modellerini bir kez indir (`ULTRON.bat` sonrasında çevrimdışı modda çalışır):

```powershell
python -c "from faster_whisper.utils import download_model; download_model('large-v3-turbo'); download_model('small')"
```

Kişiliği OpenClaw'a kopyala (`USER.md` dosyasını kendine göre doldur):

```powershell
Copy-Item workspace\*.md $env:USERPROFILE\.openclaw\workspace\
```

### Ayarlar

`voice/ultron_ayar.json` varsayılanları taşır. Kendi bilgisayarına özel değerleri, depoya girmeyen `voice/ultron_ayar.yerel.json` dosyasına yaz:

```json
{
  "calisma_klasoru": "~/Desktop/Projelerim/ULTRON-isleri",
  "sessizlik_sn": 3
}
```

### Yardımcı (isteğe bağlı)

`NVIDIA_API_KEY` ortam değişkenini tanımla ve OpenClaw ayarına (`~/.openclaw/openclaw.json`) yalnızca açıkça çağrılınca kullanılan bir sağlayıcı ekle:

```json5
{
  models: {
    providers: {
      "nvidia-yardimci": {
        baseUrl: "https://integrate.api.nvidia.com/v1",
        api: "openai-completions",
        apiKey: "NVIDIA_API_KEY",
        timeoutSeconds: 300,
        models: [
          { id: "qwen/qwen4-35b-a3b", name: "Yardımcı (Qwen4 35B)", input: ["text"] },
          { id: "nvidia/nemotron-3-ultra-550b-a55b", name: "Yardımcı (Nemotron 3 Ultra)", input: ["text"] },
          { id: "nvidia/nemotron-3.5-lightning-30b-a3b", name: "Yardımcı (Nemotron 3.5 Lightning)", input: ["text"] },
        ],
      },
    },
  },
}
```

Model sırası `ultron_ayar.json` içindeki `yardimci_modeller` listesidir. Ücretsiz katmanda modeller saatine göre cevap vermeyebilir; ULTRON 45 saniye bekleyip sıradakine geçer ve son çalışan modeli hatırlar. Yardımcıyı hiç istemiyorsan listeyi boş bırak.

## Kullanım

`ULTRON.bat` dosyasına çift tıkla. Sistem hazır olunca Chrome (yoksa Edge) ayrı bir profille tam ekran açılır. Mikrofon izni yalnızca ilk açılışta sorulur. Tam ekrandan çıkış F11, kapatma Alt+F4.

Mikrofonsuz uçtan uca deneme (sunucu açıkken; sözleri sentezleyip mikrofon gibi yollar):

```powershell
python -m voice.e2e_deneme "Ultron, deneme adında bir klasörde not.txt oluştur, içine selam yaz. Hadi."
```

Sesi ayarlamak için `voice/ses_ayari.json` dosyasını değiştir ve örnek üret:

```powershell
python voice/ornek_ses.py "Buradayım, Patron. Sistemler çevrimiçi." --ham
```

## Mimari

```
Tarayıcı (127.0.0.1:8765)            Python ses sunucusu                       OpenClaw gateway (127.0.0.1:18789)
küre + HUD + etkinlik      ◄─ WS ─►  kulak → oturum (uyku/dikte/iş/onay)  ◄─ WS ─►  yerel ajan (Ollama)
mikrofon (AudioWorklet)              seslendirme (Edge TTS → ffmpeg)                yardımcı ajan (bulut, izinle)
```

| Dosya | Görev |
|---|---|
| `voice/sunucu.py` | Starlette sunucusu, tarayıcı WebSocket'i, canlı sistem verisi |
| `voice/oturum.py` | Uyku → dikte → çalışma → rapor; yardımcı ve komut onayı akışları |
| `voice/komut.py` | Sesli komutlar: ULTRON, HADİ, dur, iptal, yardımcı, evet/hayır |
| `voice/gecit.py` | OpenClaw gateway bağlantısı: iş başlatma, araç olayları, durdurma, onay, yardımcı model sırası |
| `voice/denetim.py` | Dürüstlük denetimi: iddia var mı, araç çalıştı mı, zorlanıyor mu |
| `voice/etkinlik.py` | Araç çağrılarını etkinlik satırlarına çevirir |
| `voice/stt.py`, `voice/vad.py` | Konuşma tanıma (GPU → CPU yedeği), konuşma başı/sonu ve yankı kuralları |
| `voice/metin.py` | Cümle bölme, markdown/kod/dosya yolu temizliği, yankı karşılaştırması |
| `voice/tts.py`, `voice/efekt.py` | Edge TTS ve robotik efekt zinciri |
| `voice/ayar.py`, `voice/telemetri.py` | Ayar dosyaları; CPU, RAM, GPU verisi |
| `web/` | Sayfa, küre, HUD, mikrofon işleyicisi ve örnekleme süzgeci |
| `workspace/` | ULTRON kişilik dosyaları (OpenClaw workspace) |
| `docs/superpowers/` | Tasarım belgeleri |

## Testler

```powershell
python -m pytest voice/tests -q            # hızlı testler
python -m pytest voice/tests -q -m slow    # gerçek modelle tanıma testi
node --test web/tests                      # mikrofon örnekleme süzgeci
```

## Güvenlik ve gizlilik

- Ses sunucusu yalnızca `127.0.0.1`'de dinler ve başka sitelerden gelen bağlantıları reddeder. OpenClaw anahtarı yalnızca sunucuda okunur; tarayıcıya giden her mesajdan maskelenir.
- Sesin ve yazıya çevrilmiş hâli bilgisayarından çıkmaz. Dışarı gidenler: ULTRON'un söyleyeceği metin (Edge TTS, Microsoft), arama sorguları (kullandığın arama sağlayıcısı) ve **yalnızca sen izin verince** yardımcıya devredilen görev ile o işte okunan dosyalar.
- Dosya araçları çalışma klasörüyle sınırlıdır. Komutlar bu sınırın dışında çalışabilir; bu yüzden her komut için sesli onay istenir. Onay verdiğin komut bilgisayarında senin yetkinle çalışır.

## Teşekkür

- Küre sahnesi ve kaplama stilleri, Sagar Tamang'ın [ultron-by-sagar-builds](https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds) projesinden uyarlandı (MIT).
- [Three.js](https://threejs.org) (MIT), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Silero VAD](https://github.com/snakers4/silero-vad), [edge-tts](https://github.com/rany2/edge-tts), [OpenClaw](https://openclaw.ai).

## Not

Bu bir hayran projesidir; Marvel veya Disney ile bir ilgisi yoktur. "ULTRON" adı yalnızca esin kaynağı olarak kullanılmıştır.

## Lisans

MIT. Ayrıntılar için [LICENSE](LICENSE).
