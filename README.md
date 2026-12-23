# Akıllı Gıda Etiketi Analizi

> **Durum:** Planlanan bütün adımlar tamamlandı: veri hattı, Nutri-Score modeli (temel model ve dil modelleriyle karşılaştırma), alerjen ve katkı çıkarımı, sade Türkçe açıklama (şablon + Gemini), fotoğraftan metin okuma (OCR) ve FastAPI servisi.

Ambalajın arkasındaki içindekiler listesi küçük puntoyla yazılır, E-kodlu katkı maddeleri anlaşılmaz, alerjen uyarıları gözden kaçabilir. Bu projede bir ürünün içindekiler metni ve ambalaj görsellerinden yola çıkarak:

1. **Nutri-Score** sınıfını (a–e) tahmin eden,
2. **alerjenleri ve katkı maddelerini** çıkaran,
3. sonucu **sade Türkçe** ile açıklayan,
4. tek komutla ayağa kalkan bir **servis** olarak çalışan

uçtan uca bir sistem kuruyorum. Projenin odağı Türkiye pazarındaki ürünler.

## Hedeflenen uygulama (konsept)

![Akıllı Gıda Etiketi uygulama akışı: Tara, Analiz et, Açıkla](docs/uygulama-akisi.svg)

> Bu görsel, projenin başında hedeflediğim kullanıcı deneyimini gösteren **konsept tasarım**. Bu tasarım artık çalışan bir web arayüzü olarak var (16. bölüm); arkasında 14. bölümdeki servis çalışıyor. Görseldeki ürün ve değerler örnek amaçlı.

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
| `src/gida/model/` | Nutri-Score temel modeli, deneyler ve ölçütler |
| `src/gida/veri/kesif.py` | Keşifsel analiz yardımcıları: metin uzunlukları, alerjen ve katkı maddesi sıklıkları, görsel indirme |
| `src/gida/alerjen.py` | Alerjen çıkarımı: 14 yasal alerjen, Türkçe / İngilizce / Fransızca / Almanca sözlük ve kurallar |
| `src/gida/model/alerjen_degerlendir.py` | Alerjen çıkarımının Open Food Facts etiketleriyle ve elle etiketlenmiş ürünlerle değerlendirilmesi |
| `src/gida/katki.py` | Katkı maddesi çıkarımı: E kodları ve Türkçe / İngilizce adlar (Open Food Facts katkı sözlüğü + Türkçe ek) |
| `src/gida/veri/katki_sozlugu.py` | Katkı sözlüğünü (`data/katki_sozlugu.json`) sabit bir Open Food Facts sürümünden üretir |
| `src/gida/model/katki_degerlendir.py` | Katkı çıkarımının Open Food Facts etiketleriyle ve elle etiketlenmiş ürünlerle değerlendirilmesi |
| `src/gida/aciklama.py` | Ürün için sade Türkçe açıklama: alerjenler, uygunluk, katkı maddeleri, besin değeri |
| `src/gida/llm_aciklama.py` | Açıklamanın Gemini ile akıcılaştırılması: bilgi paketi, few-shot, JSON şeması, denetim ve şablona dönüş |
| `src/gida/ocr.py` | Etiket fotoğrafından metin okuma (macOS'ta Vision, Linux / Docker'da Tesseract) ve içindekiler bölümünü ayıklama |
| `src/gida/model/ocr_degerlendir.py` | OCR'ın 100 Türkiye ürününün etiket fotoğrafında değerlendirilmesi |
| `src/gida/model/icindekiler_ayirici.py` | Başlıksız fotoğrafta içindekiler listesini bulan model: veri toplama, eğitim, değerlendirme |
| `data/ayirici_ocr_metinleri.csv` | Bu model için okunan 225 etiket fotoğrafının metni ve Open Food Facts içindekiler metni |
| `data/ayirici_egitim_elle.csv`, `data/ayirici_test_elle.csv` | Başlıksız fotoğraflarda içindekiler listesi var mı (elle işaretlendi; 30 eğitim + 29 test) |
| `src/gida/servis.py` | FastAPI servisi: metinden, barkoddan ya da fotoğraftan analiz, ürün adıyla arama |
| `web/` | Web arayüzü (React + Vite + TypeScript): barkod, ürün adı ya da etiket fotoğrafıyla analiz |
| `src/gida/model/nutriscore_bert.py` | Nutri-Score için BERTurk ve XLM-R ince ayarı (Colab'da çalıştırılır) |
| `Dockerfile` | Servisi Tesseract ile birlikte tek imajda çalıştırır |
| `src/gida/onisleme.py` | Metin ön işleme: eğitimde ve serviste aynı fonksiyon |
| `tests/` | Veri kümesi, bölme, dil tespiti, ön işleme, ölçüt ve model testleri |
| `notebooks/01_veri_hazirlama.ipynb` | Veri hattının ilk yarısını çalıştırır ve veriyi keşfeder: sütun doluluğu, Türkiye etiket varyantları, eleme tablosu |
| `notebooks/02_dil_ve_bolme.ipynb` | Dil tespiti ve bölmelerin sonuçlarını inceler: dil dağılımı, elle doğrulama, sızıntı kontrolleri |
| `notebooks/03_nutriscore_temel_model.ipynb` | Nutri-Score deneylerinin sonuçlarını yorumlar: Avrupa verisi, model seçimi, bölme karşılaştırması, test |
| `notebooks/04_kesifsel_analiz.ipynb` | Keşifsel analiz: sınıf dağılımı, metin uzunlukları, alerjenler, katkı maddeleri, görsel örnekleri |
| `notebooks/05_alerjen_cikarimi.ipynb` | Alerjen çıkarımının yöntemi, sonuçları ve hata incelemesi |
| `notebooks/06_katki_cikarimi.ipynb` | Katkı maddesi çıkarımının yöntemi, sonuçları ve hata incelemesi |
| `notebooks/07_nutriscore_dil_modelleri.ipynb` | BERTurk ve XLM-R eğitimini Google Colab'da (GPU) çalıştırır |
| `data/nutriscore_bert_veri.csv.gz` | Dil modeli eğitimi için küçük veri dosyası (Türkiye ürünleri + Avrupa havuzundan bir alt küme) |
| `data/kaynak.json` | Kullanılan Open Food Facts dökümünün indirme tarihi ve SHA-256 özeti |
| `data/alerjen_etiketli.csv` | Alerjen çıkarımı için elle etiketlenmiş 100 Türkiye ürünü (geliştirme kümesi) |
| `data/alerjen_etiketli_test.csv` | Elle etiketlenmiş ayrı 50 Türkiye ürünü (test kümesi, asıl ölçüt) |
| `data/katki_etiketli.csv`, `data/katki_etiketli_test.csv` | Katkı çıkarımı için elle etiketlenmiş 50'şer Türkiye ürünü (geliştirme / test) |
| `data/katki_aciklamalari.csv` | Açıklama için bilgi tabanı: sık görülen katkıların sade Türkçe açıklamaları, vegan bilgisi ve notlar |
| `data/aciklama_ornekleri.json` | Gemini için few-shot örnekleri (bilgi paketi → beklenen açıklama) |
| `data/dil_dogrulama_etiketli.csv` | Dil tespitini elle kontrol etmek için her gruptan 20 olmak üzere etiketlenmiş 60 örnek |
| `reports/` | Veri hattının özet tabloları; `reports/nutriscore/` altında deney sonuçları, `reports/eda/` altında keşifsel analiz, `reports/alerjen/` altında alerjen değerlendirme tabloları ve grafikler, `reports/katki/` altında katkı değerlendirme tabloları, `reports/aciklama/` altında Gemini denemesi, `reports/ocr/` altında OCR değerlendirmesi |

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
- Karşılaştırma için bir de **rastgele bölme** oluşturdum. İki bölmedeki skor farkı marka sızıntısının etkisini ölçüyor: temel modelde rastgele bölme Türkiye skorunu ~8 puan şişirdi (bkz. 8. bölüm).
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

### 8. Nutri-Score temel modeli
Ürün adı ve içindekiler metninden Nutri-Score'u tahmin eden ilk modeli kurdum: kelime ve harf parçası öznitelikleri (TF-IDF) üzerinde lojistik regresyon ve doğrusal SVM. Besin değerleri hiçbir zaman girdi değil; bir test bunu denetliyor. Bütün seçimleri doğrulama kümesinde yaptım, test kümesine en sonda bir kez baktım. Türkiye kümeleri küçük olduğu için (~430 ürün) skorları %95 güven aralığıyla veriyorum.

| Soru | Sonuç |
|---|---|
| Temel model ne kadar iyi? | Türkiye test kümesinde **makro-F1 0,505** [0,449–0,551]. Tahminlerin %83'ü gerçek sınıfa en fazla bir basamak uzak. Çoğunluk sınıfı alt sınırı 0,107 |
| Avrupa verisi Türk ürünlerinde işe yarıyor mu? | **Bu modelde hayır.** Avrupa ürünleri eklendikçe Avrupa skoru 0,32'den 0,67'ye çıkıyor ama Türkiye skoru artmıyor (yalnızca Türkiye verisiyle 0,518, 294 bin Avrupa ürünüyle 0,487). Türkiye ve Avrupa ürünlerine eşit toplam ağırlık vermek de yetmedi |
| Ürün adı ne kadar katkı sağlıyor? | ~6 puan: yalnızca içindekilerle en iyi sonuç 0,458 |
| Rastgele bölme skoru ne kadar şişirir? | ~8 puan: marka bazlı 0,518, rastgele 0,597 |

![Avrupa verisi miktarına göre makro-F1](reports/nutriscore/ab_miktari.png)

- Avrupa etiketleri çoğunlukla Fransızca/Almanca, Türk ürünlerininki Türkçe/İngilizce. Kelimelere ve harf parçalarına bakan bir model diller arasında anlam aktaramıyor. Aynı soruyu çok dilli bir dil modeliyle (ör. XLM-R) yeniden soracağım.
- En kolay sınıflar uçlar (A %71, E %66), en zoru C (%24; çoğu D sanılıyor). Orta sınıflar besin değerlerindeki küçük farklarla ayrılıyor; içindekiler metni bunu ayırt etmeye yetmiyor.
- Model mantıklı ipuçlarına bakıyor: A için bulgur ve mercimek, B için süt ve kefir, E için palm yağı, şeker, helva ve lokum.

Ayrıntılar ve bütün tablolar: `notebooks/03_nutriscore_temel_model.ipynb`.

### 9. Keşifsel veri analizi
Modellere devam etmeden önce veriye sonraki adımların gözüyle baktım (`notebooks/04_kesifsel_analiz.ipynb`, 12 Aralık 2026 dökümü):

- **Türkiye ürünleri atıştırmalık ağırlıklı.** E sınıfı Türkiye'de %37-42, Avrupa'da %26. En sık kategoriler bisküvi, şekerleme, çikolata ve lokum; bunların çoğu E sınıfında. İki havuzun ürün karışımının farklı olması, Avrupa verisinin neden yardım etmediğini kısmen açıklıyor olabilir.
- **Metin uzunluğu güçlü bir ipucu.** Türkiye'de medyan içindekiler uzunluğu A sınıfında 4 kelime, E sınıfında 38 kelime. Dil modellerinin 512 parça sınırını aşan metin neredeyse yok; asıl zorluk metinlerin dörtte birinin 10 kelimeden kısa olması.
- **Alerjen etiketi neredeyse yok.** Metni olan ürünlerin yalnızca %2-4'ünde alerjen bilgisi var. Alerjen çıkarımını bu etiketlerle eğitmek mümkün değil; sözlük ve kural tabanlı başlayıp elle etiketlenmiş küçük bir kümeyle değerlendireceğim.
- **İşlenmişlik sınıfla birlikte artıyor.** Ortalama katkı maddesi sayısı A'dan E'ye 0,4'ten 2,3'e çıkıyor; palm yağı Türkiye'de E sınıfı ürünlerin %27'sinde geçiyor.

![Nutri-Score sınıf dağılımı](reports/eda/sinif_orani.png)

### 10. Alerjen çıkarımı
Keşifsel analiz, alerjen etiketiyle model eğitmenin mümkün olmadığını gösterdi. Bu yüzden içindekiler metninden yasal olarak bildirimi zorunlu 14 alerjeni (Türk Gıda Kodeksi Etiketleme Yönetmeliği Ek-1) bulan **sözlük ve kural tabanlı** bir çıkarım yazdım (`src/gida/alerjen.py`):

- Türkçe, İngilizce, Fransızca ve Almanca. Yazım farklarına dayanıklı: `FINDIK`, `fındık`, `findik` ve `glüten`, `gluten` aynı sayılıyor.
- Ürünün **içerdiği** alerjenler ile çapraz bulaşma uyarısındaki (**içerebilir**: "eser miktarda … içerebilir", "aynı hatta üretilmektedir") alerjenler ayrı tutuluyor.
- Alerjen gibi görünen ama olmayanlar dışarıda: hindistan cevizi, kakao yağı, bitkisel krema, laktik asit, badem sütü (süt değil, badem). Olumsuz ifadeler ("glutensiz", "gluten içermez") sayılmıyor.
- Her bulgu, etiketteki özgün ifadesiyle birlikte dönüyor ("Süt: peyniraltı suyu tozu"). Bu ifade uygulamada kullanıcıya gerekçe olarak gösterilecek.

**Asıl ölçüt: elle etiketlenmiş, sözlük geliştirilirken hiç bakılmayan 50 Türkiye ürünü (test kümesi):**

| | Kesinlik | Duyarlılık | F1 |
|---|---|---|---|
| İçerir | 0,92 | 1,00 | **0,96** |
| İçerebilir | 0,97 | 0,95 | **0,96** |

Web arayüzünün denenmesinde bulunan hatalar düzeltildikten sonra (noktasız "içerebilir" cümlesinin içindekiler listesini de uyarıya çevirmesi, Almanca "Kann … enthalten", sülfit karamelin sülfit sayılması, glutensiz yulaf, eksik balık ve kuruyemiş adları) test kümesi 0,95 / 0,95'ten bu değerlere çıktı; geliştirme kümesi değişmedi.

Hatalar çoğunlukla fazladan bulunan alerjenler: OCR ile bozulmuş kelimeler ("maltodet" gluten sanıldı) ve tatlandırıcı "Maltitsirup". 50 ürün küçük bir küme; sonuçlar birkaç puan oynayabilir.

**Elle etiketlenmiş 100 Türkiye ürününde (geliştirme kümesi):**

| | İlk sürüm | Düzeltmelerden sonra* |
|---|---|---|
| İçerir, mikro F1 | 0,93 | 0,95 |
| İçerebilir, mikro F1 | 0,75 | 0,84 |

\* Düzeltmeler bu 100 ürünün hatalarına bakılarak yapıldı (adresteki yer adları, eksik balık adları, aynı alerjenin hem içerikte hem uyarıda geçmesi); bu yüzden sağdaki sütun iyimser. Asıl ölçüt yukarıdaki test kümesi.

**Open Food Facts etiketleriyle uyum:**

| | Türkiye | Avrupa |
|---|---|---|
| İçerir, mikro F1 | 0,73 | 0,75 |
| İçerebilir, metninde uyarı cümlesi olan ürünlerde, mikro F1 | 0,76 | 0,92 |
| İçindekiler metni olan Türkiye ürünleri: Open Food Facts'te alerjen bilgisi olan / çıkarımla en az bir alerjen bulunan | %2-3 / %47-59 | |

- Open Food Facts ile karşılaştırma doğruluk değil **uyum** ölçüyor. Elle etiketlenmiş ürünlerdeki çok daha yüksek skor, uyuşmazlıkların büyük kısmının Open Food Facts etiketlerinin eksik olmasından kaynaklandığını doğruluyor: metinde "Tereyağı" ya da "Pastörize Sıvı Yumurta" yazdığı hâlde bu alerjenler işaretlenmemiş.
- Open Food Facts'teki iz miktar bilgisinin %62'si içindekiler metninde hiç geçmiyor; ambalajın başka bir yerinden girilmiş. Bu yüzden "içerebilir" sonuçları metninde uyarı olan ürünlerde ölçülüyor.
- Bilinen sınırlamalar: desteklenmeyen diller (Hırvatça, Bulgarca) ve OCR ile bozulmuş metinler.

Ayrıntılar ve etiketleme kılavuzu: `notebooks/05_alerjen_cikarimi.ipynb`.

### 11. Katkı maddesi çıkarımı

İçindekiler metnindeki katkı maddeleri kural tabanlı bulunuyor: "E330" gibi kodlar ve "sitrik asit", "soya lesitini" gibi adlar. Ad sözlüğü Open Food Facts katkı sözlüğünden sabit bir sürümle üretiliyor; üstüne Türkçe etiketlerde sık görülen adlar elle ekleniyor. Birden fazla katkıya karşılık gelebilen belirsiz adlar kullanılmıyor.

| Ölçüt | Türkiye | Avrupa |
|---|---|---|
| Open Food Facts ile uyum, mikro F1 (Türkiye ürünlerinin hepsi + Avrupa havuzunun ilk 50 bin ürünü) | 0,81 | 0,89 |
| Elle etiketlenmiş geliştirme kümesi (50 ürün, kurallar buna göre düzeltildi), mikro F1 | 0,97 | |
| Elle etiketlenmiş test kümesi (50 ürün, asıl ölçüt), mikro F1 | **0,99** (kesinlik 0,99, duyarlılık 0,98) | |

Çapraz bulaşma uyarısındaki adlar ("kükürt dioksit içerebilir"), vitamin listesindeki adlar ("vitaminler (riboflavin)") ve tek başına "Fettsäuren", "Lactate" katkı sayılmıyor; bu düzeltmelerle test kümesi 0,98'den 0,99'a çıktı.

- Türkiye'de Open Food Facts ile uyumun düşük olmasının nedeni çoğunlukla Open Food Facts etiketlerinin eksikliği: metinde yazan lesitin, renklendirici gibi katkılar işaretlenmemiş.
- Elle etiketlerde yalnızca sınıf adıyla yazılanlar ("renklendirici", "kabartıcılar") belli bir katkıyı göstermediği için sayılmıyor.
- Test kümesinde görülen iki kural hatası ("laktik asit bakterisi" → E270, "yağ asitlerinin mono ve digliseritleri" → ayrıca E570) bilerek düzeltilmedi.

Ayrıntılar: `notebooks/06_katki_cikarimi.ipynb`.

### 12. Sade Türkçe açıklama (şablonla)

`src/gida/aciklama.py` bir ürün için kısa bir Türkçe açıklama üretiyor: alerjenler, dikkat edilmesi gerekenler (glutensiz, vegan), katkı maddeleri ve besin değeri. Şimdilik dil modeli kullanılmıyor; açıklamadaki her bilgi kurallardan geliyor, hiçbir şey uydurulmuyor:

- Alerjen ve katkı maddeleri 10. ve 11. bölümdeki çıkarımdan.
- Katkıların ne işe yaradığı `data/katki_aciklamalari.csv` bilgi tabanından. Türkiye ürünlerinde en sık görülen 60 katkı (bütün katkı geçişlerinin %82'si) ve böcekten elde edilen karmin ile şellak için elle yazılmış kısa açıklamalar; vegan açısından "değil" ya da "kaynağa bağlı" bilgisi ve gerekiyorsa not (aspartam: fenilketonüri, sülfit: astım). Bilgi E koduyla doğrudan çekiliyor; bilgi tabanında olmayan katkıların yalnızca adı yazılıyor.
- Katkıların aşırı tüketim riski, Open Food Facts katkı sözlüğündeki EFSA değerlendirmesinden.
- Yağ, doymuş yağ, şeker ve tuz için "düşük / orta / yüksek", Birleşik Krallık gıda ajansının (FSA) 100 g eşiklerinden.
- Yalnızca kesin sonuçlar söyleniyor: süt, yumurta, jelatin ya da karmin gibi hayvansal bir içerik bulunduysa "vegan değil" deniyor, ama alerjen bulunmaması "vegan" ya da "glutensiz" olduğu anlamına gelmediği için böyle bir şey söylenmiyor.

```bash
python -m gida.aciklama "Buğday unu, şeker, yağsız süt tozu, koruyucu (potasyum sorbat). Fındık içerebilir."
python -m gida.aciklama --kod 8691070634701     # veri kümesindeki bir ürün
```

```
Gluten ve süt içeriyor; 1 katkı maddesi var.

Alerjenler:
- İçerir: gluten (buğday) ve süt
- Eser miktarda içerebilir: sert kabuklu meyveler

Dikkat edilmesi gerekenler:
- Gluten içerdiği için glutensiz beslenenlere uygun değil.
- Süt içerdiği için vegan değil.
...
```

#### Gemini ile akıcılaştırma (isteğe bağlı)

`src/gida/llm_aciklama.py` aynı açıklamayı Gemini'ye (`gemini-3.5-flash-lite`) yazdırıyor. Hibrit bir yapı:

1. **Bilgi kurallardan ve bilgi tabanından gelir**, Gemini'den değil: alerjenler, dikkat edilmesi gerekenler, katkı sayısı, Nutri-Score ve besin değeri yorumları bir JSON paketinde toplanır. Bu, E koduyla doğrudan bakılan, vektör araması kullanmayan basit bir RAG yapısıdır.
2. **Gemini yalnızca cümle kurar:** System Instruction ile kurallar, Few-Shot örnekleri (`data/aciklama_ornekleri.json`) ve Structured Outputs (JSON Schema) ile sabit biçimli cevap. Özet, alerjen, dikkat ve besin bölümlerini yazar.
3. **Katkı maddeleri bölümünü her zaman şablon yazar:** en uzun ve en hataya açık bölüm; bilgisi zaten bilgi tabanından geliyor.
4. **Cevap kodla denetlenir:** bilgi paketinde olmayan bir E kodu, alerjen ya da hüküm kelimesi ("sağlıklı", "zararlı", "riskli" gibi) geçiyorsa, bulunan bir alerjen ya da uyarı atlanmışsa cevap atılır.
5. **Her sorunda şablon gösterilir:** anahtar yoksa, Gemini hata verirse (geçici yoğunlukta bir kez daha denenir), 60 saniyede cevap gelmezse ya da denetim geçmezse.

```bash
pip install -e ".[llm]"
echo "GEMINI_API_KEY=..." > .env      # .env Git'e girmez
python -m gida.llm_aciklama "Buğday unu, şeker, süt tozu. Fındık içerebilir."
python -m gida.llm_aciklama deneme --n 50  # rastgele Türkiye ürünlerinde deneme, reports/aciklama/
```

**50 ürünlük deneme** (rastgele Türkiye ürünleri, `reports/aciklama/gemini_deneme.csv`):

| | Ürün |
|---|---|
| Gemini cevabı denetimden geçti | 45 |
| Denetim reddetti, şablon gösterildi | 5 |
| Google hatası yüzünden şablon | 0 (2 üründe ikinci denemede cevap geldi) |

Cevap süresi medyan 1,2 saniye. Reddedilen 5 ürünün hepsinde sebep aynıydı: etiket İngilizceydi, Gemini "wheat" kelimesini doğru biçimde "buğday" diye çevirdi, denetim ise bu kelimeyi bilgi paketinde bulamadığı için uydurma saydı. Denetime yabancı dil karşılıkları eklendi (`_KARSILIK`); bu 5 ürün yeniden denendiğinde hepsi geçti. Yani denetim, şüphelendiği yerde hatayı güvenli tarafa yapıyor: kullanıcı yanlış bilgi değil, şablonu görüyor. Bu deneme yalnızca "denetimden geçti mi" sorusunu ölçer; açıklamaların okunabilirliği ayrıca insan gözüyle değerlendirilmedi.

Notlar: Varsayılan model `gemini-3.5-flash-lite` (`.env` içinde `GEMINI_MODEL` ile değiştirilebilir). `gemini-2.5-flash` yeni kullanıcılara kapalı; `gemini-3.5-flash` ise ücretsiz kullanımda günde 20 istekle sınırlı olduğu için 50 ürünlük deneme bile tamamlanamadı. Intel işlemcili Mac'te kurulum `cryptography` paketini derlemeye çalışırsa: `pip install --only-binary cryptography -e ".[llm]"`. Testler gerçek API'yi çağırmaz.

### 13. Fotoğraftan metin okuma (OCR)

`src/gida/ocr.py` etiket fotoğrafındaki metni okuyor ve "İçindekiler:" başlığından sonrasını alıyor (çok dilli etikette Türkçe başlık öncelikli). macOS'ta işletim sisteminin kendi metin tanıma aracı (Vision), Linux ve Docker'da Tesseract kullanılıyor; ikisi de yerelde çalışır, fotoğraf dışarı gönderilmez.

**Değerlendirme** (`python -m gida.model.ocr_degerlendir`): Open Food Facts'te içindekiler fotoğrafı ve Türkçe içindekiler metni olan 100 rastgele Türkiye ürünü. Fotoğraf OCR ile okundu; bulunan alerjen ve katkılar, aynı kuralların Open Food Facts'teki metinde bulduklarıyla karşılaştırıldı. Aynı 100 fotoğraf iki motorla okundu (F1):

| | Vision (macOS) | Tesseract (Docker) |
|---|---|---|
| Alerjen (içerir) | **0,82** | 0,57 |
| Alerjen (içerebilir) | **0,71** | 0,56 |
| Katkı maddesi | **0,76** | 0,35 |
| Fotoğraflardaki kelimelerin en az %80'i okunan ürün | %50 | %17 |

Vision ile fotoğrafların yarısı iyi okunuyor (metindeki kelimelerin en az %80'i bulunuyor); bu yarıda alerjen (içerir) F1 0,96, katkı F1 0,91. Kalan yarıda sorun çoğunlukla fotoğrafın kendisi: kıvrık şişe yüzeyi, düşük çözünürlük, içindekilerle besin tablosunun yan yana durup satırların karışması ya da fotoğrafın içindekiler kısmını hiç göstermemesi. Notlar:

- Bu bir **uyum** ölçümü: karşılaştırılan metin de gönüllülerin girdiği (bazen kendisi OCR çıktısı olan) metin, elle doğrulanmış bir referans değil.
- "İçerebilir" kesinliği düşük, çünkü fotoğrafta "eser miktarda ... içerebilir" uyarısı çoğu zaman var ama Open Food Facts metnine yazılmamış.
- İçindekiler bölümünü sonundan kesmek (besin değerleri başlığında durmak) denendi ve sonucu kötüleştirdiği için varsayılan olmaktan çıkarıldı (katkı F1 0,70 → 0,76). Bu karar aynı 100 üründe verildi; ayrı bir test kümesi yok.
- **Tesseract çok daha zayıf.** Fotoğrafların üçte birinde hiç kelime okuyamıyor; yan ya da ters çekilmiş, kıvrık ya da düşük kontrastlı etiketlerde başarısız. Döndürmeyi otomatik düzeltme (Tesseract'ın yön tahmini), gri tonlama, büyütme ve farklı sayfa düzeni ayarları denendi; hiçbiri sonucu iyileştirmedi (yön tahmini 40 fotoğrafı döndürdü ve sonucu kötüleştirdi), bu yüzden kod değiştirilmedi. Okuyabildiği iyi fotoğraflarda (17 ürün) sonuçlar Vision'a yakın (alerjen F1 0,94, katkı 0,94). Docker'da fotoğraftan analiz çalışıyor ama güvenilir değil; bunun için daha güçlü bir OCR motoru gerekir.
- Tesseract ölçümü Docker imajı içinde çalıştırıldı (`reports/ocr/*_tesseract.csv`):

  ```bash
  docker run --rm -e GIDA_OCR_MOTORU=tesseract -v "$PWD/data:/app/data" -v "$PWD/reports:/app/reports" \
      gida-servis python -m gida.model.ocr_degerlendir --n 100
  ```

**Başlık bulunamadığında: içindekiler listesini bulan model.** Fotoğrafta "İçindekiler" başlığı yoksa eskiden okunan metnin tamamı içindekiler sayılıyordu. Bu yüzden örneğin bir su şişesinin etiketindeki adres, izin numarası ve mineral tablosu analize giriyor, ürüne Nutri-Score tahmini ve "alerjen yok" sonucu veriliyordu. Bu durum iki adımda düzeltildi; ikisinde de belirli kelimelere bakan bir kural yok:

1. **Bozuk okunmuş başlık:** OCR başlığı çoğu zaman bozuyor ("Jondekiler.", "İçindekil r:", "Içimdekiler:"). En fazla 3 harf farkla "içindekiler"e benzeyen ve ardından iki nokta ya da nokta gelen kelime başlık sayılıyor. 225 fotoğrafta 9 bozuk başlık bulundu, hepsi doğru.
2. **Başlık hiç yoksa:** Metni parçalara bölüp her parçanın içindekiler listesine ait olma olasılığını veren küçük bir model (harf ve kelime parçalarıyla lojistik regresyon; `src/gida/model/icindekiler_ayirici.py`).
   - **Eğitim verisi elle etiketlenmedi.** 125 ürünün etiket fotoğrafı okundu ve her parça o ürünün Open Food Facts'teki içindekiler metniyle karşılaştırıldı. Open Food Facts metinlerine bazen saklama koşulu ya da üretici adresi de yazılmış oluyor; karşılaştırmadan önce bu kısımlar mevcut bölüm sonu kontrolüyle kesildi.
   - **Karar blok olarak veriliyor:** Metindeki en olası tek içindekiler bloğu aranıyor. Blok yeterince güçlü değilse "fotoğrafta içindekiler listesi yok" deniyor. Bu eşik, eğitim kümesindeki 30 başlıksız fotoğraf elle işaretlenerek seçildi (`data/ayirici_egitim_elle.csv`).
   - **Blok bulunduğunda** bloğun başından metnin sonuna kadar alınıyor; başlıklı fotoğraflarda olduğu gibi, erken kesmek alerjen kaçırtıyor.

Test: OCR değerlendirmesindeki aynı 100 fotoğraf (eğitimde kullanılmadı). Bunların 29'unda başlık bulunamadı; bu fotoğrafların her biri elle "listesi var / yok" diye işaretlendi (`data/ayirici_test_elle.csv`):

| Başlıksız 29 fotoğraf | Eski (metnin tamamı) | Yeni |
|---|---|---|
| Listesi olmayan 19 fotoğraftan reddedilen (besin tablosu, adres, iki su etiketi, okunamayan) | 0 | **19** |
| Listesi olan 10 fotoğraftan bulunan | 10 | 7 |

100 fotoğrafın tamamında alerjen (içerir) kesinliği 0,865'ten 0,873'e çıktı, duyarlılığı 0,779'dan 0,736'ya indi. Katkı F1 0,757'den 0,746'ya indi. Kaybın çoğu listesi olmayan fotoğraflardan geliyor: eski yöntem orada alerjeni, örneğin besin tablosunun üstündeki "Yer Fıstığı" ürün adından tesadüfen buluyordu. Kaçan 3 liste Sırpça, Azerice ya da çok bozuk okunmuş listeler. Ayrıntılar: `reports/ocr/ayirici_ozet.csv`.

Liste bulunamadığında servis analiz yapmıyor ve okunan metni geri veriyor. Arayüz bunu söylüyor ve "Okunan metni düzenleyip analiz et" düğmesi gösteriyor.

```bash
python -m gida.model.icindekiler_ayirici degerlendir     # reports/ocr/ayirici_*.csv
python -m gida.model.icindekiler_ayirici kaydet          # data/modeller/icindekiler_ayirici.joblib
python -m gida.model.icindekiler_ayirici topla --n 400   # daha fazla fotoğraf okur (macOS)
```

### 14. Servis (FastAPI) ve Docker

`src/gida/servis.py` bütün parçaları tek bir serviste topluyor:

| Uç | Ne yapar? |
|---|---|
| `POST /analiz` | İçindekiler metninden alerjenler, katkılar, Nutri-Score ve sade Türkçe açıklama |
| `GET /urun/{barkod}` | Barkoddan aynı analiz: önce yerel veri kümesine, bulunamazsa Open Food Facts'e canlı sorar |
| `GET /ara?q=` | Yerel veri kümesinde ürün adıyla arama (en fazla 8 sonuç; içindekiler metni olan ürünler önce) |
| `POST /ocr` | Etiket fotoğrafından aynı analiz |
| `GET /saglik` | Model, veri, Gemini anahtarı ve OCR hazır mı? |
| `GET /` | Web arayüzü (`web/dist` derlenmişse) |

Nutri-Score ürünün kendi kaydında varsa o gösterilir; yoksa temel model tahmin eder ve cevapta bunun bir tahmin olduğu açıkça yazılır (`kaynak: "tahmin"`, olasılıklar ve not). Tahmin edilen değer açıklama metnine girmez. Açıklama varsayılan olarak şablonla üretilir; `llm=true` ile Gemini kullanılır.

```bash
pip install -e ".[api,ocr,llm]"
python -m gida.model.nutriscore kaydet          # Nutri-Score modelini üretir (data/modeller/)
python -m gida.model.icindekiler_ayirici kaydet # fotoğrafta içindekiler listesini bulan model
uvicorn gida.servis:app                         # http://127.0.0.1:8000/docs
```

```bash
curl -X POST http://127.0.0.1:8000/analiz -H "Content-Type: application/json" \
     -d '{"icindekiler": "Buğday unu, şeker, yağsız süt tozu, koruyucu (potasyum sorbat). Fındık içerebilir."}'
curl http://127.0.0.1:8000/urun/3017620422003
curl -X POST http://127.0.0.1:8000/ocr -F "dosya=@etiket.jpg"
```

Docker ile (imaj Tesseract'ı ve derlenmiş web arayüzünü içerir; büyük veri kümesi imaja girmez, barkodlar Open Food Facts'ten sorulur, bu yüzden ürün adıyla arama imajda sonuç vermez):

```bash
docker build -t gida-servis .
docker run -p 8000:8000 --env-file .env gida-servis
```

Servis hem yerelde hem Docker imajında uçtan uca denendi: metin, Open Food Facts'ten barkod, fotoğraf (imajda Tesseract ile) ve sağlık kontrolü. İmaj yaklaşık 1,7 GB; servis yetkisiz bir kullanıcıyla çalışır. İmajdaki OCR motoru Tesseract, Mac'teki Vision'dan belirgin biçimde zayıf (13. bölüm).

### 15. Nutri-Score için dil modelleri (BERTurk, XLM-R)

Soru: hazır dil modelleri, basit temel modelden (TF-IDF + lojistik regresyon) daha iyi Nutri-Score tahmini yapar mı? **Cevap: bu veriyle hayır.**

Temel modelle aynı girdi (ürün adı + içindekiler), aynı marka bazlı bölme, aynı ölçütler kullanıldı. Eğitim Google Colab'da (Tesla T4) `notebooks/07_nutriscore_dil_modelleri.ipynb` ile yapıldı; kod `src/gida/model/nutriscore_bert.py`. Dört deney, Türkiye doğrulama kümesinde (442 ürün) en iyi epok:

| Deney | Eğitim verisi | Makro-F1 | ±1 doğruluk |
|---|---|---|---|
| Temel model (TF-IDF + lojistik regresyon) | Türkiye (2.111) | **0,536** | 0,833 |
| XLM-R | Türkiye (2.111) | 0,460 | 0,805 |
| XLM-R | Türkiye + Avrupa (16.152) | 0,458 | 0,810 |
| BERTurk | Türkiye + Avrupa (16.152) | 0,446 | 0,792 |
| BERTurk | Türkiye (2.111) | 0,435 | 0,769 |

Doğrulamada en iyi olan deneyle (XLM-R, yalnızca Türkiye) test kümesine (472 ürün) bir kez bakıldı:

| | Makro-F1 | Doğruluk | ±1 doğruluk | QWK |
|---|---|---|---|---|
| Temel model | **0,559** | 0,587 | 0,867 | 0,675 |
| XLM-R | 0,488 | 0,528 | 0,845 | 0,637 |

Yorum ve sınırlar:

- Dil modelleri her dört deneyde de temel modelin 0,07-0,10 altında kaldı. Olası sebep verinin azlığı: 2 bin ürün, 100 milyondan fazla parametreli bir modeli ince ayarlamak için az. Eğitim kaybı düşerken doğrulama notunun 6. epoktan sonra artmaması ezberlemeye işaret ediyor. İçindekiler listesi de cümle değil, kelime listesi; kelime sayan basit bir model bu işe zaten uygun.
- Avrupa verisi eklemek fark yaratmadı (temel modelde de aynı sonuç çıkmıştı, 8. bölüm).
- **Sonuçlar oynak.** Seçilen deney test için aynı ayarlarla yeniden eğitildiğinde doğrulama notu 0,460 yerine 0,398 çıktı (GPU'da eğitim birebir tekrarlanmıyor). Yani deneyler arasındaki 0,01-0,02'lik farklar anlamlı değil; "XLM-R, BERTurk'ten iyidir" denemez. Temel modelle aradaki fark ise bu oynaklıktan büyük.
- Her deney tek tohumla, tek öğrenme oranıyla çalıştırıldı; ayar araması yapılmadı. Daha dikkatli bir ayarla fark kapanabilir, ama bu denenmedi.
- Karar: serviste temel model kullanılmaya devam ediyor. Daha küçük, daha hızlı ve bu veride daha iyi.

Temel modelin buradaki 0,559'u 8. bölümdeki 0,505'ten farklı, çünkü o bölüm daha eski veri dökümüne ait; buradaki karşılaştırma aynı döküm ve aynı ürünler üzerinde (`reports/nutriscore/bert_temel.csv`, `bert_test.csv`, `bert_dogrulama_en_iyi.csv`).

### 16. Web arayüzü

Konsept tasarımı (yukarıdaki görsel) çalışan bir web arayüzüne dönüştürdüm. Arayüz `web/` klasöründe; React, Vite ve TypeScript ile yazıldı ve yalnızca 14. bölümdeki servisi kullanıyor.

![Web arayüzü, bilgisayarda: solda tarama paneli, sağda ürünün analizi](docs/arayuz-masaustu.png)

<img src="docs/arayuz-mobil.png" alt="Web arayüzü, telefonda: tarama ekranı" width="260">

- **Tara:** Üç yol var: barkod (destekleyen tarayıcılarda kamerayla okutulabilir), ürün adıyla arama ve etiket fotoğrafı. Fotoğraf yerine içindekiler metni de yapıştırılabilir. Denemek için dört örnek ürün hazır.
- **Analiz:** Ürünün fotoğrafı, alerjenler ve uygunluk (vegan, glutensiz), Nutri-Score, 100 gramdaki yağ, doymuş yağ, şeker ve tuz düzeyleri, içindekiler listesi ve katkı maddeleri. İçindekiler listesinde alerjenler turuncu, katkılar mor işaretlenir.
- **Açıkla:** Sade Türkçe açıklama. Gemini anahtarı tanımlıysa açıklamayı Gemini'nin yazması bir düğmeyle seçilebilir; bilgiler yine kurallardan gelir.
- **Dürüstlük:** Nutri-Score ürünün kaydında yoksa "tahmini" etiketiyle ve olasılığıyla gösterilir. Alerjen bulunmadığında bunun garanti olmadığı yazılır. "Bu sonuç nasıl bulundu?" bölümünde kaynaklar ve modelin olasılıkları görülür.
- Telefonda tarama ve sonuç ayrı ekranlardır; bilgisayarda yan yana durur. Barkodla açılan ürünün adresi paylaşılabilir (`/?barkod=8690526075228`).

Çalıştırmak için Node.js 20 veya üstü gerekir:

```bash
cd web && npm ci && npm run build      # arayüzü web/dist'e derler
cd .. && uvicorn gida.servis:app        # arayüz: http://127.0.0.1:8000/
```

Arayüz üzerinde çalışırken `cd web && npm run dev` (http://127.0.0.1:5173) kullanılabilir; istekler 8000 portundaki servise yönlendirilir.

## Yol haritası

- [x] Veri hazırlama ve veri kümesi oluşturma
- [x] Dil tespiti ve marka bazlı bölme
- [x] Kodun pakete taşınması, testler ve CI
- [x] Nutri-Score temel modeli (TF-IDF + doğrusal modeller), Avrupa verisi ve bölme deneyleri
- [x] Keşifsel veri analizi (sınıf dağılımı, metin uzunlukları, alerjen ve katkı maddeleri, görsel örnekleri)
- [x] Nutri-Score için Türkçe ve çok dilli dil modelleri (BERTurk, XLM-R): temel modeli geçemedi
- [x] Ambalaj görsellerinden OCR ile içindekiler metni çıkarma ve 100 üründe değerlendirme
- [x] Başlıksız fotoğrafta içindekiler listesini bulan model (listesiz fotoğraflar artık analiz edilmiyor)
- [x] Alerjen çıkarımı (kural tabanlı) ve Open Food Facts etiketleriyle değerlendirme
- [x] Alerjen çıkarımının elle etiketlenmiş 100 ürünle değerlendirilmesi ve geliştirilmesi
- [x] Alerjen çıkarımının ayrı test kümesiyle (50 ürün) değerlendirilmesi
- [x] Katkı maddesi çıkarımı (kural tabanlı) ve Open Food Facts etiketleriyle değerlendirme
- [x] Katkı çıkarımının elle etiketlenmiş ürünlerle (50 geliştirme + 50 test) değerlendirilmesi
- [x] Sade Türkçe açıklama (şablonla, kural tabanlı)
- [x] Açıklamanın Gemini ile akıcılaştırılması (hibrit: bilgi kurallardan, denetim ve şablona dönüş)
- [x] Gemini açıklamalarının 50 üründe değerlendirilmesi
- [x] FastAPI servisi (metin, barkod, fotoğraf)
- [x] Docker imajının derlenip denenmesi
- [x] Web arayüzü (React): konsept tasarımın çalışan hali
- [ ] Gemini açıklamalarının okunabilirlik açısından insan gözüyle değerlendirilmesi (15 ürünlük kör karşılaştırma dosyası hazır: `data/aciklama_degerlendirme.csv`)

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

Not defterleri (**01 → 02**, ardından **04**) aynı fonksiyonları çağırır, bu yüzden önce komutu çalıştırmak gerekmez.

Nutri-Score deneyleri (sırasıyla; ayrıntılar `src/gida/model/nutriscore.py` başında):

```bash
python -m gida.model.nutriscore ab                       # Avrupa verisi miktarı
python -m gida.model.nutriscore ab --agirlik grup_esit   # aynısı, ağırlıklı
python -m gida.model.nutriscore secim --n-ab 0           # model ve ayar seçimi
python -m gida.model.nutriscore avrupa                   # seçilen model + Avrupa verisi
python -m gida.model.nutriscore bolme                    # marka bazlı / rastgele bölme
python -m gida.model.nutriscore test                     # test kümesi, bir kez
```

Sonuçlar `reports/nutriscore/` altına yazılır; `notebooks/03_nutriscore_temel_model.ipynb` bunları okuyup yorumlar.

Alerjen çıkarımı:

```bash
python -m gida.model.alerjen_degerlendir off     # Open Food Facts etiketleriyle karşılaştırma
python -m gida.model.alerjen_degerlendir elle --kume gelistirme   # data/alerjen_etiketli.csv
python -m gida.model.alerjen_degerlendir elle --kume test         # data/alerjen_etiketli_test.csv
```

```python
from gida.alerjen import alerjenleri_bul
alerjenleri_bul("Buğday unu, süt tozu. Eser miktarda fındık içerebilir.")
# Sonuc(icerir=('gluten', 'milk'), icerebilir=('nuts',), bulgular=(...))
```

Open Food Facts verisi her gün güncellendiği için sonuçlar indirme tarihine göre biraz değişebilir. Kullanılan sürüm `data/kaynak.json` dosyasında.
