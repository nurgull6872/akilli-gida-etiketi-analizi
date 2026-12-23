import json

from gida.aciklama import SOZLUK_YOLU, aciklama_olustur, katki_bilgisi

METIN = (
    "Buğday unu, şeker, yağsız süt tozu, emülgatör (soya lesitini), "
    "koruyucu (potasyum sorbat). Fındık içerebilir."
)


def test_bolumler():
    a = aciklama_olustur(METIN, nutriscore="d")
    assert a.ozet == "Gluten, süt ve soya içeriyor; 2 katkı maddesi var. Nutri-Score: D."
    assert a.bolumler["Alerjenler"] == [
        "İçerir: gluten (buğday), süt ve soya",
        "Eser miktarda içerebilir: sert kabuklu meyveler",
    ]
    uygun = a.bolumler["Dikkat edilmesi gerekenler"]
    assert "Gluten içerdiği için glutensiz beslenenlere uygun değil." in uygun
    assert "Süt içerdiği için vegan değil." in uygun
    katki = a.bolumler["Katkı maddeleri (2)"]
    assert katki[0].startswith("Lesitin (E322): Yağ ile suyun")
    assert katki[1].startswith("Potasyum sorbat (E202): Küf ve maya")
    assert any("EFSA" in m and "E202" in m for m in katki)
    assert a.metin.endswith(a.uyari)


def test_yalnizca_kesin_sonuclar():
    a = aciklama_olustur("Pirinç, su, tuz.")
    assert a.ozet.startswith(
        "Bildirimi zorunlu alerjen içermiyor görünüyor; katkı maddesi bulunmadı"
    )
    # Alerjen bulunmaması vegan ya da glutensiz olduğunu göstermez: hiçbir şey söylenmez
    assert a.bolumler["Dikkat edilmesi gerekenler"] == []
    a = aciklama_olustur("Mısır unu. Eser miktarda buğday içerebilir.")
    assert a.bolumler["Dikkat edilmesi gerekenler"] == [
        "Gluten bulaşma riski var; çölyak hastaları için uygun olmayabilir."
    ]


def test_metin_yok():
    a = aciklama_olustur(None, urun_adi="Ürün")
    assert (
        a.ozet
        == "Ürün: Bu ürünün içindekiler bilgisi yok; alerjen ve katkı maddesi değerlendirilemedi."
    )
    assert all(not m for m in a.bolumler.values())


def test_besin_degerleri():
    besin = {"fat_100g": 20, "saturated_fat_100g": 1.0, "sugars_100g": 10.25, "salt_100g": None}
    a = aciklama_olustur("Su.", besin=besin)
    assert a.bolumler["Besin değeri"] == [
        "Yağ yüksek: 100 g'da 20 g",
        "Doymuş yağ düşük: 100 g'da 1 g",
        "Şeker orta: 100 g'da 10,2 g",
    ]


def test_bilgi_tabani_gecerli():
    bilgi = katki_bilgisi()
    sozluk = json.loads(SOZLUK_YOLU.read_text(encoding="utf-8"))["katkilar"]
    assert len(bilgi) >= 60
    for kod, r in bilgi.items():
        assert kod in sozluk or kod == "e14xx", kod
        assert r["aciklama"].strip().endswith("."), kod
        assert r["vegan"] in {"", "değil", "kaynağa bağlı"}, kod


def test_bilgi_tabani_kullanilir():
    a = aciklama_olustur("Şeker, renklendirici (karmin), E471, E150a, E999.")
    katki = a.bolumler["Katkı maddeleri (4)"]
    assert katki[0].startswith("Karmin (E120): Koşinil böceklerinden")
    assert katki[1].startswith("Yağ asitlerinin mono ve digliseritleri (E471): ")
    assert katki[2].startswith("Sade karamel (E150a): Şekerin ısıtılmasıyla")  # alt tür → E150
    assert katki[3] == "Diğer: quillaia extract (E999)"  # bilgi tabanında yok: yalnızca adı
    # Hayvansal katkı varsa "kaynağa bağlı" uyarısı gereksizdir
    assert a.bolumler["Dikkat edilmesi gerekenler"] == ["Karmin (E120) içerdiği için vegan değil."]


def test_bos_nutriscore_ve_ad():
    a = aciklama_olustur("Su, tuz.", nutriscore=float("nan"), urun_adi=float("nan"))
    assert "Nutri-Score" not in a.metin


def test_jelatin_vegan_degil():
    def uygun(metin):
        return aciklama_olustur(metin).bolumler.get("Dikkat edilmesi gerekenler", [])

    assert "Jelatin içerdiği için vegan değil." in uygun("Glikoz şurubu, şeker, jelatin, aroma.")
    assert "Süt ve jelatin içerdiği için vegan değil." in uygun("Şeker, süt tozu, sığır jelatini.")
    assert "Jelatin içerdiği için vegan değil." in uygun("Sugar, glucose syrup, GELATINE.")
    assert "Jelatin içerdiği için vegan değil." in uygun("Glukosesirup, Zucker, Rindergelatine.")
    assert "Jelatin içerdiği için vegan değil." in uygun("Şeker, YENİLEBİLİR SIĞIR JELATİNİ.")
    for metin in (
        "Şeker, bitkisel jelatin.",
        "Şeker, glikoz şurubu. Jelatinsizdir.",
        "Mısır unu, jelatinize mısır nişastası.",
        "Zucker, gelatinierte Maisstärke.",
    ):
        assert not any("vegan değil" in u for u in uygun(metin)), metin
