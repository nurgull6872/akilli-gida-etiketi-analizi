"""Dil tespiti."""

import pandas as pd

from gida.ayarlar import DIL_DOGRULAMA
from gida.veri import dil


def test_temel_diller():
    sonuc = dil.dil_bul(
        [
            "Buğday unu, şeker, bitkisel yağ, kakao, peynir altı suyu tozu, tuz",
            "Farine de blé, sucre, huile de colza, sel, poudre à lever, arôme naturel de vanille",
            "",
            None,
        ]
    )
    assert sonuc[0][0] == "tr"
    assert sonuc[1][0] == "fr"
    assert sonuc[2] == (None, None)
    assert sonuc[3] == (None, None)


def test_dusuk_guven_belirsiz_sayilir():
    kod, guven = dil.dil_bul(["Milk"], esik=0.99)[0]
    assert kod == "belirsiz" and guven < 0.99


def test_elle_etiketlenmis_orneklerde_dogruluk():
    """60 elle etiketlenmiş örnek: tespit ayarı değişirse doğruluğun düşmediğini yakalar."""
    sonuc = dil.dogrulama_skoru(pd.read_csv(DIL_DOGRULAMA, dtype={"code": str}))
    assert len(sonuc) == 60
    assert sonuc.dogru.mean() >= 0.70
