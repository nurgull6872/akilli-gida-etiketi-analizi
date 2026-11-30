"""İçindekiler metinlerinde ve ürün adlarında dil tespiti (lingua).

- Dedektör yalnızca veride beklenen dillerle sınırlanır; kısa metinlerde doğruluğu artırır.
- Her metin için en olası dil ve güven skoru (0-1) döner. Güven eşiğin altındaysa dil
  `belirsiz` sayılır (çok dilli etiketler, çok kısa metinler).
- fastText yerine lingua: `fasttext` paketi yeni Python sürümlerinde derleme sorunu
  çıkarabiliyor; lingua hazır kurulur ve Türkçeyi destekler.
"""

from functools import cache

import pandas as pd
from lingua import Language, LanguageDetectorBuilder

DILLER = [
    Language.TURKISH, Language.ENGLISH, Language.FRENCH, Language.GERMAN,
    Language.SPANISH, Language.ITALIAN, Language.DUTCH, Language.ARABIC,
    Language.PORTUGUESE, Language.POLISH, Language.ROMANIAN, Language.BULGARIAN,
    Language.RUSSIAN, Language.GREEK,
]  # fmt: skip
ESIK = 0.5
EN_FAZLA_KARAKTER = 500  # uzun metinlerin başı dil için yeterli, süreyi kısaltır


@cache
def _dedektor():
    return LanguageDetectorBuilder.from_languages(*DILLER).with_preloaded_language_models().build()


def dil_bul(
    metinler: list, esik: float = ESIK, parca: int = 20_000
) -> list[tuple[str | None, float | None]]:
    """Her metin için (dil_kodu, güven) döndürür. Boş metinler için (None, None).

    Dil kodu ISO 639-1 (tr, fr, de...) ya da güven eşiğin altındaysa `belirsiz`.
    Bütün işlemci çekirdeklerini kullanır. Metinler parça parça işlenir; her metin için
    14 dilin güven skoru döndüğünden hepsini birden işlemek gereksiz bellek tüketir.
    """
    sonuc: list[tuple[str | None, float | None]] = [(None, None)] * len(metinler)
    dolu = [
        (i, m[:EN_FAZLA_KARAKTER])
        for i, m in enumerate(metinler)
        if isinstance(m, str) and m.strip()
    ]
    for bas in range(0, len(dolu), parca):
        grup = dolu[bas : bas + parca]
        guvenler = _dedektor().compute_language_confidence_values_in_parallel([m for _, m in grup])
        for (i, _), degerler in zip(grup, guvenler, strict=True):
            en_iyi = degerler[0]
            kod = en_iyi.language.iso_code_639_1.name.lower()
            sonuc[i] = (kod if en_iyi.value >= esik else "belirsiz", round(en_iyi.value, 3))
        if len(dolu) > parca:
            print(f"\r  {min(bas + parca, len(dolu)):,} / {len(dolu):,} metin", end="", flush=True)
    if len(dolu) > parca:
        print()
    return sonuc


def dil_ekle(df: pd.DataFrame) -> pd.DataFrame:
    """`ic_dil`, `ic_dil_guven` (içindekiler) ve `ad_dil`, `ad_dil_guven` (ürün adı) ekler."""
    df = df.copy()
    df[["ic_dil", "ic_dil_guven"]] = pd.DataFrame(
        dil_bul(df.ingredients_text.tolist()), index=df.index
    )
    df[["ad_dil", "ad_dil_guven"]] = pd.DataFrame(dil_bul(df.product_name.tolist()), index=df.index)
    return df


def dogrulama_skoru(etiketli: pd.DataFrame) -> pd.DataFrame:
    """Elle etiketlenmiş örneklerde otomatik tespiti gerçek dille karşılaştırır.

    `etiketli` tablosunda `ingredients_text` ve `gercek_dil` (FRENCH, TURKISH, BELIRSIZ...)
    sütunları olmalı. Her satır için tahmini ve doğru olup olmadığını döndürür.
    """
    kod_ad = {d.iso_code_639_1.name.lower(): d.name for d in DILLER}
    tahmin = [kod for kod, _ in dil_bul(etiketli.ingredients_text.tolist())]
    sonuc = etiketli[["grup", "gercek_dil", "ingredients_text"]].copy()
    sonuc["tahmin"] = [kod_ad.get(k, "BELIRSIZ") if k else None for k in tahmin]
    sonuc["dogru"] = sonuc.tahmin == sonuc.gercek_dil
    return sonuc
