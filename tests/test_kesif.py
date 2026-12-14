"""Keşifsel analiz yardımcıları."""

import pandas as pd

from gida.veri import kesif


def test_metin_uzunlugu():
    u = kesif.metin_uzunlugu(pd.Series(["Şeker,  Fındık (%13)", "", None, "SU"]))
    assert u.karakter.tolist()[0] == len("şeker, fındık (%13)")
    assert u.kelime.tolist()[0] == 3  # şeker, fındık, 13
    assert u.karakter.isna().tolist() == [False, True, True, False]


def test_etiketler():
    s = kesif.etiketler(pd.Series(["en:milk, en:gluten,en:milk", "", None, "fr:lait"]))
    assert s.tolist() == [["milk", "gluten"], [], [], ["lait"]]


def test_etiket_sikligi_paydasi_dolu_urunler():
    df = pd.DataFrame(
        {
            "grup": ["TR", "TR", "TR", "AB", "AB"],
            "allergens": ["en:milk,en:gluten", "en:milk", None, "en:gluten", "en:nuts"],
        }
    )
    t = kesif.etiket_sikligi(df, "allergens")
    # TR'de alerjeni dolu 2 ürün var (boş olan sayılmaz): süt ikisinde, gluten birinde
    assert t.loc["milk", "TR"] == 100.0
    assert t.loc["gluten", "TR"] == 50.0
    assert t.loc["gluten", "AB"] == 50.0
    assert t.attrs["payda"] == {"TR": 2, "AB": 2}
    assert set(t.index) == {"milk", "gluten", "nuts"}


def test_iceren_orani():
    df = pd.DataFrame(
        {
            "sinif": ["a", "a", "e", "e"],
            "ingredients_tags": ["en:water", "en:sugar,en:water", "en:sugar", None],
        }
    )
    t = kesif.iceren_orani(df, "ingredients_tags", ["sugar"], ["sinif"])
    assert t.loc["a", "sugar"] == 50.0
    assert t.loc["e", "sugar"] == 100.0  # boş metinli ürün sayılmaz
    assert t.loc["e", "n"] == 1


def test_kucuk_gorsel_url():
    url = "https://images.openfoodfacts.org/images/products/869/123/front_tr.12.400.jpg"
    assert kesif.kucuk_gorsel_url(url).endswith("front_tr.12.200.jpg")
    assert kesif.kucuk_gorsel_url(url.replace(".400.", ".full."), 100).endswith(".12.100.jpg")


def test_ornek_sec_tekrar_uretilebilir():
    df = pd.DataFrame({"sinif": list("aaaabbbbcc"), "x": range(10)})
    a = kesif.ornek_sec(df, "sinif", 2, seed=42)
    assert a.equals(kesif.ornek_sec(df, "sinif", 2, seed=42))
    assert a.sinif.value_counts().to_dict() == {"a": 2, "b": 2, "c": 2}
