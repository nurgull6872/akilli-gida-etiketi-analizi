"""Proje veri kümesini oluşturma: Türkiye ürünleri + Avrupa havuzu.

Gruplar:
    TR_ulke    Ülke etiketi en:turkey veya en:turkiye (ülkenin adı 2022'de değişti, iki etiket var)
    TR_barkod  Barkod 868/869 ile başlıyor ama Türkiye etiketi yok: çoğu ihracat ürünü
    AB         Altı Avrupa ülkesinden, Nutri-Score modeli için bütün koşulları sağlayan ürünler

Avrupa ürünlerinin hepsi alınır ve `ab_sira` sütunuyla sabit bir rastgele sıraya
dizilir. Bir deney N Avrupa ürünü kullanacaksa `ab_sira <= N` filtresini uygular.
Her N için seçim rastgele ama tekrar üretilebilirdir ve küçük örnekler büyüklerin
içinde kalır (10 bin ⊂ 30 bin ⊂ 100 bin). Böylece Avrupa verisinin miktarı, veri
hazırlamayı yeniden çalıştırmadan deneylerde değiştirilebilir.
"""

from pathlib import Path

import duckdb
import pandas as pd

from gida.ayarlar import AB_ULKELER, SEED
from gida.veri.baglanti import baglanti

# Ürün başına kullanılabilirlik bayrakları. Hem veri kümesinde hem keşif sorgularında aynı tanım.
BAYRAKLAR = """
    ingredients_text IS NOT NULL                                AS metin,
    image_ingredients_url IS NOT NULL                           AS ic_gorsel,
    image_nutrition_url IS NOT NULL                             AS besin_gorsel,
    image_url IS NOT NULL AND image_url NOT LIKE '%/invalid/%'  AS on_gorsel,
    product_name IS NOT NULL                                    AS ad
"""


def baglan(slim: Path) -> duckdb.DuckDBPyConnection:
    """`off` adında bir görünüm (view) tanımlı DuckDB bağlantısı.

    Görünüm dosyanın kopyası değildir; her sorguda Parquet'i okuyup üç sütun ekler:
        tr_ulke    ülke etiketi en:turkey veya en:turkiye
        tr_barkod  barkod 868/869 ile başlıyor (GS1'in Türkiye önekleri)
        ns_var     Nutri-Score a-e arasında (unknown, not-applicable ve boşlar hariç)
    """
    con = baglanti()
    con.sql(f"""
        CREATE OR REPLACE VIEW off AS
        SELECT *,
               regexp_matches(coalesce(countries_tags, ''), 'en:(turkey|turkiye)')  AS tr_ulke,
               regexp_matches(coalesce(code, ''), '^86[89]')                         AS tr_barkod,
               coalesce(nutriscore_grade IN ('a','b','c','d','e'), false)            AS ns_var
        FROM '{slim.as_posix()}'
    """)
    return con


def _ulke_regex(ab_ulkeler: list[str]) -> str:
    return "en:(" + "|".join(ab_ulkeler) + ")"


def ab_aday_sayisi(con: duckdb.DuckDBPyConnection, ab_ulkeler: list[str] = AB_ULKELER) -> int:
    """Koşulları sağlayan farklı Avrupa barkodu sayısı.

    Veri kümesini oluşturan sorgudan bağımsız hesaplanır; kontrol adımı iki sayıyı karşılaştırır.
    Örnekleme filtreden önce çalışırsa (DuckDB'deki USING SAMPLE hatası gibi) fark burada görünür.
    """
    return con.sql(f"""
        SELECT count(DISTINCT code) FROM off
        WHERE NOT (tr_ulke OR tr_barkod)
          AND regexp_matches(coalesce(countries_tags, ''), '{_ulke_regex(ab_ulkeler)}')
          AND ns_var AND product_name IS NOT NULL AND ingredients_text IS NOT NULL
          AND image_url IS NOT NULL AND image_url NOT LIKE '%/invalid/%'
    """).fetchone()[0]


def veri_kumesi_olustur(
    slim: Path,
    cikti: Path,
    seed: int = SEED,
    ab_ulkeler: list[str] = AB_ULKELER,
    zorla: bool = False,
) -> Path:
    if cikti.exists() and not zorla:
        print(f"Zaten var, atlanıyor: {cikti}")
        return cikti
    cikti.parent.mkdir(parents=True, exist_ok=True)

    con = baglan(slim)
    con.sql(f"""
    COPY (
      WITH temel AS (
        SELECT *, {BAYRAKLAR}
        FROM off
        -- Aynı barkod birden fazla satırda geçiyorsa en eksiksiz olanı tut.
        -- Seçimden ÖNCE yapılır; sonra yapılınca AB sayısı hedefin altına düşüyordu.
        QUALIFY row_number() OVER (
            PARTITION BY code
            ORDER BY ns_var DESC, (ingredients_text IS NOT NULL) DESC,
                     (image_url IS NOT NULL) DESC, product_name, ingredients_text
        ) = 1
      ),
      tr AS (
        SELECT *, CASE WHEN tr_ulke THEN 'TR_ulke' ELSE 'TR_barkod' END AS grup
        FROM temel
        WHERE (tr_ulke OR tr_barkod) AND (metin OR ic_gorsel OR besin_gorsel)
      ),
      ab AS (
        SELECT *, 'AB' AS grup,
               -- Sabit rastgele sıra: md5 her DuckDB sürümünde aynı sonucu verir
               row_number() OVER (ORDER BY md5(code || '-{seed}'), code) AS ab_sira
        FROM temel
        WHERE NOT (tr_ulke OR tr_barkod)
          AND regexp_matches(coalesce(countries_tags, ''), '{_ulke_regex(ab_ulkeler)}')
          AND ns_var AND ad AND on_gorsel AND metin
      )
      SELECT * FROM tr
      UNION ALL BY NAME
      SELECT * FROM ab
      ORDER BY grup, ab_sira, code
    ) TO '{cikti.as_posix()}' (FORMAT parquet)
    """)
    return cikti


def kontrol_et(df: pd.DataFrame, beklenen_ab: int) -> None:
    """Veri kümesindeki hataları yakalar. Bir koşul sağlanmazsa hata verir."""
    ab = df[df.grup == "AB"]
    hatalar = []
    # Kenar durumlar (aynı barkodun farklı satırlarının farklı ülkelerde olması gibi) birkaç
    # ürünlük fark yaratabilir; filtreden önce örnekleme gibi bir hata ise büyük fark yaratır.
    if abs(len(ab) - beklenen_ab) > max(10, 0.001 * beklenen_ab):
        hatalar.append(f"AB ürün sayısı {len(ab):,}, beklenen {beklenen_ab:,}")
    if not df.code.is_unique:
        hatalar.append(f"{df.code.duplicated().sum():,} tekrarlanan barkod var")
    if not ab.ns_var.all():
        hatalar.append("Nutri-Score'u olmayan AB ürünü var")
    if sorted(ab.ab_sira) != list(range(1, len(ab) + 1)):
        hatalar.append("ab_sira 1..N arasında kesintisiz değil")
    if df.loc[df.grup != "AB", "ab_sira"].notna().any():
        hatalar.append("Türkiye ürünlerinde ab_sira dolu olmamalı")
    if hatalar:
        raise ValueError("Veri kümesi kontrolü başarısız:\n- " + "\n- ".join(hatalar))
