"""Katkı maddesi çıkarımı: gerçek etiketlerdeki yazımlar."""

import pytest

from gida.katki import ana_kod, katkilari_bul
from gida.model.katki_degerlendir import _elle_kodlar, olcutler


def kodlar(metin):
    return [k.kod for k in katkilari_bul(metin)]


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        # Türk etiketlerindeki yaygın adlar (taksonomide olmayan yazımlar)
        ("emülgatör (ayçiçek lesitini), kabartıcı (sodyum hidrojen karbonat)", ["E322", "E500"]),
        ("yağ asitlerinin mono ve digliseritleri, amonyum hidrojen karbonat", ["E471", "E503"]),
        ("modifiye mısır nişastası, keçi boynuzu gamı", ["E14XX", "E410"]),
        # E-kodu yazımları
        ("E330, E 322(i), e-500 ii, E150d", ["E330", "E322", "E500", "E150d"]),
        ("renklendirici (E150d)", ["E150d"]),
        # Aynı katkı hem adla hem kodla: bir kez sayılır
        ("sitrik asit (E330), Sitrik Asit", ["E330"]),
        # Diğer diller
        (
            "Sugar, citric acid, sodium bicarbonate, xanthan gum, E 202",
            ["E330", "E500", "E415", "E202"],
        ),
        ("Zucker, Milchsäure, Citronensäure", ["E270", "E330"]),
        ("Sucre, acide citrique, gomme de guar, E 471", ["E330", "E412", "E471"]),
        # Katkı maddesi olmayanlar
        ("Şeker, karamel, tuz, aroma verici, doğal aroma", []),
        ("E3304 numaralı parti, fe 330", []),
    ],
)
def test_ornekler(metin, beklenen):
    assert kodlar(metin) == beklenen


def test_ad_ve_gerekce():
    k = katkilari_bul("Koruyucu: Potasyum Sorbat")[0]
    assert (k.kod, k.ad, k.ifade) == ("E202", "potasyum sorbat", "Potasyum Sorbat")
    assert "koruyucu" in k.siniflar


def test_ana_kod():
    assert ana_kod("e322i") == "e322"
    assert ana_kod("E500(ii)") == "e500"
    assert ana_kod("e150d") == "e150d"
    assert ana_kod("e14xx") == "e14xx"


def test_bos_metin():
    assert katkilari_bul(None) == ()
    assert katkilari_bul("") == ()


def test_elle_kodlar():
    assert _elle_kodlar("E330, E322i, sitrik asit") == frozenset({"e330", "e322"})
    assert _elle_kodlar("Yok") == frozenset()
    with pytest.raises(ValueError):
        _elle_kodlar("bilinmeyen madde")


def test_olcutler():
    gercek = [frozenset({"e330", "e322"}), frozenset({"e330"})]
    tahmin = [frozenset({"e330"}), frozenset({"e330", "e500"})]
    t = olcutler(gercek, tahmin)
    assert (t.loc["mikro", "dp"], t.loc["mikro", "yp"], t.loc["mikro", "yn"]) == (2, 1, 1)
    assert t.loc["E330", "f1"] == 1.0


def test_karamel_yalniz_renklendirici_baglaminda():
    assert [k.kod for k in katkilari_bul("Su, renklendirici (karamel)")] == ["E150"]
    assert [k.kod for k in katkilari_bul("Renklendirici (karamel E150d)")] == ["E150d"]
    assert katkilari_bul("Karamel parçacıkları") == ()


def test_kisa_kisaltmalar_ve_jelatin():
    assert [k.kod for k in katkilari_bul("antioksidan (BHT, BHA)")] == ["E321", "E320"]
    assert katkilari_bul("sığır jelatini, jelatin") == ()


def test_elle_sinif_adlari_sayilmaz():
    assert _elle_kodlar("renklendirici, karamel, stevya") == frozenset({"e150", "e960"})


def test_hidrojenize_yag_e949_degil():
    assert katkilari_bul("graisse de palme hydrogénée, Hydrogéné") == ()
    assert [k.kod for k in katkilari_bul("ambalaj gazı (E949)")] == ["E949"]
