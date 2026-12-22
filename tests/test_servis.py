import numpy as np
import pandas as pd
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from gida import servis

METIN = "Buğday unu, şeker, yağsız süt tozu, koruyucu (potasyum sorbat). Fındık içerebilir."


class SahteModel:
    classes_ = np.array(["a", "b", "c", "d", "e"])

    def predict_proba(self, girdi):
        assert list(girdi.columns) == ["product_name", "ingredients_text"]
        return np.array([[0.05, 0.1, 0.15, 0.6, 0.1]])


@pytest.fixture
def istemci(monkeypatch):
    urunler = pd.DataFrame(
        {
            "grup": ["TR_ulke"],
            "product_name": ["Bisküvi"],
            "ingredients_text": [METIN],
            "nutriscore_grade": ["e"],
            "fat_100g": [20.0],
            "saturated_fat_100g": [np.nan],
            "sugars_100g": [30.0],
            "salt_100g": [0.5],
        },
        index=pd.Index(["8690000000001"], name="code"),
    )
    monkeypatch.setattr(servis, "_model", lambda: SahteModel())
    monkeypatch.setattr(servis, "_urunler", lambda: urunler)
    monkeypatch.setattr(servis, "off_urun", lambda barkod: None)
    return TestClient(servis.app)


def test_analiz(istemci):
    c = istemci.post("/analiz", json={"icindekiler": METIN, "urun_adi": "Bisküvi"}).json()
    assert [a["alerjen"] for a in c["alerjenler"]["icerir"]] == ["gluten", "milk"]
    assert [a["alerjen"] for a in c["alerjenler"]["icerebilir"]] == ["nuts"]
    katki = c["katkilar"][0]
    assert (katki["kod"], katki["efsa_asiri_tuketim_riski"]) == ("E202", "yüksek")
    assert katki["aciklama"].startswith("Küf ve maya")
    # Nutri-Score verilmedi: model tahmini, açıklamaya karışmaz
    assert c["nutriscore"]["deger"] == "D" and c["nutriscore"]["kaynak"] == "tahmin"
    assert c["nutriscore"]["olasiliklar"]["D"] == 0.6
    assert "Nutri-Score" not in c["aciklama"]["metin"]
    assert c["aciklama"]["kaynak"] == "sablon"
    assert c["aciklama"]["ozet"].startswith("Bisküvi: Gluten ve süt içeriyor")


def test_verilen_nutriscore_kullanilir(istemci):
    c = istemci.post("/analiz", json={"icindekiler": METIN, "nutriscore": "b"}).json()
    assert c["nutriscore"] == {"deger": "B", "kaynak": "urun", "olasiliklar": None, "not": None}
    assert "Nutri-Score B" in c["aciklama"]["metin"]


def test_gecersiz_istek(istemci):
    assert istemci.post("/analiz", json={"icindekiler": ""}).status_code == 422
    assert istemci.post("/analiz", json={"icindekiler": "Su", "nutriscore": "z"}).status_code == 422
    assert istemci.get("/urun/abc").status_code == 422


def test_urun_yerel(istemci):
    c = istemci.get("/urun/8690000000001").json()
    assert (c["urun_kaynagi"], c["urun_adi"]) == ("yerel", "Bisküvi")
    assert c["besin"] == {"fat_100g": 20.0, "saturated_fat_100g": None, "sugars_100g": 30.0,
                          "salt_100g": 0.5}  # fmt: skip
    assert c["nutriscore"]["deger"] == "E"
    assert "Yağ yüksek" in c["aciklama"]["metin"]


def test_urun_open_food_facts_ve_bulunamayan(istemci, monkeypatch):
    assert istemci.get("/urun/8690000000002").status_code == 404
    off = {"product_name": "Ayran", "ingredients_text": "Süt, su, tuz.", "nutriscore_grade": None}
    monkeypatch.setattr(servis, "off_urun", lambda barkod: off)
    c = istemci.get("/urun/8690000000002").json()
    assert c["urun_kaynagi"] == "openfoodfacts"
    assert [a["alerjen"] for a in c["alerjenler"]["icerir"]] == ["milk"]
    monkeypatch.setenv("GIDA_OFF_CANLI", "0")
    assert istemci.get("/urun/8690000000002").status_code == 404


def test_saglik(istemci):
    c = istemci.get("/saglik").json()
    assert c["durum"] == "ok" and c["nutriscore_modeli"] is True and c["yerel_urun_sayisi"] == 1
