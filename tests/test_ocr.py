import pytest

from gida.model.ocr_degerlendir import _prf, kelime_geri_cagirma
from gida.ocr import _satirlari_birlestir, icindekiler_ayikla, metin_oku


def test_icindekiler_bolumu_ayiklanir():
    ham = (
        "KAKAOLU BİSKÜVİ İçindekiler: Buğday unu, şeker, emülgatör (soya lesitini). "
        "Fındık içerebilir. Besin Değerleri 100 g Enerji 480 kcal"
    )
    assert icindekiler_ayikla(ham, kirp=True) == (
        "Buğday unu, şeker, emülgatör (soya lesitini). Fındık içerebilir"
    )
    assert icindekiler_ayikla("INGREDIENTS: Sugar, milk. Storage: keep cool", kirp=True) == (
        "Sugar, milk"
    )
    # Varsayılan: başlıktan sonrası kesilmez
    assert icindekiler_ayikla(ham).startswith("Buğday unu")
    assert icindekiler_ayikla(ham).endswith("480 kcal")


def test_baslik_yoksa_tum_metin():
    assert icindekiler_ayikla("Su, şeker, sitrik asit.") == "Su, şeker, sitrik asit"
    assert icindekiler_ayikla("") == ""
    assert icindekiler_ayikla(None) == ""


def test_tireli_satirlar_birlesir():
    assert _satirlari_birlestir(["şeker, emül-", "gatör (lesitin),", "", " tuz "]) == (
        "şeker, emülgatör (lesitin), tuz"
    )


def test_bozuk_gorsel():
    with pytest.raises(ValueError, match="görsel"):
        metin_oku(b"bu bir gorsel degil", motor="vision")


def test_olcutler():
    assert kelime_geri_cagirma("Buğday unu, şeker", "bugday unu seker tuz") == 1.0
    assert kelime_geri_cagirma("Buğday unu, şeker", "seker") == pytest.approx(1 / 3)
    assert kelime_geri_cagirma("", "seker") is None
    sonuc = _prf([({"milk", "gluten"}, {"milk"}), (set(), {"nuts"})])
    assert (sonuc["dp"], sonuc["yp"], sonuc["yn"]) == (1, 1, 1)
    assert sonuc["f1"] == 0.5


def test_cok_dilli_etikette_turkce_bolum():
    ham = (
        "(DE) Zutaten: Weizenmehl, Zucker. (TR) İçindekiler: Buğday unu, toz şeker, tuz. "
        "(EN) Ingredients: Wheat flour, sugar, salt."
    )
    assert icindekiler_ayikla(ham, kirp=True) == "Buğday unu, toz şeker, tuz"
    assert icindekiler_ayikla(ham).startswith("Buğday unu, toz şeker, tuz. (EN)")
    kisa = "Zutaten: Weizenmehl, Zucker. (EN) Ingredients: Wheat flour"
    assert icindekiler_ayikla(kisa, kirp=True) == "Weizenmehl, Zucker"
