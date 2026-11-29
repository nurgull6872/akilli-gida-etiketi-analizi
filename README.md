# Akıllı Gıda Etiketi Analizi

> **Durum: Devam ediyor.** Veri hazırlama ve sızıntısız veri bölme aşamaları tamamlandı. Model aşamaları sırada.

Ambalajın arkasındaki içindekiler listesi küçük puntoyla yazılır, E-kodlu katkı maddeleri anlaşılmaz, alerjen uyarıları gözden kaçabilir. Bu projede bir ürünün içindekiler metni ve ambalaj görsellerinden yola çıkarak:

1. **Nutri-Score** sınıfını (a–e) tahmin eden,
2. **alerjenleri ve katkı maddelerini** çıkaran,
3. sonucu **sade Türkçe** ile açıklayan,
4. tek komutla ayağa kalkan bir **servis** olarak çalışan

uçtan uca bir sistem kuruyorum. Projenin odağı Türkiye pazarındaki ürünler.

## Hedeflenen uygulama (konsept)

![Akıllı Gıda Etiketi uygulama akışı: Tara, Analiz et, Açıkla](docs/uygulama-akisi.svg)

> Bu görsel, proje tamamlandığında ulaşmak istediğim kullanıcı deneyimini gösteren bir **konsept tasarım**. Uygulama henüz geliştirilmedi. Ürün ve değerler örnek amaçlı.

| Adım | Kullanıcı ne yapıyor? | Arkada çalışan bileşen |
|---|---|---|
| **1. Tara** | Barkodu okutuyor, ürün adını yazıyor ya da etiketin fotoğrafını çekiyor | Open Food Facts'te arama, etiket fotoğrafından OCR ile içindekiler metni çıkarma |
| **2. Analiz et** | Nutri-Score tahminini, besin değerlerini, alerjenleri ve katkı maddelerini görüyor | Nutri-Score sınıflandırma modeli, alerjen ve katkı maddesi çıkarımı |
| **3. Açıkla** | Ürünün kendisi için uygun olup olmadığını sade Türkçe bir özetle öğreniyor | Büyük dil modeliyle açıklama üretme, vegan ve glutensiz uygunluk kontrolü |

| | |
|---|---|
| **Veri** | [Open Food Facts](https://world.openfoodfacts.org/data) (~4,9 milyon ürün, ODbL lisansı) |
| **Kapsam** | 17.316 Türkiye ürünü (5.276 Türkiye etiketli + 12.040 Türk barkodlu) + eğitim ve karşılaştırma için 420.665 Avrupa ürünlük havuz (deneylerde kullanılan miktar ayarlanabilir). Sayılar 28 Kasım 2026 dökümüne göre |
| **Birincil ölçüt** | Makro-F1 (Nutri-Score sınıfları dengesiz) |
| **Ortam** | Python 3.12+, DuckDB, pandas, scikit-learn, lingua. Her şey yerel bilgisayarda çalışır |

## Depo içeriği

| Dosya | İçerik |
|---|---|
| `src/gida/veri/` | Veri hattı: indirme, Parquet'e çevirme, veri kümesini oluşturma, dil tespiti, bölme |
| `tests/` | Veri kümesi, bölme ve dil tespiti testleri |
| `notebooks/01_veri_hazirlama.ipynb` | Veri hattının ilk yarısını çalıştırır ve veriyi keşfeder: sütun doluluğu, Türkiye etiket varyantları, eleme tablosu |
| `notebooks/02_dil_ve_bolme.ipynb` | Dil tespiti ve bölmelerin sonuçlarını inceler: dil dağılımı, elle doğrulama, sızıntı kontrolleri |
| `data/kaynak.json` | Kullanılan Open Food Facts dökümünün indirme tarihi ve SHA-256 özeti |
| `data/dil_dogrulama_etiketli.csv` | Dil tespitini elle kontrol etmek için her gruptan 20 olmak üzere etiketlenmiş 60 örnek |
| `reports/` | Veri hattının ürettiği özet tablolar |

## Şimdiye kadar yapılanlar

### 1. Büyük veriyi belleğe yüklemeden işlemek
Open Food Facts dökümü sıkıştırılmış hâliyle ~1,5 GB, açık hâliyle ~14 GB ve 211 sütun. Bu dosyayı pandas ile belleğe yüklemek yerine **DuckDB** ile bir kez sütun bazlı **Parquet**'e çevirdim. Sonraki bütün sorgular dakikalar yerine saniyeler sürüyor. Sütun seçmeden önce 211 sütunun hepsi için doluluk oranını (tüm veri ve Türkiye ürünleri ayrı ayrı) tek taramada hesapladım.

### 2. Türkiye ürünlerini doğru bulmak
- Ülke etiketi olarak yalnızca `en:turkey` aranınca **601 ürünün kaçtığını** fark ettim. Ülkenin uluslararası adı 2022'de değiştiği için veritabanında `en:turkiye` diye ikinci bir etiket oluşmuş.
- Ülke etiketi olmayan Türk ürünlerini yakalamak için **GS1 barkod öneklerini (868/869)** kullandım. Bu ürünlerin çoğu Fransa, Almanya ve Irak'ta kayıtlı **ihracat ürünleri** çıktı. Etiketleri farklı dillerde olduğu için bunları ayrı bir grup (`TR_barkod`) olarak tuttum.

### 3. Etiket sızıntısını baştan önlemek
Nutri-Score, besin değerlerinden (`*_100g`) doğrudan hesaplanıyor. Bu sütunları model girdisi yapmak, modele cevabı vermek demek. Bu yüzden hangi sütunun girdi, hangisinin yalnızca analiz amaçlı olduğunu veri hazırlama aşamasında açıkça ayırdım.

### 4. Kendi hatalarımı yakalayan kontroller
- DuckDB'deki `USING SAMPLE`, `WHERE` filtresinden **önce** çalışıyor. İlk denemede 28.300 Avrupa ürünü yerine yalnızca 1.931 ürün geldi. Seçimi tohum değerli bir sıralamayla (`ORDER BY md5(code || '-42')`) yeniden yazdım. Sonuç rastgele ama her çalıştırmada aynı.
- Tekrarlanan barkodlar seçimden sonra silinince örnek sayısı hedefin altına düşüyordu. Tekilleştirmeyi seçimden önceye aldım.
- Veri kümesi her oluşturulduğunda otomatik olarak kontrol ediliyor: satır sayısı, barkod tekilliği, hedef değişkenin dolu olması. Yukarıdaki iki hata da `tests/test_kume.py` içinde küçük bir örnek veriyle sınanıyor.

### Avrupa verisi: sabit sayı yerine sıralı havuz
Uygun Avrupa ürünlerinin hepsini alıp `ab_sira` sütunuyla sabit bir rastgele sıraya diziyorum. Bir deney N Avrupa ürünü kullanacaksa ilk N ürünü alıyor (`veri_kumesi(n_ab=N)`). Küçük örnekler büyüklerin içinde kaldığı için (10 bin ⊂ 30 bin ⊂ 100 bin), "Avrupa verisi Türk ürünlerinde işe yarıyor mu?" sorusu veri hazırlamayı yeniden çalıştırmadan ölçülebiliyor.

### 5. Marka bazlı, sızıntısız veri bölme
Aynı markanın ürünleri birbirine çok benziyor ("Çikolatalı Gofret" / "Fındıklı Gofret"). Bir marka hem eğitim hem test kümesine düşerse model markayı ezberleyip gerçekte olduğundan iyi görünür. Bu yüzden:
- `StratifiedGroupKFold` ile **marka bazlı** %70 / %15 / %15 bölme yaptım: bir markanın bütün ürünleri tek bir kümede. Tabaka etiketi `grup + Nutri-Score`, yani hem Türkiye/Avrupa oranı hem sınıf dağılımı kümelerde korunuyor.
- Karşılaştırma için bir de **rastgele bölme** oluşturdum. İki bölmedeki skor farkı, marka sızıntısının etkisini ölçecek.
- Bölmeden sonra marka sızıntısı ve aynı ürün adının farklı kümelerde geçip geçmediği otomatik olarak kontrol ediliyor.
- **Bilinen sınırlama:** Aynı marka farklı yazımlarla geçebiliyor (`marks-spencer`, `m-s`). Bu yüzden marka sızıntısı tamamen sıfırlanamıyor.

### 6. Dil tespiti
İçindekiler metinleri Türkçe, Fransızca, Almanca ve Arapça karışık. Her metnin dilini ve güven skorunu `lingua` ile buldum. Dedektörü yalnızca veride beklenen dillerle sınırladım, güveni 0,5'in altındaki metinleri `belirsiz` saydım. Otomatik sonuca körü körüne güvenmemek için 60 örneği elle etiketledim (`data/dil_dogrulama_etiketli.csv`). Şu anki ayarlarla bu örneklerde doğruluk %80. Hataların çoğu çok kısa metinlerde ("Peanuts", "Eker") ve listede olmayan dillerde.

### 7. Tekrar üretilebilir, yerel yapı
Proje ilk olarak Colab'da, dosyaları Google Drive'da tutarak başladı. Sonra her şeyi depoya taşıdım:
- Kod not defterlerinden `src/gida/` paketine geçti. Not defterleri artık sadece bu fonksiyonları çağırıp sonuçları inceliyor. Böylece ileride servis de aynı kodu kullanabilecek.
- Bütün veri hattı tek komutla çalışıyor (`python -m gida.veri`). Hazır olan adımlar atlanıyor.
- Open Food Facts verisi her gün değiştiği için kullanılan dökümün tarihi ve SHA-256 özeti `data/kaynak.json` dosyasında tutuluyor.
- Paket sürümleri `pyproject.toml` içinde sabit. Testler ve kod denetimi (ruff) her gönderimde GitHub Actions'ta çalışıyor.

## Yol haritası

- [x] Veri hazırlama ve veri kümesi oluşturma
- [x] Dil tespiti ve marka bazlı bölme
- [x] Kodun pakete taşınması, testler ve CI
- [ ] Keşifsel veri analizi (sınıf dağılımı, metin uzunlukları, görsel örnekleri)
- [ ] Nutri-Score sınıflandırma: klasik ML temel modelleri ve Türkçe dil modeli (BERTurk)
- [ ] Ambalaj görsellerinden OCR ile içindekiler metni çıkarma
- [ ] Alerjen ve katkı maddesi çıkarımı
- [ ] Büyük dil modeliyle sade Türkçe açıklama
- [ ] FastAPI servisi ve Docker

## Nasıl çalıştırılır?

Python 3.12 veya üstü gerekir.

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev,notebook]"

python -m gida.veri             # veriyi indirir (~1,5 GB) ve bütün hattı çalıştırır
pytest                          # testler
```

Büyük veri dosyaları `data/ham`, `data/ara` ve `data/islenmis` klasörlerine yazılır ve Git'e girmez. Başka bir diske yazmak için `GIDA_VERI_DIZINI` ortam değişkenini ayarlayın. Hazır olan adımlar atlanır; baştan hesaplamak için `python -m gida.veri --zorla`.

Not defterleri (**01 → 02**) aynı fonksiyonları çağırır, bu yüzden önce komutu çalıştırmak gerekmez.

Open Food Facts verisi her gün güncellendiği için sonuçlar indirme tarihine göre biraz değişebilir. Kullanılan sürüm `data/kaynak.json` dosyasında.
