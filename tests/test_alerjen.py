"""Alerjen çıkarımı: gerçek etiketlerden alınmış zor örnekler."""

import pandas as pd
import pytest

from gida.alerjen import ALERJENLER, alerjenleri_bul, iz_uyarisi_var, sadelestir
from gida.model.alerjen_degerlendir import KISA_AD, _kisa_adlar, olcutler

ORNEKLER = [
    # (metin, içerir, içerebilir)
    (
        "Buğday unu, şeker, FINDIK (%13), süt tozu. Eser miktarda yer fıstığı ve susam içerebilir.",
        {"gluten", "nuts", "milk"},
        {"peanuts", "sesame-seeds"},
    ),
    ("Alerjen uyarısı: gluten içerir, eser miktarda fındık içerebilir", {"gluten"}, {"nuts"}),
    # Alerjen gibi görünen ama olmayanlar
    (
        "Bitkisel yağ (hindistan cevizi), badem sütü, kakao yağı, arpacık soğan, maltodekstrin",
        {"nuts"},  # badem sütü: süt değil ama badem
        set(),
    ),
    ("Krema (%75) [şeker, bitkisel yağ], un işlem maddesi (askorbik asit)", set(), set()),
    ("Şeker, laktik asit, soyulmuş elma, çam fıstığı, muskat cevizi", set(), set()),
    # Olumsuz ifadeler
    ("Pirinç, mısır. Gluten ve laktoz içermez. Sütsüz.", set(), set()),
    # Tesis / üretim hattı uyarıları: alerjen ifadeden önce yazılmış olsa da iz miktar
    (
        "Su, yumurta sarısı. Süt ürünü içeren ürünlerle aynı hatta üretilmektedir.",
        {"eggs"},
        {"milk"},
    ),
    ("Şeker. Bu ürün fındık kullanılan tesiste üretilmiştir.", set(), {"nuts"}),
    # Yazım farkları
    ("_yer-fıstığı_ %13,5, glüten, findik", {"peanuts", "gluten", "nuts"}, set()),
    (
        "kerevit, midye, sodyum metabisülfit",
        {"crustaceans", "molluscs", "sulphur-dioxide-and-sulphites"},
        set(),
    ),
    # Diğer diller
    (
        "Sugar, wheat flour, peanut butter, sesame butter, whey. May contain traces of nuts and soy.",
        {"gluten", "peanuts", "sesame-seeds", "milk"},
        {"nuts", "soybeans"},
    ),
    (
        "Farine de BLÉ, beurre de cacao, LAIT écrémé, œufs. Peut contenir des traces de céleri.",
        {"gluten", "milk", "eggs"},
        {"celery"},
    ),
    (
        "Zucker, Weizenmehl, Kakaobutter, Vollmilchpulver, Erdnüsse. Kann Spuren von Haselnüssen enthalten.",
        {"gluten", "milk", "peanuts"},
        {"nuts"},
    ),
    # Ondalık sayılardaki nokta cümle sonu sayılmaz
    ("Fındık 5.5%, şeker. Susam içerebilir.", {"nuts"}, {"sesame-seeds"}),
]


@pytest.mark.parametrize(("metin", "icerir", "icerebilir"), ORNEKLER)
def test_ornekler(metin, icerir, icerebilir):
    sonuc = alerjenleri_bul(metin)
    assert set(sonuc.icerir) == icerir
    assert set(sonuc.icerebilir) == icerebilir


def test_ayni_alerjen_hem_icerir_hem_iz_olabilir():
    sonuc = alerjenleri_bul("Antep fıstığı, süt tozu. Eser miktarda fındık içerebilir.")
    assert sonuc.icerir == ("milk", "nuts")
    assert sonuc.icerebilir == ("nuts",)


def test_adresteki_yer_adlari_alerjen_sayilmaz():
    metin = "Pirinç. Üretici: Cevizli Mahallesi Tugay Yolu Cad. Maltepe/İstanbul, Balıkesir şubesi"
    assert alerjenleri_bul(metin).bulgular == ()


def test_balik_adlari():
    assert alerjenleri_bul("Fasulye, orkinos, ayçiçek yağı").icerir == ("fish",)


def test_bos_metin():
    assert alerjenleri_bul(None).icerir == ()
    assert alerjenleri_bul("   ").bulgular == ()


def test_gerekce_ifadesi():
    bulgu = alerjenleri_bul("Peyniraltı suyu tozu").bulgular[0]
    assert (bulgu.alerjen, bulgu.tur) == ("milk", "icerir")
    assert bulgu.ifade == "Peyniraltı"  # özgün yazım, sadeleştirilmiş değil


def test_gerekce_ozgun_yazimla():
    sonuc = alerjenleri_bul("Şeker,  BUĞDAY unu, Vollmilchpulver. Eser miktarda FINDIK içerebilir.")
    assert {b.ifade for b in sonuc.bulgular} == {"BUĞDAY", "Vollmilchpulver", "FINDIK"}


def test_sadelestir():
    assert sadelestir("FINDIK İÇERİR, céleri, Weißmehl") == "findik icerir, celeri, weissmehl"


def test_iz_uyarisi_var():
    assert iz_uyarisi_var("Şeker. Fındık içerebilir.")
    assert iz_uyarisi_var("may contain traces of nuts")
    assert not iz_uyarisi_var("Şeker, fındık.")


def test_kisa_adlar_14_alerjeni_kapsar():
    assert set(KISA_AD.values()) == set(ALERJENLER)
    assert _kisa_adlar("sut, gluten") == frozenset({"milk", "gluten"})
    assert _kisa_adlar("") == frozenset()
    with pytest.raises(ValueError):
        _kisa_adlar("sut, fistik")


def test_olcutler():
    gercek = pd.Series([frozenset({"milk"}), frozenset({"milk", "nuts"}), frozenset()])
    tahmin = pd.Series([frozenset({"milk"}), frozenset({"milk"}), frozenset({"nuts"})])
    t = olcutler(gercek, tahmin)
    assert (t.loc["milk", "dp"], t.loc["milk", "yp"], t.loc["milk", "yn"]) == (2, 0, 0)
    assert (t.loc["nuts", "dp"], t.loc["nuts", "yp"], t.loc["nuts", "yn"]) == (0, 1, 1)
    assert t.loc["mikro", "kesinlik"] == pytest.approx(2 / 3, abs=1e-3)
    assert t.loc["mikro", "duyarlilik"] == pytest.approx(2 / 3, abs=1e-3)


def test_soymak_fiili_soya_degil():
    assert alerjenleri_bul("Dana eti, tuz. Kılıfını soyarak tüketiniz.").icerir == ()
    assert alerjenleri_bul("Şeker, soya lesitini.").icerir == ("soybeans",)
