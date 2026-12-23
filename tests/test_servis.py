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
            "brands": ["Örnek Marka"],
            "image_url": [
                "https://images.openfoodfacts.org/images/products/869/front_tr.3.400.jpg"
            ],
            "ingredients_text": [METIN],
            "nutriscore_grade": ["e"],
            "fat_100g": [20.0],
            "saturated_fat_100g": [np.nan],
            "sugars_100g": [30.0],
            "salt_100g": [0.5],
        },
        index=pd.Index(["8690000000001"], name="code"),
    )
    urunler["_ad_arama"] = urunler.product_name.map(servis.sadelestir)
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
    vurgu = {(v["ifade"].lower(), v["tur"]) for v in c["vurgular"]}
    assert {("buğday", "alerjen"), ("süt", "alerjen"), ("potasyum sorbat", "katki")} <= vurgu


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


def test_urunde_gorsel_marka_ve_besin_duzeyi(istemci):
    c = istemci.get("/urun/8690000000001").json()
    assert c["marka"] == "Örnek Marka" and c["gorsel"].startswith("https://images.openfoodfacts")
    duzey = {b["anahtar"]: b["duzey"] for b in c["besin_duzeyleri"]}
    # doymuş yağ bilinmiyor: listede yok
    assert duzey == {"fat_100g": "yüksek", "sugars_100g": "yüksek", "salt_100g": "orta"}


def test_ad_ile_arama(istemci):
    sonuc = istemci.get("/ara", params={"q": "BISKUVI"}).json()
    assert [(s["barkod"], s["ad"], s["nutriscore"]) for s in sonuc] == [
        ("8690000000001", "Bisküvi", "E")
    ]
    assert istemci.get("/ara", params={"q": "b"}).json() == []
    assert istemci.get("/ara", params={"q": "çikolata"}).json() == []


def test_bilinmeyen_nutriscore_tahmin_edilir(istemci):
    c = istemci.post("/analiz", json={"icindekiler": METIN, "nutriscore": None}).json()
    assert c["nutriscore"]["kaynak"] == "tahmin"
    assert servis._harf("unknown") is None and servis._harf("not-applicable") is None


def test_ocr_icindekiler_bulunamazsa_okunan_metin_doner(istemci, monkeypatch):
    from gida import ocr

    monkeypatch.setattr(ocr, "ocr_hazir", lambda: "vision")
    monkeypatch.setattr(ocr, "metin_oku", lambda veri: "Kaynak suyu. Sülfat 5 mg/L")
    monkeypatch.setattr(ocr, "icindekiler_bul", lambda ham: ("", "model"))
    r = istemci.post("/ocr", files={"dosya": ("e.jpg", b"x", "image/jpeg")})
    assert r.status_code == 422
    assert "içindekiler listesi bulunamadı" in r.json()["detail"]["mesaj"]
    assert r.json()["detail"]["ocr_metni"] == "Kaynak suyu. Sülfat 5 mg/L"

    monkeypatch.setattr(ocr, "icindekiler_bul", lambda ham: (METIN, "model"))
    r = istemci.post("/ocr", files={"dosya": ("e.jpg", b"x", "image/jpeg")})
    assert r.status_code == 200 and r.json()["icindekiler_kaynagi"] == "model"


def test_servis_dogrulamalari(istemci):
    assert istemci.post("/analiz", json={"icindekiler": "12345"}).status_code == 422
    cevap = istemci.post("/analiz", json={"icindekiler": "Su", "besin": {"salt_100g": 500}})
    assert cevap.status_code == 422 and "0 ile 100" in cevap.json()["detail"]
    cevap = istemci.post("/analiz", json={})
    assert cevap.json()["detail"] == "icindekiler alanı eksik."
    assert istemci.get("/urun/١٢٣٤٥٦٧").status_code == 422
    cevap = istemci.get("/urun/8690000000002")
    assert cevap.status_code == 404 and "8690000000002" in cevap.json()["detail"]


def test_upc_a_basina_sifir(istemci, monkeypatch):
    urunler = servis._urunler().rename(index={"8690000000001": "0123456789012"})
    monkeypatch.setattr(servis, "_urunler", lambda: urunler)
    # 12 haneli UPC-A, başına 0 eklenmiş EAN-13 olarak bulunur
    assert istemci.get("/urun/123456789012").json()["urun_kaynagi"] == "yerel"
