"""Hazırlanmış veri kümesini deneyler için yükleme."""

import pandas as pd

from gida.ayarlar import yollar


def avrupa_alt_kumesi(df: pd.DataFrame, n_ab: int) -> pd.DataFrame:
    """Türkiye ürünlerinin hepsi + Avrupa havuzunun sabit rastgele sıradaki ilk `n_ab` ürünü."""
    return df[(df.grup != "AB") | (df.ab_sira <= n_ab)]


def veri_kumesi(n_ab: int | None = None) -> pd.DataFrame:
    """Dil, marka ve küme bilgisi eklenmiş veri kümesi (`python -m gida.veri` çıktısı).

    `n_ab` verilmezse Avrupa havuzunun tamamı gelir.
    """
    df = pd.read_parquet(yollar().dataset_dil)
    if n_ab is not None:
        df = avrupa_alt_kumesi(df, n_ab)
    return df.reset_index(drop=True)
