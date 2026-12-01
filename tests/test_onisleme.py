"""Metin ön işleme."""

from gida.onisleme import normalize


def test_turkce_buyuk_i_birlesik_nokta_birakmaz():
    sonuc = normalize("İÇİNDEKİLER: Buğday Unu")
    assert sonuc == "içindekiler: buğday unu"
    assert "̇" not in sonuc  # birleşik nokta karakteri


def test_alerjen_isaretleri_ve_bosluklar():
    assert normalize("  _SÜT_ tozu,\n\t_fındık_ ") == "süt tozu, fındık"


def test_metin_olmayan_deger():
    assert normalize(None) == ""
    assert normalize(float("nan")) == ""
