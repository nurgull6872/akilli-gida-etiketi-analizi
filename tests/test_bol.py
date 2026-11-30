"""Marka bazlı ve rastgele bölme."""

import numpy as np
import pandas as pd
import pytest

from gida.veri import bol


@pytest.fixture(scope="module")
def df():
    rng = np.random.default_rng(0)
    n = 3000
    # Marka boyutları dengesiz: birkaç büyük marka (en büyüğü ~%4), çok sayıda küçük marka
    agirlik = 1 / (np.arange(1, 401) + 5)
    markalar = [f"marka{m}" for m in rng.choice(400, n, p=agirlik / agirlik.sum())]
    markalar = [m if rng.random() > 0.1 else "" for m in markalar]  # %10 markasız
    return pd.DataFrame(
        {
            "code": [f"{i:013d}" for i in range(n)],
            "brands_tags": [
                f"xx:{m},ikinci" if m and i % 7 == 0 else m for i, m in enumerate(markalar)
            ],
            "product_name": rng.choice(["Ayran", "Süzme Yoğurt", "Gofret", "Kraker"], n),
            "grup": rng.choice(["TR_ulke", "AB"], n, p=[0.2, 0.8]),
            "nutriscore_grade": rng.choice(list("abcde"), n),
            "ns_var": rng.random(n) > 0.05,
        }
    )


@pytest.fixture(scope="module")
def bolunmus(df):
    return bol.bol(df, seed=42)


def test_marka_anahtari():
    ornek = pd.DataFrame({"code": ["1", "2", "3"], "brands_tags": ["xx:ulker,godiva", "eti", None]})
    assert bol.marka_anahtari(ornek).tolist() == ["ulker", "eti", "markasiz_3"]


def test_marka_bazli_bolmede_sizinti_yok(bolunmus):
    bol.kontrol_et(bolunmus)
    tablo = bol.sizinti_tablosu(bolunmus)
    assert tablo.loc["Birden fazla kümede geçen marka", "marka_bazli"] == 0
    assert tablo.loc["Birden fazla kümede geçen marka", "rastgele"] > 0


@pytest.mark.parametrize("sutun, tolerans", [("kume", 0.06), ("kume_rastgele", 0.01)])
def test_oranlar_yaklasik_70_15_15(bolunmus, sutun, tolerans):
    oran = bolunmus[sutun].value_counts(normalize=True)
    for kume, beklenen in {"train": 0.70, "val": 0.15, "test": 0.15}.items():
        assert abs(oran[kume] - beklenen) < tolerans, (kume, oran[kume])


def test_ayni_tohum_ayni_bolme(df, bolunmus):
    tekrar = bol.bol(df, seed=42)
    assert tekrar.kume.equals(bolunmus.kume)
    assert tekrar.kume_rastgele.equals(bolunmus.kume_rastgele)


def test_kontrol_sizintiyi_yakalar(bolunmus):
    bozuk = bolunmus.copy()
    marka = bozuk.marka_anahtari.value_counts().index[0]
    ilk = bozuk.index[bozuk.marka_anahtari == marka][0]
    bozuk.loc[ilk, "kume"] = "test" if bozuk.loc[ilk, "kume"] != "test" else "train"
    with pytest.raises(ValueError, match="birden fazla kümede"):
        bol.kontrol_et(bozuk)
