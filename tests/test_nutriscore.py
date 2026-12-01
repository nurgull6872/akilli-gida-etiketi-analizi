"""Nutri-Score temel modeli: küçük, elle kurulmuş bir veriyle."""

import numpy as np
import pandas as pd
import pytest

from gida.model import nutriscore as ns
from gida.veri.donustur import SIZINTI_SUTUNLARI

# Her sınıfın kendine özgü kelimeleri var; model bunları öğrenebilmeli
KELIMELER = {
    "a": ["sebze", "brokoli", "mercimek"],
    "b": ["yulaf", "tam buğday", "yoğurt"],
    "c": ["peynir", "zeytinyağı", "ekmek"],
    "d": ["tuz", "krema", "sucuk"],
    "e": ["şeker", "glikoz şurubu", "palm yağı"],
}


@pytest.fixture(scope="module")
def df():
    rng = np.random.default_rng(0)
    satirlar = []
    for i in range(400):
        sinif = "abcde"[i % 5]
        kelimeler = rng.choice(KELIMELER[sinif], 2)
        satirlar.append(
            {
                "code": f"{i:013d}",
                "grup": ["TR_ulke", "TR_barkod", "AB", "AB"][i % 4],
                "ab_sira": i if i % 4 >= 2 else np.nan,
                "kume": "train" if i < 300 else "val",
                "kume_rastgele": "train" if i % 10 < 7 else "val",
                "ns_var": True,
                "metin": True,
                "ad": True,
                "product_name": f"Ürün {kelimeler[0].upper()}",
                "ingredients_text": f"İçindekiler: {', '.join(kelimeler)}, su",
                "nutriscore_grade": sinif,
                # Sızıntı sütunları: hedefle birebir ilişkili; model asla görmemeli
                **{s: "abcde".index(sinif) for s in SIZINTI_SUTUNLARI},
            }
        )
    return pd.DataFrame(satirlar)


def test_sizinti_sutunlari_ozniteliklere_girmez(df):
    oc = ns.ozellik_cikarici("ad_icindekiler")
    X1 = oc.fit_transform(df)
    bozuk = df.copy()
    bozuk[SIZINTI_SUTUNLARI] = 999
    X2 = oc.transform(bozuk)
    assert (X1 != X2).nnz == 0


def test_yalnizca_icindekiler_girdisi_adi_kullanmaz(df):
    oc = ns.ozellik_cikarici("icindekiler")
    X1 = oc.fit_transform(df)
    X2 = oc.transform(df.assign(product_name="tamamen başka bir ad"))
    assert (X1 != X2).nnz == 0


def test_calistir_ogrenir_ve_grup_bazinda_raporlar(df):
    egitim, dogrulama = df[df.kume == "train"], df[df.kume == "val"]
    tablo = ns.calistir(
        egitim, dogrulama, "ad_icindekiler", {"cogunluk": [{}], "logreg": [{"C": 1.0}]}
    )
    assert set(tablo.grup) == {"TR", "TR_ulke", "TR_barkod", "AB"}
    tr = tablo[tablo.grup == "TR"].set_index("model")
    assert tr.loc["logreg", "makro_f1"] > 0.9
    assert tr.loc["logreg", "makro_f1"] > tr.loc["cogunluk", "makro_f1"]
    assert tr.makro_f1_alt.notna().all()


def test_grup_esit_agirlikta_toplamlar_esit(df):
    egitim = ns.egitim_kumesi(df, None)
    w = ns.ornek_agirliklari(egitim, "grup_esit")
    tr = (egitim.grup != "AB").to_numpy()
    assert w[tr].sum() == pytest.approx(w[~tr].sum())
    assert w.sum() == pytest.approx(len(egitim))
    assert ns.ornek_agirliklari(egitim, "yok") is None
    assert ns.ornek_agirliklari(ns.egitim_kumesi(df, 0), "grup_esit") is None  # yalnızca TR


def test_egitim_kumesi_avrupa_miktari(df):
    assert (ns.egitim_kumesi(df, 0).grup == "AB").sum() == 0
    sinirli = ns.egitim_kumesi(df, 50)
    assert sinirli[sinirli.grup == "AB"].ab_sira.max() <= 50
    assert (sinirli.grup != "AB").sum() == (ns.egitim_kumesi(df, None).grup != "AB").sum()
