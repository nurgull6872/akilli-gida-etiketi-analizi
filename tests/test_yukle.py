"""Avrupa havuzundan N ürün seçimi."""

import pandas as pd

from gida.veri.yukle import avrupa_alt_kumesi


def test_avrupa_alt_kumesi():
    df = pd.DataFrame(
        {
            "grup": ["TR_ulke", "TR_barkod", "AB", "AB", "AB"],
            "ab_sira": [None, None, 3, 1, 2],
        }
    )
    secilen = avrupa_alt_kumesi(df, 2)
    assert secilen.grup.tolist() == ["TR_ulke", "TR_barkod", "AB", "AB"]
    assert sorted(secilen.ab_sira.dropna()) == [1, 2]
