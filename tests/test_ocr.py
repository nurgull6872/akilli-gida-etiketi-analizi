import numpy as np
import pytest

from gida.model import icindekiler_ayirici as ayirici
from gida.model.ocr_degerlendir import _prf, kelime_geri_cagirma
from gida.ocr import (
    _satirlari_birlestir,
    _yakin_baslik,
    icindekiler_ayikla,
    icindekiler_bul,
    metin_oku,
)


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


def test_ocr_bozdugu_baslik_bulunur():
    assert icindekiler_ayikla("Saray Mantı. Jondekiler. Buğday unu, su") == "Buğday unu, su"
    assert icindekiler_ayikla("Siyah Zeytin İçindekil r: Zeytin, tuz") == "Zeytin, tuz"
    # Cümle içinde benzeyen kelimeler ve noktalama gelmeyen yerler başlık sayılmaz
    assert _yakin_baslik("Tıbbi kullanım için değildir. Gluten içermez.") is None
    assert _yakin_baslik("İçindekiler listesine bakınız") is None


class SahteParcaModeli:
    """Kelimesinde "un", "seker" ya da "tuz" geçen parçayı içindekiler sayar."""

    def predict_proba(self, parcalar):
        p = [
            0.95 if any(k in x.lower() for k in ("un", "şeker", "tuz")) else 0.05 for x in parcalar
        ]
        return np.column_stack([1 - np.array(p), p])


def test_icindekiler_bul(monkeypatch):
    sahte = {"model": SahteParcaModeli(), "puan_esigi": 0.3}
    monkeypatch.setattr(ayirici, "yukle", lambda: sahte)
    assert icindekiler_bul("İçindekiler: Su, tuz.") == ("Su, tuz", "baslik")
    # Başlık yok: bloğun başından metnin sonuna kadar
    metin, yontem = icindekiler_bul("Firma A.Ş. İstanbul. Buğday unu, şeker, tuz, maya. Net 200 g")
    assert yontem == "model" and metin.startswith("Buğday unu") and metin.endswith("Net 200 g")
    # Liste yok (adres, tablo): boş
    assert icindekiler_bul("Firma A.Ş. Organize Sanayi Bölgesi No:3. Enerji 480 kcal") == (
        "",
        "model",
    )
    assert icindekiler_bul("") == ("", "bos")
    # Model dosyası yoksa eski davranış: metnin tamamı
    monkeypatch.setattr(ayirici, "yukle", lambda: None)
    assert icindekiler_bul("Su, şeker.") == ("Su, şeker", "tamami")


def test_blok_secimi():
    p = np.array([0.1, 0.9, 0.8, 0.2, 0.9, 0.1])
    assert ayirici.blok_sec(p, 0.3) == (1, 4)
    assert ayirici.blok_sec(np.array([0.1, 0.55, 0.2]), 0.3) is None  # tek zayıf parça yetmez
    assert ayirici.blok_sec(np.array([]), 0.3) is None


def test_otomatik_etiket():
    ham = "Buğday unu, şeker, tuz. Üretici: Örnek Gıda A.Ş. İstanbul"
    ref = "Buğday unu, şeker, tuz. Serin ve kuru yerde saklayınız. Üretici: Örnek Gıda"
    etiket = dict(ayirici.etiketle(ham, ref))
    assert etiket["Buğday unu"] == 1 and etiket["tuz"] == 1
    # Referanstaki üretici kısmı karşılaştırmadan önce kesilir, bu yüzden adres "değil" sayılır
    assert etiket["Üretici: Örnek Gıda A.Ş"] == 0 and etiket["İstanbul"] == 0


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
