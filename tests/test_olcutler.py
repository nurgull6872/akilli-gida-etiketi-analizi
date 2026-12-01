"""Nutri-Score ölçütleri."""

import pytest

from gida.model.olcutler import makro_f1_guven_araligi, olc


def test_kusursuz_tahmin():
    y = list("abcdeabcde")
    sonuc = olc(y, y)
    assert sonuc["dogruluk"] == sonuc["makro_f1"] == sonuc["pm1_dogruluk"] == sonuc["qwk"] == 1


def test_bir_basamak_kayma_pm1_ile_dogru_sayilir():
    sonuc = olc(list("abcd"), list("bcde"))
    assert sonuc["dogruluk"] == 0
    assert sonuc["pm1_dogruluk"] == 1


def test_uzak_hata_qwk_yi_daha_cok_dusurur():
    yakin = olc(list("aabbccddee"), list("abbccddeed"))
    uzak = olc(list("aabbccddee"), list("aebeceaeee"))
    assert yakin["qwk"] > uzak["qwk"]


def test_hep_ayni_sinif_kappa_sifir():
    assert olc(list("abcde"), list("eeeee"))["qwk"] == pytest.approx(0)


def test_guven_araligi_tekrar_uretilebilir_ve_skoru_kapsar():
    y = list("abcde" * 40)
    t = list("abcdd" * 20 + "bbcde" * 20)
    a = makro_f1_guven_araligi(y, t, tekrar=200)
    assert a == makro_f1_guven_araligi(y, t, tekrar=200)
    assert a[0] <= olc(y, t)["makro_f1"] <= a[1]
