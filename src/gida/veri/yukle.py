"""Hazırlanmış veri kümesini deneyler için yükleme."""

import pandas as pd

from gida.ayarlar import yollar


def avrupa_alt_kumesi(df: pd.DataFrame, n_ab: int) -> pd.DataFrame:
    """Türkiye ürünlerinin hepsi + Avrupa havuzunun sabit rastgele sıradaki ilk `n_ab` ürünü."""
    return df[(df.grup != "AB") | (df.ab_sira <= n_ab)]


def veri_kumesi(n_ab: int | None = None, sutunlar: list[str] | None = None) -> pd.DataFrame:
    """Dil, marka ve küme bilgisi eklenmiş veri kümesi (`python -m gida.veri` çıktısı).

    `n_ab` verilmezse Avrupa havuzunun tamamı gelir. `sutunlar` verilirse yalnızca
    onlar okunur (437 bin satırda bellek farkı büyük).
    """
    if sutunlar is not None and n_ab is not None:
        sutunlar = list(dict.fromkeys([*sutunlar, "grup", "ab_sira"]))
    df = pd.read_parquet(yollar().dataset_dil, columns=sutunlar)
    if n_ab is not None:
        df = avrupa_alt_kumesi(df, n_ab)
    return df.reset_index(drop=True)
