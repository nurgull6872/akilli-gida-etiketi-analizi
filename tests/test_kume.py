"""Veri kümesi oluşturma: küçük, elle kurulmuş bir Parquet üzerinde."""

import pandas as pd
import pytest

from gida.veri import kume

GORSEL = "https://images.openfoodfacts.org/x/front.400.jpg"


def _urun(code, ulke, ns="c", metin="şeker, un", ad="Ürün", on=GORSEL, ic=None, besin=None):
    return {
        "code": code,
        "product_name": ad,
        "brands_tags": "marka",
        "countries_tags": ulke,
        "nutriscore_grade": ns,
        "ingredients_text": metin,
        "image_url": on,
        "image_ingredients_url": ic,
        "image_nutrition_url": besin,
    }


AB_UYGUN = [_urun(f"3{i:012d}", "en:france") for i in range(40)]


@pytest.fixture
def slim(tmp_path):
    satirlar = [
        # Türkiye
        _urun("8690000000001", "en:turkey"),
        _urun("1000000000002", "en:turkiye"),  # 2022 sonrası etiket varyantı
        _urun("8680000000003", "en:france"),  # Türk barkodu, Fransa'da kayıtlı: TR_barkod
        _urun("8690000000004", "en:turkey", metin=None),  # ne metin ne görsel: elenir
        _urun("8690000000005", "en:turkey", metin=None, ic=GORSEL),  # içindekiler fotoğrafı var
        # Avrupa: elenecekler
        _urun("3900000000001", "en:france", ns="unknown"),
        _urun("3900000000002", "en:germany", on="https://x/invalid/front.jpg"),
        _urun("3900000000003", "en:spain", ad=None),
        _urun("3900000000004", "en:united-states"),
        # Aynı barkod iki kez: eksik satır ve tam satır. Tam olan tutulmalı.
        _urun("3900000000005", "en:italy", ns="unknown"),
        _urun("3900000000005", "en:italy", ns="b"),
        *AB_UYGUN,
    ]
    yol = tmp_path / "off_slim.parquet"
    pd.DataFrame(satirlar).to_parquet(yol)
    return yol


def _olustur(slim, tmp_path, seed=42, ad="dataset.parquet"):
    cikti = kume.veri_kumesi_olustur(slim, tmp_path / ad, seed=seed)
    return pd.read_parquet(cikti)


def test_gruplar_dogru_ayriliyor(slim, tmp_path):
    df = _olustur(slim, tmp_path).set_index("code")
    assert df.loc["8690000000001", "grup"] == "TR_ulke"
    assert df.loc["1000000000002", "grup"] == "TR_ulke"
    assert df.loc["8680000000003", "grup"] == "TR_barkod"
    assert df.loc["8690000000005", "grup"] == "TR_ulke"
    assert "8690000000004" not in df.index


def test_ab_havuzu_uygun_urunlerin_hepsi(slim, tmp_path):
    df = _olustur(slim, tmp_path)
    ab = df[df.grup == "AB"]
    beklenen = {u["code"] for u in AB_UYGUN} | {"3900000000005"}
    assert set(ab.code) == beklenen
    # Bağımsız sayım da aynı sonucu vermeli (filtreden önce örnekleme hatasına karşı)
    assert kume.ab_aday_sayisi(kume.baglan(slim)) == len(beklenen)
    kume.kontrol_et(df, len(beklenen))


def test_tekrarlanan_barkoddan_eksiksiz_satir_tutulur(slim, tmp_path):
    df = _olustur(slim, tmp_path)
    satir = df[df.code == "3900000000005"]
    assert len(satir) == 1
    assert satir.nutriscore_grade.item() == "b"


def test_ab_sirasi_tekrar_uretilebilir_ve_tohuma_bagli(slim, tmp_path):
    a = _olustur(slim, tmp_path, ad="a.parquet").set_index("code").ab_sira.dropna()
    b = _olustur(slim, tmp_path, ad="b.parquet").set_index("code").ab_sira.dropna()
    c = _olustur(slim, tmp_path, seed=7, ad="c.parquet").set_index("code").ab_sira.dropna()
    assert sorted(a) == list(range(1, len(a) + 1))
    assert a.equals(b.loc[a.index])
    assert not a.equals(c.loc[a.index])


def test_kontrol_eksik_ab_yi_yakalar(slim, tmp_path):
    df = _olustur(slim, tmp_path)
    with pytest.raises(ValueError, match="AB ürün sayısı"):
        kume.kontrol_et(df, beklenen_ab=10_000)
