# ULTRON yetenek paketi — tasarım

## Neden

Patron ULTRON'u A'dan Z'ye kişisel asistan olarak kullanmak istiyor. OpenClaw'ın kurulu ama kullanılmayan beş yeteneği seçildi; altıncısı ULTRON'un kendisine ait: kendiliğinden konuşma.

## Kararlar (Patron, 16 Aralık 2026)

| Konu | Karar |
|---|---|
| Kendiliğinden konuşma | Uzun işler arka planda sürer; bitince ULTRON kendisi haber verir. |
| Fare ve klavye | Eklenir, ama **her eylemden önce sesli onay** ile. |
| Tarayıcı | Ayrı, giriş yapılmamış profil. Hesaplarına erişmez. |
| Derin araştırma | Raporu yardımcı (NVIDIA) yazar; sorular ve okunan kaynak metinler NVIDIA'ya gider, sohbet gitmez. |

## Hedefler

1. **Arka plan işleri ve kendiliğinden konuşma**
2. **Tarayıcı:** "YouTube'u aç, şu videoyu bul", sayfa gezme, form doldurma
3. **Derin araştırma:** çok kaynaklı, alıntılı rapor
4. **Not kasası:** Obsidian uyumlu; kararlar, kişiler, projeler
5. **ComfyUI ile görsel üretimi**
6. **Fare ve klavye ile masaüstü uygulamaları kullanma**

## Hedef olmayanlar

- Zamanlanmış hatırlatıcılar, Telegram bildirimi, Claude Code'a devretme (sonraki paket).
- Kendi giriş yapılmış Chrome profili.
- Onaysız masaüstü kontrolü.
- ComfyUI ile video üretimi (önce görsel; video aynı yoldan sonra).

## Başarısızlık sayılacak durumlar

- ULTRON, Patron'un sesli onayı olmadan bir tıklama, tuş, form gönderme ya da komut yapar.
- ULTRON kendi onay penceresine ya da OpenClaw'ın onay düğmesine tıklar.
- Arka plandaki iş biter ama haber verilmez; ya da Patron konuşurken araya girilir.
- Görsel üretimi sırasında ekran kartı belleği taşar ve ULTRON ya da video işi çöker.

## Tasarım

### 1. Arka plan işleri ve kendiliğinden konuşma (`voice/oturum.py`, `voice/gecit.py`)

- **Arka plana alma:** Söz "bitince haber ver / arka planda yap" içeriyorsa ya da iş bir arka plan aracıyla (derin araştırma, görsel üretimi) başlarsa, iş arka plana alınır. ULTRON "Başladım, bitince haber vereceğim" der ve dinlemeye / uykuya döner.
- **Ayrı oturum:** Her arka plan işi kendi OpenClaw oturumunda sürer (`agent:main:ultron-arka-<kimlik>`). Ön plandaki sohbeti engellemez; en fazla 2 arka plan işi aynı anda çalışır.
- **Haber verme:** İş bitince oturum bir **duyuru kuyruğuna** kısa rapor koyar. Duyuru ancak şu koşullarda okunur: ULTRON konuşmuyor, Patron konuşmuyor ve son sözden bu yana 1,5 sn geçti. Önünde kısa bir giriş olur: "Patron, araştırma bitti."
- **Etkinlik penceresi:** Satırlarda işin kısa adı görünür (`[araştırma] aradı …`). Üstte çalışan arka plan işlerinin sayısı yer alır.
- **Sorgu ve durdurma:**
  - "Arka planda ne var?" → çalışan işleri sayar.
  - "ULTRON, araştırmayı durdur" → adı geçen işi durdurur.
  - "ULTRON dur" → yalnızca ön plandaki işi durdurur.
- **Olay duyuruları:** Bunlar da aynı kuyruktan okunur: çekirdek koptu / geri geldi, GPU uzun süre meşguldü ve şimdi boşaldı.

### 2. Genel sesli onay geçidi (yeni OpenClaw eklentisi: `openclaw-plugin/ultron-onay`)

OpenClaw tarayıcı, masaüstü ve görsel araçları için kendi onayını sormuyor. Küçük bir yerel eklenti (`before_tool_call` kancası) şu araçlarda onay ister:

- **Masaüstü:** `computer`'ın her eylemi (ekran görüntüsü ve pencere listeleme hariç).
- **Tarayıcı:** `browser act`, yalnızca form gönderme, `evaluate` ve indirme (gezinme, arama, okuma serbest).

Onay isteği gateway'den `plugin.approval.requested` olarak gelir. ULTRON bugünkü komut onayı gibi sorar: "Şuraya tıklayayım mı: Kaydet düğmesi?" Kısa "evet" onaylar, "hayır" ya da 30 sn sessizlik reddeder.

### 3. Tarayıcı

- Mevcut `browser` eklentisi Chrome'u kullanacak şekilde ayarlanır (`browser.executablePath`), görünür pencerede (`headless:false`), ayrı `openclaw` profiliyle; JavaScript çalıştırma kapalı (`evaluateEnabled:false`).
- Tek adımlık işler (YouTube'da ara, ilk sonucu aç) yerel modelde kalır. Çok adımlı form doldurmada ULTRON zorlanırsa yardımcıyı önerir (bugünkü akış).
- Etkinlik satırları: "açtı youtube.com", "tıkladı …", "yazdı …".

### 4. Derin araştırma

- Mevcut `deep-research` eklentisi, yardımcı model izniyle kullanılır (`llm.allowModelOverride`, `llm.allowedModels`).
- "ULTRON, şunu araştır" otomatik olarak arka plan işidir. Bitince ULTRON 3–4 cümlelik özet okur.
- Raporun tamamı `ULTRON-isleri\arastirmalar\<tarih>-<konu>.md` dosyasına yazılır ve not kasasına eklenir.
- **Varsayılan bütçe:** 12 model çağrısı, 8 arama, 16 sayfa, en fazla 5 dakika.

### 5. Not kasası

- `memory-wiki` açılır. Kasa `ULTRON-isleri\kasa` klasöründe durur (Obsidian biçimi, geri bağlantılar açık).
- "ULTRON, şunu not al: …" denince not, kod tarafından `kasa\gelen\` altına Markdown dosyası olarak yazılır ve kasaya derlenir. Notu yazmayı modele bırakmayız.
- "Kasada X hakkında ne var?" → `wiki_search`.
- Araştırma raporları da kasaya girer.

### 6. ComfyUI ile görsel üretimi

- `@openclaw/comfy-provider` eklentisinin uyumlu sürümü (2026.12.11) kurulur.
- Pinokio'daki ComfyUI'yi ULTRON kendisi başlatır ve iş bitince 10 dk boşta kalırsa kapatır.
- **Ekran kartı sırası:**
  1. Video işi (`h3_runner` / `film.py`) çalışıyorsa ULTRON görseli kuyruğa alır ve "GPU video için meşgul" der.
  2. Değilse yerel modeli bellekten boşaltır, ComfyUI'yi çalıştırır, görseli üretir.
  3. Sonra yerel modeli geri yükler.
- **Varsayılan iş akışı:** Flux schnell. Bunun için iş akışının API biçiminde bir kopyası gerekir; ilk kurulumda Patron ComfyUI'de "Export (API)" ile bir kez dışa aktarır. Çözünürlük iş akışında sabittir.
- Görseller `ULTRON-isleri\gorseller\<tarih>\` altına kaydedilir ve etkinlik penceresinde gösterilir.

### 7. Fare ve klavye

- `cua-computer` yalnızca Patron'un masaüstünde, yalnızca ana ekranda çalışır.
- **Ekranı görme:** Gerekiyor. Yerel model (qwen3.5 9b) Ollama'da görme yeteneğine sahip ama OpenClaw'da "yalnız metin" olarak tanımlı; tanım `input:["text","image"]` yapılır. Yardımcı modeller ekranı göremez, bu iş yereldedir.
- **Onay:** Her eylem 2. bölümdeki onay geçidinden geçer.
- **Onay penceresini koruma:** ULTRON kendi penceresine ve OpenClaw Control UI'ye tıklayamaz. Eklenti, hedef pencere başlığı "ULTRON" ya da "OpenClaw" olan eylemleri onay sormadan reddeder.
- **Beklenti:** Windows'ta deneysel. Basit işler ("Not Defteri'ni aç, şunu yaz") hedeflenir; karmaşık uygulama kullanımı güvenilir olmayabilir.

## Uygulama sırası

1. Arka plan işleri ve kendiliğinden konuşma (diğerleri bunun üzerine kurulu)
2. Derin araştırma
3. Sesli onay geçidi eklentisi
4. Tarayıcı
5. Not kasası
6. ComfyUI
7. Fare ve klavye

Her adım kendi testleri ve canlı denemesiyle biter; bir adım çalışmazsa sonrakine geçmeden Patron'a söylenir.

## OpenClaw ayar değişiklikleri (yedek alınarak)

- `browser.executablePath`, `browser.headless:false`, `browser.evaluateEnabled:false`
- `plugins.entries.deep-research.llm.allowModelOverride: true`, `llm.allowedModels: [yardımcı modeller]`
- `memory-wiki` açılır ve yapılandırılır
- `@openclaw/comfy-provider@2026.12.11` kurulur ve yapılandırılır
- `ultron-onay` yerel eklentisi kurulur
- `cua-computer` açılır; `qwen3.5:9b` tanımına `image` girdisi eklenir

## Riskler ve bedeller

- **Bellek:** Tarayıcı yaklaşık 0,5–1 GB RAM ister; bilgisayarda 1–3 GB boş RAM var. Yavaşlama olabilir.
- **Ekran görüntüleri:** Yerel model ekran görüntüsü okudukça bağlamı hızla dolar. Uzun masaüstü işlerinde ULTRON yavaşlar.
- **Yardımcı sınırı:** NVIDIA ücretsiz katmanı araştırma sırasında sınırlara takılabilir. Rapor eksik kalırsa ULTRON bunu söyler.
- **Görsel üretimi:** Yerel modeli boşaltıp geri yüklemek her görselde yaklaşık 15–20 sn ekler.

## Claude'un kararları

- **Not kasası klasörü:** `ULTRON-isleri\kasa`. Obsidian kurulursa doğrudan açılabilir.
- **ComfyUI'yi başlatıp kapatmak** ULTRON'un işi.
- **Varsayılan iş akışı:** Flux schnell (en hızlı).
- **Arka plan sınırı:** aynı anda en fazla 2 iş.
- **Tarayıcıda serbest olanlar:** gezinme ve okuma onaysız; form gönderme ve indirme onaylı.


## Uygulama sonuçları (16 Aralık 2026)

| Özellik | Durum | Canlıda görülen |
|---|---|---|
| Arka plan + kendiliğinden konuşma | Bitti | Birim testlerle; sesli canlı deneme yapılmadı |
| Derin araştırma | Bitti | Eklentinin değerlendirme adımı hiçbir modelle (NVIDIA ve yerel) bulgu üretmedi; ULTRON toplanan kaynak alıntılarını yardımcıya özetletiyor. 58 sn'de 12 kaynaklı, işaretli özet. |
| Sesli onay geçidi | Bitti | Ajan tarayıcıda yazmak istedi → plugin.approval.requested → red → eylem yapılmadı |
| Tarayıcı | Kuruldu | Chrome açıldı, YouTube yüklendi; yerel model sonraki adımı yapmadan turu bitiriyor, yardımcı web aramasını tercih etti |
| Not kasası | Bitti | Not yazma + derleme çalışıyor; kasa araması kodda (ajan kendi başına 140 sn'de buldu) |
| Fare ve klavye | Kuruldu | Sürücü hazır (computer.status available); yerel model aracı çağırmadı. Tıklama/yazma canlı denenmedi (Patron'un masaüstü) |
| ComfyUI | Bitti | OpenClaw eklentisi yerine doğrudan ComfyUI API (karar: GPU sırası ve istem kodda). İş akışı voice/comfy/flux_schnell_api.json (GGUF Q4, 4 adım, 1024²). Türkçe istek → yardımcı çevirdi → 118 sn'de görsel (ComfyUI'yi ULTRON başlattı). İlk denemede ComfyUI RAM yetmezliğiyle çöktü; her görselden sonra /free ile modeller boşaltılıyor. |

Ek bulgular:
- OpenClaw `tools.invoke` yolu deep_research'e fazladan alan ekliyor ve şema reddediyor; eklentinin kendi `deep-research.view.v1.*` yöntemleri kullanılıyor.
- Gateway yük altında 40–60 sn'de açılıyor; ses sunucusunun bağlantı süresi 15 sn'ye çıkarıldı.
