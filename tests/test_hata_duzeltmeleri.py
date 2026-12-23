"""Masaüstü ve mobil denemesinde bulunan hataların düzeltmeleri için testler."""

import io

import pytest
from PIL import Image

from gida.aciklama import aciklama_olustur, icerik_metni_mi
from gida.alerjen import alerjenleri_bul, belirsiz_un
from gida.katki import katkilari_bul
from gida.ocr import _gorsel


def _alerjen(metin):
    r = alerjenleri_bul(metin)
    return set(r.icerir), set(r.icerebilir)


@pytest.mark.parametrize(
    ("metin", "icerir", "icerebilir"),
    [
        # Noktasız "içerebilir": yalnızca hemen öncesindeki alerjen öğeleri uyarıdır
        ("Şeker, buğday unu, süt tozu, emülgatör (soya lesitini), fındık ve yer fıstığı içerebilir.",
         {"gluten", "milk", "soybeans"}, {"nuts", "peanuts"}),
        ("Fındık, badem ve susam içerebilir.", set(), {"nuts", "sesame-seeds"}),
        ("Kakao [Fındık, antep fıstığı, badem ve buğday (gluten) içerebilir]", set(), {"nuts", "gluten"}),
        ("Buğday unu, şeker, tuz, fındık içerebilir.", {"gluten"}, {"nuts"}),
        # Almanca "Kann ... enthalten"
        ("Zucker, Kakaobutter. Kann Spuren von Haselnüssen enthalten.", set(), {"nuts"}),
        # Eksik sözcükler
        ("Ton balığı, zeytinyağı", {"fish"}, set()),
        ("makadamya, şeker", {"nuts"}, set()),
        ("mayonez, tuz", {"eggs"}, set()),
        # Sülfit karamel (E150b/d) sülfit alerjeni değildir
        ("su, renklendirici (amonyum sülfit karamel)", set(), set()),
        # Glutensiz belirtilmiş tahıl
        ("glutensiz yulaf, şeker", set(), set()),
        # Almanca "Eiweiß" protein demek, yumurta değil
        ("Eiweiß 6 g", set(), set()),
    ],
)  # fmt: skip
def test_alerjen_duzeltmeleri(metin, icerir, icerebilir):
    assert _alerjen(metin) == (icerir, icerebilir)


def test_belirsiz_un():
    assert belirsiz_un("un, su, maya")
    assert not belirsiz_un("buğday unu, su")
    assert not belirsiz_un("Un (buğday), su")
    a = aciklama_olustur("un, su, maya")
    assert "içermiyor" not in a.ozet
    assert any("Cinsi yazılmamış un" in m for m in a.bolumler["Alerjenler"])


@pytest.mark.parametrize(
    ("metin", "hayvansal"),
    [("Tavuk eti, tuz", True), ("şeker, bal", True), ("Kolajen, su", True),
     ("bal kabağı, su", False), ("Poivre et sel", False), ("tavuk aroması, tuz", False)],
)  # fmt: skip
def test_vegan(metin, hayvansal):
    dikkat = " ".join(aciklama_olustur(metin).bolumler["Dikkat edilmesi gerekenler"])
    assert ("vegan değil" in dikkat) is hayvansal


def test_kaynagi_yazili_katki_belirsiz_sayilmaz():
    dikkat = aciklama_olustur("emülgatör (E471 bitkisel), şeker").bolumler
    assert not dikkat["Dikkat edilmesi gerekenler"]
    assert aciklama_olustur("E471, şeker").bolumler["Dikkat edilmesi gerekenler"]


def test_aciklama_turkce():
    a = aciklama_olustur("PEYNİR, tuz")
    assert "süt (peynir)" in a.bolumler["Alerjenler"][0]
    assert "eiweiß" not in aciklama_olustur("Milch, Hühnereiweiß").metin.lower()
    assert "0,03 g" in aciklama_olustur("su", besin={"salt_100g": 0.03}).metin


def test_azo_renklendirici_uyarisi():
    assert "hareketlilik" in aciklama_olustur("şeker, E102").metin


@pytest.mark.parametrize(
    ("metin", "kodlar"),
    [("vitaminler (riboflavin, niasin)", []), ("renklendirici (riboflavin)", ["E101"]),
     ("Fettsäuren", []), ("Lactate", []), ("Üzüm. Kükürt dioksit içerebilir.", []),
     ("Kuru kayısı (kükürt dioksit)", ["E220"])],
)  # fmt: skip
def test_katki_duzeltmeleri(metin, kodlar):
    assert [k.kod for k in katkilari_bul(metin)] == kodlar


@pytest.mark.parametrize("metin", [".", "a", "12345", "   ", None])
def test_anlamsiz_metin(metin):
    assert not icerik_metni_mi(metin)
    assert "içindekiler bilgisi yok" in aciklama_olustur(metin).ozet


def test_anlamli_metin():
    assert icerik_metni_mi("Su")
    assert icerik_metni_mi("E102, E330")


def test_saydam_ve_buyuk_gorsel():
    b = io.BytesIO()
    Image.new("RGBA", (20, 20), (0, 0, 0, 0)).save(b, "PNG")
    assert _gorsel(b.getvalue()).getpixel((1, 1)) == (255, 255, 255)
    b = io.BytesIO()
    Image.new("1", (9000, 9000)).save(b, "PNG")
    with pytest.raises(ValueError, match="çok büyük"):
        _gorsel(b.getvalue())
