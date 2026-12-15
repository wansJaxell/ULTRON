# ULTRON — Yerel, sesli kişisel yapay zekâ asistanı

Bilgisayarında çalışan, onu sürekli dinleyip **robotik bir sesle** cevap veren, ekranda **holografik bir küre** olarak yaşayan kişisel asistan. Beyni [OpenClaw](https://openclaw.ai) + yerel bir model (Ollama), konuşmayı yazıya çevirme işlemcide çalışır.

> *English: A local, voice-first personal AI assistant with a holographic orb UI. Always-listening with barge-in and speaker echo handling, CPU speech-to-text (faster-whisper), OpenClaw + Ollama as the brain, robotic voice via Edge TTS + ffmpeg. Turkish-first.*

## Özellikler

- **Sürekli dinleme:** Bir kez başlatırsın, konuşmayı bıraktığında ULTRON cevaplar. Uyandırma kelimesi yok.
- **Söz kesme:** ULTRON konuşurken araya girersen susar ve seni dinler. Bir sonraki cevabında nerede kesildiğini bilir.
- **Hoparlörle kullanım:** Kulaklık gerekmez. Kendi sesini duyup kendine cevap vermemesi için katmanlı yankı önleme var: tarayıcı yankı engelleme, konuşurken yüksek eşik, duyulan metni söylenenle karşılaştırma, cümle sonrası kısa sağırlık.
- **Cümle cümle seslendirme:** Cevabın tamamını beklemez, ilk cümle hazır olunca konuşmaya başlar.
- **Robotik ses:** Edge TTS (`tr-TR-AhmetNeural`) + ffmpeg efekt zinciri (perde, halka modülasyonu, flanger, yankı). Ayarlar `voice/ses_ayari.json` dosyasında.
- **Holografik küre:** Three.js. Dinliyor, duyuyor, düşünüyor ve konuşuyor hâlleri; konuşurken sesle nabız gibi atar.
- **GPU dostu:** Yazıya çevirme işlemcide (int8) çalışır, GPU yalnızca dil modeline kalır. GPU meşgulse ekranda uyarı çıkar.
- **Kişilik:** `workspace/` klasöründe ULTRON'un ruhu (`SOUL.md`), kimliği ve çalışma kuralları.

## Gereksinimler

- Windows 10/11 (Linux/macOS'ta da çalışması beklenir, denenmedi)
- Python 3.10+
- [ffmpeg](https://ffmpeg.org) (PATH'te)
- [OpenClaw](https://openclaw.ai) + [Ollama](https://ollama.com) ve bir model (örn. `qwen3.5:9b`)
- Chrome veya Edge
- İnternet: yalnızca Edge TTS için (metin seslendirme için Microsoft'a gider)

## Kurulum

```powershell
git clone https://github.com/wansJaxell/ULTRON.git
cd ULTRON
python -m pip install -r voice/requirements.txt
```

OpenClaw'da sesli arayüzün bağlanacağı uç noktayı aç (yalnızca yerel erişim):

```powershell
openclaw config set gateway.http.endpoints.chatCompletions.enabled true
```

Kişiliği OpenClaw'a kopyala (`USER.md` dosyasını kendine göre doldur):

```powershell
Copy-Item workspace\*.md $env:USERPROFILE\.openclaw\workspace\
```

İlk çalıştırmada faster-whisper `small` modeli (~480 MB) Hugging Face'ten indirilir. `ULTRON.bat` sonraki açılışlarda çevrimdışı modda çalışır, ilk kez çalıştırmadan önce modeli indirmek için:

```powershell
python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
```

## Kullanım

`ULTRON.bat` dosyasına çift tıkla. Sistem hazır olunca Chrome (yoksa Edge) ayrı bir profille, tam ekran uygulama modunda açılır ve ULTRON doğrudan dinlemeye başlar. Mikrofon izni yalnızca ilk açılışta sorulur. Tam ekrandan çıkış F11, kapatma Alt+F4.

Ekranda ortada küre ve etrafında dönen üç dikey yörünge, kenarlarda canlı paneller var: CPU/RAM ve GPU/VRAM grafikleri, mikrofon dalga formu, ULTRON'un ses spektrumu, ham PCM akışı, durumla ateşlenen sinir ağı şeması ve her turun gecikme ölçümleri.

Farklı bir Python kullanıyorsan: `set ULTRON_PYTHON=C:\yol\python.exe`

### Sesi ayarlamak

```powershell
python voice/ornek_ses.py "Buradayım, Patron. Sistemler çevrimiçi." --ham
```

`voice/ornekler/` içine robotik ve ham iki örnek yazar. `voice/ses_ayari.json` dosyasını değiştirip tekrar dinle.

### Mikrofonsuz uçtan uca deneme

Sunucu açıkken:

```powershell
python -m voice.e2e_deneme "Kendini bir cümleyle tanıt."
```

## Mimari

```
Tarayıcı (127.0.0.1:8765)          Python ses sunucusu                OpenClaw gateway (127.0.0.1:18789)
küre + HUD (Three.js)    ◄─ WS ─►  Silero VAD → faster-whisper   ─►   /v1/chat/completions (SSE)
mikrofon (AudioWorklet)            cümle böl → Edge TTS → ffmpeg ◄─   ULTRON ajanı (Ollama)
```

| Dosya | Görev |
|---|---|
| `voice/sunucu.py` | Starlette sunucusu, WebSocket, yalnızca kendi sayfasından bağlantı kabul eder |
| `voice/oturum.py` | Dinle, düşün, konuş döngüsü; söz kesme, yankı, hata yolları |
| `voice/vad.py` | Konuşma başı/sonu tespiti ve hoparlör yankısı kuralları |
| `voice/stt.py` | CPU'da Türkçe yazıya çevirme |
| `voice/telemetri.py` | HUD için canlı sistem verisi (CPU, RAM, GPU, VRAM, model adı) |
| `voice/beyin.py` | OpenClaw akış istemcisi (token tarayıcıya asla gitmez) |
| `voice/metin.py` | Cümle bölme, markdown/kod temizliği, yankı karşılaştırması |
| `voice/tts.py`, `voice/efekt.py` | Edge TTS ve robotik efekt zinciri |
| `web/` | Sayfa, küre, mikrofon işlemcisi |
| `workspace/` | ULTRON kişilik dosyaları (OpenClaw workspace) |
| `docs/superpowers/` | Tasarım belgesi ve uygulama planı |

## Testler

```powershell
python -m pytest voice/tests -q            # hızlı testler
python -m pytest voice/tests -q -m slow    # gerçek modelle yazıya çevirme testi
```

## Güvenlik ve gizlilik

- Sunucu yalnızca `127.0.0.1`'de dinler ve başka sitelerden gelen WebSocket bağlantılarını reddeder.
- OpenClaw token'ı yalnızca sunucuda `~/.openclaw/openclaw.json` dosyasından okunur, tarayıcıya gönderilen her mesajdan maskelenir.
- Ses ve konuşma metni bilgisayarından çıkmaz. **Tek istisna:** ULTRON'un söyleyeceği metin seslendirilmek için Microsoft Edge TTS'e gider.

## Teşekkür

- Küre sahnesi ve kaplama stilleri, Sagar Tamang'ın [ultron-by-sagar-builds](https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds) projesinden uyarlandı (MIT).
- [Three.js](https://threejs.org) (MIT), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Silero VAD](https://github.com/snakers4/silero-vad), [edge-tts](https://github.com/rany2/edge-tts), [OpenClaw](https://openclaw.ai).

## Not

Bu bir hayran projesidir; Marvel veya Disney ile bir ilgisi yoktur. "ULTRON" adı yalnızca esin kaynağı olarak kullanılmıştır.

## Lisans

MIT. Ayrıntılar için [LICENSE](LICENSE).
