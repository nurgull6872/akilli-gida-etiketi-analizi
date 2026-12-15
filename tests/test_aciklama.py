from gida.aciklama import aciklama_olustur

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
    uygun = a.bolumler["Kimler için uygun değil"]
    assert "Gluten içerdiği için glutensiz beslenenlere uygun değil." in uygun
    assert "Süt içerdiği için vegan değil." in uygun
    katki = a.bolumler["Katkı maddeleri (2)"]
    assert katki[0] == "lesitin (E322) ve potasyum sorbat (E202)"
    assert any("EFSA" in m and "E202" in m for m in katki)
    assert a.metin.endswith(a.uyari)


def test_yalnizca_kesin_sonuclar():
    a = aciklama_olustur("Pirinç, su, tuz.")
    assert a.ozet.startswith(
        "Bildirimi zorunlu alerjen içermiyor görünüyor; katkı maddesi bulunmadı"
    )
    # Alerjen bulunmaması vegan ya da glutensiz olduğunu göstermez: hiçbir şey söylenmez
    assert a.bolumler["Kimler için uygun değil"] == []
    a = aciklama_olustur("Mısır unu. Eser miktarda buğday içerebilir.")
    assert a.bolumler["Kimler için uygun değil"] == [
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
