"""Ham CSV dökümünü sütun bazlı Parquet'e çevirme ve sütun doluluk raporu.

CSV her açılışta baştan sona taranır (211 sütun, ~14 GB açık metin). Parquet ise
yalnızca istenen sütunları okur. Dönüşüm bir kez yapılır; sonraki bütün sorgular
saniyeler sürer.
"""

from pathlib import Path

import pandas as pd

from gida.veri.baglanti import baglanti

# Okuma ayarları:
# - delim='\t': dosya sekmeyle ayrılmış
# - quote='': ürün adlarındaki bozuk tırnaklar satırları karıştırmasın
# - all_varchar: her şey önce metin olarak okunur, barkodlardaki baştaki sıfırlar kaybolmaz
# - ignore_errors: bozuk satırlar atlanır
CSV_OKUMA = "delim='\\t', quote='', header=true, all_varchar=true, ignore_errors=true"

# Sütun grubu ve kullanım amacı:
#   code, product_name, brands, brands_tags     kimlik, model girdisi, marka bazlı bölme
#   countries_tags                              Türkiye / Avrupa grupları
#   ingredients_text                            model girdisi
#   ingredients_tags, labels_tags, ...          vegan / helal uygunluk analizi
#   allergens, traces_tags, additives_tags      alerjen ve katkı maddesi etiketleri
#   nutriscore_grade                            hedef değişken
#   image_*_url                                 görsel indirme
#   *_100g, nutriscore_score, nova_group, ...   MODEL GİRDİSİ DEĞİL (bkz. SIZINTI_SUTUNLARI)
SECILECEK = """
    code, product_name, brands, brands_tags, countries_tags,
    categories_tags, labels_tags, main_category,
    ingredients_text, ingredients_tags, ingredients_analysis_tags,
    allergens, traces_tags, additives_tags,
    TRY_CAST(additives_n AS INTEGER)                        AS additives_n,
    nutriscore_grade,
    TRY_CAST(nutriscore_score AS INTEGER)                   AS nutriscore_score,
    TRY_CAST(nova_group AS INTEGER)                         AS nova_group,
    TRY_CAST("energy-kcal_100g" AS DOUBLE)                  AS energy_kcal_100g,
    TRY_CAST(fat_100g AS DOUBLE)                            AS fat_100g,
    TRY_CAST("saturated-fat_100g" AS DOUBLE)                AS saturated_fat_100g,
    TRY_CAST(sugars_100g AS DOUBLE)                         AS sugars_100g,
    TRY_CAST(salt_100g AS DOUBLE)                           AS salt_100g,
    TRY_CAST(fiber_100g AS DOUBLE)                          AS fiber_100g,
    TRY_CAST(proteins_100g AS DOUBLE)                       AS proteins_100g,
    TRY_CAST("fruits-vegetables-legumes_100g" AS DOUBLE)    AS fruits_veg_legumes_100g,
    image_url, image_ingredients_url, image_nutrition_url
"""

# Nutri-Score bu sütunlardan doğrudan hesaplanır ya da onunla çok yakından ilişkilidir.
# Nutri-Score modelinin girdisi yapmak modele cevabı vermek demektir.
# Yalnızca analiz, sağlık özeti ve etiket doğrulaması için tutulurlar.
SIZINTI_SUTUNLARI = [
    "nutriscore_score",
    "nova_group",
    "categories_tags",
    "main_category",
    "energy_kcal_100g",
    "fat_100g",
    "saturated_fat_100g",
    "sugars_100g",
    "salt_100g",
    "fiber_100g",
    "proteins_100g",
    "fruits_veg_legumes_100g",
]

TR_KOSULU = (
    "(regexp_matches(coalesce(countries_tags, ''), 'en:(turkey|turkiye)') "
    "OR regexp_matches(coalesce(code, ''), '^86[89]'))"
)


def _gereken_sutunlar() -> set[str]:
    return {p.split(" AS ")[-1].strip().strip('"') for p in SECILECEK.split(",") if p.strip()}


def slim_hazir_mi(slim: Path) -> bool:
    """Dosya var mı ve SECILECEK listesindeki bütün sütunları içeriyor mu?"""
    if not slim.exists():
        return False
    mevcut = set(baglanti().sql(f"DESCRIBE SELECT * FROM '{slim.as_posix()}'").df()["column_name"])
    return _gereken_sutunlar() <= mevcut


def parquete_cevir(csv: Path, slim: Path, zorla: bool = False) -> Path:
    """Ham CSV'yi yalnızca gerekli sütunları içeren Parquet'e çevirir.

    SECILECEK listesine yeni sütun eklenirse, mevcut dosyada eksik olduğu fark edilip
    dönüşüm yeniden yapılır.
    """
    if not zorla and slim_hazir_mi(slim):
        print(f"Zaten var, atlanıyor: {slim}")
        return slim
    slim.parent.mkdir(parents=True, exist_ok=True)
    print("CSV Parquet'e çevriliyor (birkaç dakika sürebilir)...")
    baglanti().sql(f"""
        COPY (
          SELECT {SECILECEK}
          FROM read_csv('{csv.as_posix()}', {CSV_OKUMA})
        ) TO '{slim.as_posix()}' (FORMAT parquet, COMPRESSION zstd)
    """)
    return slim


def sutun_doluluk(csv: Path, cikti: Path, zorla: bool = False) -> pd.DataFrame:
    """Ham dökümdeki her sütunun tüm üründe ve Türkiye ürünlerinde dolu olma oranı.

    `unknown` gibi değerler de dolu sayılır; bu yüzden örnek değere de bakılmalı.
    Bütün sütunlar tek SQL sorgusunda hesaplanır, dosya bir kez taranır.
    """
    if cikti.exists() and not zorla:
        return pd.read_csv(cikti)

    kaynak = f"read_csv('{csv.as_posix()}', {CSV_OKUMA})"
    sutunlar = baglanti().sql(f"DESCRIBE SELECT * FROM {kaynak}").df()["column_name"].tolist()

    parcalar = ['count(*) AS "n|tum"', f'count(*) FILTER (WHERE {TR_KOSULU}) AS "n|tr"']
    for c in sutunlar:
        parcalar += [
            f'count("{c}") AS "{c}|tum"',
            f'count("{c}") FILTER (WHERE {TR_KOSULU}) AS "{c}|tr"',
            f'any_value("{c}") FILTER (WHERE {TR_KOSULU}) AS "{c}|ornek"',
        ]
    satir = baglanti().sql(f"SELECT {', '.join(parcalar)} FROM {kaynak}").df().iloc[0]
    n_tum, n_tr = satir["n|tum"], satir["n|tr"]

    doluluk = pd.DataFrame(
        {
            "sutun": sutunlar,
            "tum_%": [round(100 * satir[f"{c}|tum"] / n_tum, 1) for c in sutunlar],
            "tr_%": [round(100 * satir[f"{c}|tr"] / max(n_tr, 1), 1) for c in sutunlar],
            "tr_ornek": [str(satir[f"{c}|ornek"])[:80] for c in sutunlar],
        }
    )
    cikti.parent.mkdir(parents=True, exist_ok=True)
    doluluk.to_csv(cikti, index=False)
    return doluluk
