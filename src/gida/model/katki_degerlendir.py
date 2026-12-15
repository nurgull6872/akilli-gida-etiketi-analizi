"""Katkı maddesi çıkarımının (`gida.katki`) değerlendirilmesi.

    off   Open Food Facts'in `additives_tags` etiketleriyle karşılaştırma. Bu etiketler Open
          Food Facts'in kendi ayrıştırıcısıyla, aynı taksonomiden üretiliyor; bağımsız bir
          doğru cevap değil. Ölçülen: Open Food Facts'in bulduklarını ne kadar yeniden
          bulabildiğimiz (duyarlılık) ve ondan farklı bulduklarımız (kesinlik). Farklar
          ayrıca kaydedilir ve elle incelenir.
    elle  Elle etiketlenmiş ürünlerle (`data/katki_etiketli*.csv`), alerjendeki gibi.

Karşılaştırma ana E-kodu düzeyinde yapılır (E322i → E322; bkz. gida.katki.ana_kod).

    python -m gida.model.katki_degerlendir off
    python -m gida.model.katki_degerlendir etiketleme-dosyasi --kume test
    python -m gida.model.katki_degerlendir elle --kume test
"""

import argparse
import re

import numpy as np
import pandas as pd

from gida.alerjen import sadelestir
from gida.ayarlar import PROJE_KOKU, RAPORLAR, SEED
from gida.katki import ana_kod, katkilari_bul
from gida.veri.kesif import etiketler
from gida.veri.yukle import veri_kumesi

RAPOR = RAPORLAR / "katki"
ETIKETLI = {
    "gelistirme": PROJE_KOKU / "data" / "katki_etiketli.csv",
    "test": PROJE_KOKU / "data" / "katki_etiketli_test.csv",
}
KUME_BOYUTU = {"gelistirme": 50, "test": 50}
N_AB = 50_000


def _kodlar(liste) -> frozenset:
    return frozenset(ana_kod(k) for k in liste if re.match(r"e\d", k))


def tahmin_et(metinler: pd.Series) -> pd.DataFrame:
    sonuclar = metinler.map(katkilari_bul)
    return pd.DataFrame(
        {
            "tahmin": sonuclar.map(lambda s: frozenset(ana_kod(k.kod) for k in s)),
            "gerekce": sonuclar.map(lambda s: "; ".join(f"{k.kod}={k.ifade}" for k in s)),
        },
        index=metinler.index,
    )


def olcutler(gercek: pd.Series, tahmin: pd.Series, en_sik: int = 25) -> pd.DataFrame:
    """Mikro kesinlik/duyarlılık/F1 ve en sık `en_sik` katkı maddesi için ayrı ayrı."""
    gercek, tahmin = list(gercek), list(tahmin)
    sayac: dict[str, list[int]] = {}
    for g, t in zip(gercek, tahmin, strict=True):
        for k in g | t:
            s = sayac.setdefault(k, [0, 0, 0])
            s[0] += k in g and k in t
            s[1] += k in t and k not in g
            s[2] += k in g and k not in t
    tablo = pd.DataFrame(sayac, index=["dp", "yp", "yn"]).T
    tablo["destek"] = tablo.dp + tablo.yn
    tablo = tablo.sort_values("destek", ascending=False)
    ust = tablo.head(en_sik).copy()
    ust.loc["mikro"] = tablo[["dp", "yp", "yn", "destek"]].sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        ust["kesinlik"] = ust.dp / (ust.dp + ust.yp)
        ust["duyarlilik"] = ust.dp / (ust.dp + ust.yn)
        ust["f1"] = 2 * ust.dp / (2 * ust.dp + ust.yp + ust.yn)
    ust.index = [i.upper() if i != "mikro" else i for i in ust.index]
    return ust.round(3)


def degerlendir_off() -> dict[str, pd.DataFrame]:
    # Türkiye ürünlerinin hepsi + Avrupa havuzunun sabit rastgele sıradaki ilk N ürünü
    # (çıkarım metin başına ~3 ms; 420 bin metnin hepsi ~20 dakika sürer)
    df = veri_kumesi(
        n_ab=N_AB, sutunlar=["code", "grup", "ic_dil", "ingredients_text", "additives_tags"]
    )
    df = df[df.ingredients_text.notna()].copy()
    df["bolge"] = np.where(df.grup == "AB", "AB", "TR")
    df["off"] = etiketler(df.additives_tags).map(_kodlar)
    df = df.join(tahmin_et(df.ingredients_text))
    RAPOR.mkdir(parents=True, exist_ok=True)

    sonuc = {}
    for bolge in ["TR", "AB"]:
        d = df[(df.bolge == bolge) & df.additives_tags.notna()]
        sonuc[f"off_{bolge}"] = olcutler(d.off, d.tahmin)
        sonuc[f"off_{bolge}"].to_csv(RAPOR / f"off_{bolge}.csv")

    # Kapsam: katkı maddesi bulunan ürün oranı (metni olan bütün ürünlerde)
    grup = df.grup
    kapsam = pd.DataFrame(
        {
            "OFF'ta katkı olan %": (df.off.str.len() > 0).groupby(grup).mean() * 100,
            "çıkarımla katkı bulunan %": (df.tahmin.str.len() > 0).groupby(grup).mean() * 100,
            "ort. katkı sayısı (OFF)": df.off.str.len().groupby(grup).mean(),
            "ort. katkı sayısı (çıkarım)": df.tahmin.str.len().groupby(grup).mean(),
        }
    ).round(2)
    kapsam["ürün"] = df.grup.value_counts()
    kapsam.to_csv(RAPOR / "kapsam.csv")
    sonuc["kapsam"] = kapsam

    # Türkiye ürünlerinde farklar: elle incelemek için
    tr = df[df.bolge == "TR"]
    fark = tr[tr.off != tr.tahmin].assign(
        eksik=lambda d: [sorted(g - t) for g, t in zip(d.off, d.tahmin, strict=True)],
        fazla=lambda d: [sorted(t - g) for g, t in zip(d.off, d.tahmin, strict=True)],
    )
    fark[["code", "ic_dil", "eksik", "fazla", "gerekce", "ingredients_text"]].to_csv(
        RAPOR / "off_tr_farklar.csv", index=False
    )
    sonuc["tr_farklar"] = fark
    return sonuc


def etiketleme_dosyasi_olustur(kume: str, seed: int = SEED) -> None:
    """Elle etiketlenecek Türkiye ürünleri. Tahminler dosyaya yazılmaz.

    Alerjen etiketleme kümelerindeki ürünler de seçilmez: aynı ürünleri ikinci kez okumak
    yerine yeni ürünler görülsün.
    """
    from gida.model.alerjen_degerlendir import ETIKETLI as ALERJEN_ETIKETLI

    hedef = ETIKETLI[kume]
    if hedef.exists():
        raise FileExistsError(f"{hedef} zaten var; elle girilmiş etiketler silinmesin.")
    df = veri_kumesi(sutunlar=["code", "grup", "ic_dil", "ingredients_text"])
    aday = df[(df.grup != "AB") & (df.ic_dil == "tr") & df.ingredients_text.notna()]
    for yol in [*ETIKETLI.values(), *ALERJEN_ETIKETLI.values()]:
        if yol.exists():
            aday = aday[~aday.code.isin(pd.read_csv(yol, dtype={"code": str}).code)]
    secim = aday.sample(KUME_BOYUTU[kume], random_state=seed).sort_values("code")
    secim[["code", "grup", "ingredients_text"]].assign(kontrol="", katkilar="").to_csv(
        hedef, index=False
    )
    print(f"{len(secim)} ürün yazıldı: {hedef}")


# Elle etiketlerde belli bir katkıyı göstermeyen sınıf adları: ölçümde sayılmaz
_SINIF_ADLARI = {
    "renklendirici", "renklendiriciler", "kabartici", "kabarticilar", "kivam arttirici",
    "kivam artirici", "asitlik duzenleyici", "asitlik duzenleyiciler", "emulsifiye edici tuzlar",
    "emulgator", "emulgatorler", "stabilizor", "koruyucu", "tatlandirici", "aroma verici",
}  # fmt: skip
# Tek başına belirsiz olup elle etiketlerde renklendirici anlamında yazılan adlar
_ELLE_EK = {"karamel": "e150"}


def _elle_kodlar(deger) -> frozenset:
    """'E330, E322, sitrik asit' gibi girdilerden ana kodlar (adlar da kabul edilir)."""
    if not isinstance(deger, str) or not deger.strip() or deger.strip().lower() == "yok":
        return frozenset()
    kodlar = set()
    for parca in deger.split(","):
        parca = parca.strip()
        if not parca:
            continue
        sade = sadelestir(parca).strip()
        if sade in _SINIF_ADLARI:
            continue
        if sade in _ELLE_EK:
            kodlar.add(_ELLE_EK[sade])
            continue
        bulunan = katkilari_bul(parca)
        if len(bulunan) != 1:
            raise ValueError(f"Tanınmayan katkı maddesi: {parca!r} (E-kodu yazın, ör. E330)")
        kodlar.add(ana_kod(bulunan[0].kod))
    return frozenset(kodlar)


def degerlendir_elle(kume: str) -> dict[str, pd.DataFrame]:
    """`katkilar` sütununa ürünün katkı maddeleri E-kodlarıyla virgülle yazılır; bakılan
    her satırın `kontrol` sütununa `x` konur."""
    yol = ETIKETLI[kume]
    elle = pd.read_csv(yol, dtype={"code": str}, keep_default_na=False)
    elle = elle[elle.kontrol.str.strip().str.lower() == "x"].reset_index(drop=True)
    if elle.empty:
        raise ValueError(f"{yol.name} içinde kontrol sütunu 'x' olan satır yok.")
    gercek = elle.katkilar.map(_elle_kodlar)
    tahmin = tahmin_et(elle.ingredients_text)
    tablo = olcutler(gercek, tahmin.tahmin)
    RAPOR.mkdir(parents=True, exist_ok=True)
    tablo.to_csv(RAPOR / f"elle_{kume}.csv")
    hatalar = elle.assign(
        eksik=[sorted(g - t) for g, t in zip(gercek, tahmin.tahmin, strict=True)],
        fazla=[sorted(t - g) for g, t in zip(gercek, tahmin.tahmin, strict=True)],
        gerekce=tahmin.gerekce,
    )
    hatalar = hatalar[(hatalar.eksik.str.len() > 0) | (hatalar.fazla.str.len() > 0)]
    hatalar.to_csv(RAPOR / f"elle_{kume}_hatalar.csv", index=False)
    return {"olcutler": tablo, "hatalar": hatalar}


def main() -> None:
    ayristirici = argparse.ArgumentParser(prog="python -m gida.model.katki_degerlendir")
    ayristirici.add_argument("adim", choices=["off", "etiketleme-dosyasi", "elle"])
    ayristirici.add_argument("--kume", choices=list(ETIKETLI), default="test")
    argumanlar = ayristirici.parse_args()
    if argumanlar.adim == "off":
        sonuc = degerlendir_off()
        for ad in ["off_TR", "off_AB"]:
            print(f"\n{ad}\n{sonuc[ad].loc[['mikro'], ['kesinlik', 'duyarlilik', 'f1']]}")
        print(f"\n{sonuc['kapsam']}")
    elif argumanlar.adim == "etiketleme-dosyasi":
        etiketleme_dosyasi_olustur(argumanlar.kume)
    else:
        print(degerlendir_elle(argumanlar.kume)["olcutler"])


if __name__ == "__main__":
    main()
