# ULTRON HUD — tasarım (kısa)

## Amaç

Patron mevcut arayüzü zayıf buldu. Kırmızı kalacak ama "komuta merkezi" hissi verecek: ortada mevcut kırmızı halka küre, etrafında dönen **3 dikey yörünge**, kenarlarda referans görseldeki gibi çerçeveli paneller. Panellerdeki yazı ve şemalar süs değil, **anlık gerçek veriyi** gösterir. Uygulama açılınca doğrudan, tam ekran ve düğmesiz çalışır.

## Hedefler

- Ortada mevcut küre (orb.js), etrafında farklı açılarda duran 3 dikey yörünge halkası. Her halkada parlayan bir uydu düğüm. Dönüş hızı duruma, parlaklık ses seviyesine bağlı.
- Sol ve sağ sütunda çerçeveli paneller, alt ortada durum/altyazı çubuğu, köşe çerçeveleri.
- Gerçek veriler:
  - Sistem: CPU %, RAM, GPU %, VRAM (saniyede bir sunucudan).
  - Ses: mikrofon dalga formu (canlı), ULTRON çıkış spektrumu (canlı).
  - Konuşma ölçümleri: son yazıya çevirme süresi, düşünme süresi (ilk sese kadar), son 10 turun gecikme çubukları.
  - Çekirdek: model adı, çekirdek/ses modülü çevrim durumu, çalışma süresi, saat.
  - Ham veri sütunu: mikrofon örneklerinin hex dökümü (gerçek bayt).
  - Sinir ağı şeması: düğümler duruma göre ateşlenir (düşünürken yoğun).
- `ULTRON.bat`: sunucu küçültülmüş başlar, port hazır olunca Chrome (yoksa Edge) ayrı profille, uygulama modunda, tam ekran açılır. Sayfa kendiliğinden dinlemeye başlar. Mikrofon izni yalnızca ilk açılışta sorulur.

## Hedef olmayanlar

- Yüz görseli yok (telif). Yüz/el animasyonu yok.
- Ayar paneli yok (önceki karar).
- Model hafızası (num_ctx) değişmez — Patron'un kararı.

## Yaklaşımlar

| Yol | Artı | Eksi |
|---|---|---|
| **A. Mevcut Three.js küre + HTML/Canvas2D paneller** (seçilen) | Küre korunur; paneller hafif, keskin yazı; gerçek veriye kolay bağlanır | Paneller elle çizilir |
| B. Her şeyi tek WebGL sahnesinde | Tek render döngüsü | Yazı bulanık, panel düzeni zor |
| C. Hazır görsel/video arka plan + üstüne veri | Hızlı "güzel" görünüm | Veri görselle hizalanmaz, telif/üretim bağımlılığı |

## Mimari

- **Sunucu:** `voice/telemetri.py` — `snapshot()` → `{cpu, ram_used_gb, ram_total_gb, gpu, vram_used_gb, vram_total_gb}` (psutil + nvidia-smi; hata olursa alan `null`). WebSocket bağlantısı başına 1 Hz `{"type":"telemetry", ...}`. Model adı `beyin.load_gateway` ile aynı dosyadan (`agents.defaults.model.primary`), `hello` cevabında `{"type":"info","model":...}`.
- **Oturum:** her turda `{"type":"metrics","stt_ms","first_audio_ms"}` (yazıya çevirme süresi; transcript'ten ilk sese kadar süre).
- **İstemci:** `web/hud.js` — panelleri Canvas2D ile çizer, `requestAnimationFrame` ile 30 fps'e sınırlı; `ultron.js` mesajları HUD'a iletir.
- **Küre:** `orb.js` içine `orbitRings` grubu (3 dikey halka, Y ekseni etrafında 0°/60°/120°).

## Claude'un kararları

- Panel başlıkları referanstaki gibi İngilizce (CORE SYSTEM, NEURAL LINK…), altyazı ve durum Türkçe.
- Tam ekrandan çıkış F11, kapatma Alt+F4.
- psutil yeni bağımlılık olarak eklenir (küçük, saf tekerlek).
