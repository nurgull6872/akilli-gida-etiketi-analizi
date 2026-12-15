"""Alerjen çıkarımının (`gida.alerjen`) değerlendirilmesi.

İki karşılaştırma:
    off      Open Food Facts etiketleriyle: `allergens` (içerir) ve `traces_tags`
             (içerebilir). Bu etiketler gerçek doğru cevap değil: kısmen Open Food Facts'in
             kendi otomatik çıkarımından geliyor, kısmen kullanıcılar giriyor ve eksik ya da
             hatalı olabiliyor. Bu yüzden sonuç "doğruluk" değil, "uyum" olarak okunmalı.
             Hata örnekleri, kuralları geliştirmek için ayrıca kaydedilir.
    elle     `data/alerjen_etiketli*.csv` içindeki elle etiketlenmiş Türkiye ürünleriyle.
             Asıl ölçüt bu. Dosyadaki `icerir` ve `icerebilir` sütunları doldurulduktan sonra
             çalıştırılır (bkz. etiketleme_dosyasi_olustur).

    python -m gida.model.alerjen_degerlendir off
    python -m gida.model.alerjen_degerlendir etiketleme-dosyasi --kume test   # bir kez
    python -m gida.model.alerjen_degerlendir elle --kume gelistirme
    python -m gida.model.alerjen_degerlendir elle --kume test
"""

import argparse

import numpy as np
import pandas as pd

from gida.alerjen import ALERJENLER, alerjenleri_bul, iz_uyarisi_var
from gida.ayarlar import PROJE_KOKU, RAPORLAR, SEED
from gida.veri.kesif import etiketler
from gida.veri.yukle import veri_kumesi

RAPOR = RAPORLAR / "alerjen"
# İki elle etiketlenmiş küme:
#   gelistirme  İlk 100 ürün. Hataları incelenip sözlük buna bakılarak geliştirildi; bu yüzden
#               buradaki skor gerçekte olduğundan iyi görünür.
#   test        Ayrı 50 ürün. Sözlük geliştirilirken hiç bakılmaz; asıl ölçüt budur.
ETIKETLI = {
    "gelistirme": PROJE_KOKU / "data" / "alerjen_etiketli.csv",
    "test": PROJE_KOKU / "data" / "alerjen_etiketli_test.csv",
}
KUME_BOYUTU = {"gelistirme": 100, "test": 50}

# Elle etiketlemede kullanılan kısa Türkçe adlar → Open Food Facts adları
KISA_AD = {
    "gluten": "gluten", "kabuklu": "crustaceans", "yumurta": "eggs", "balik": "fish",
    "yerfistigi": "peanuts", "soya": "soybeans", "sut": "milk", "sertkabuklu": "nuts",
    "kereviz": "celery", "hardal": "mustard", "susam": "sesame-seeds", "sulfit":
    "sulphur-dioxide-and-sulphites", "acibakla": "lupin", "yumusakca": "molluscs",
}  # fmt: skip


def _kume(liste) -> frozenset:
    return frozenset(a for a in liste if a in ALERJENLER)


def tahmin_et(metinler: pd.Series) -> pd.DataFrame:
    """Her metin için `icerir`, `icerebilir` (alerjen kümeleri) ve gerekçe ifadeleri."""
    sonuclar = metinler.map(alerjenleri_bul)
    return pd.DataFrame(
        {
            "tahmin_icerir": sonuclar.map(lambda s: frozenset(s.icerir)),
            "tahmin_icerebilir": sonuclar.map(lambda s: frozenset(s.icerebilir)),
            "gerekce": sonuclar.map(
                lambda s: "; ".join(f"{b.alerjen}={b.ifade} ({b.tur})" for b in s.bulgular)
            ),
        },
        index=metinler.index,
    )


def olcutler(gercek: pd.Series, tahmin: pd.Series) -> pd.DataFrame:
    """Alerjen bazında kesinlik, duyarlılık ve F1; ayrıca mikro ve makro ortalama.

    `gercek` ve `tahmin` her ürün için bir alerjen kümesi. Mikro ortalama bütün
    (ürün, alerjen) çiftlerini birlikte sayar; makro ortalama her alerjene eşit ağırlık verir
    (en az 5 gerçek örneği olan alerjenler üzerinden).
    """
    satirlar = []
    for alerjen in ALERJENLER:
        g = gercek.map(lambda k, a=alerjen: a in k).to_numpy()
        t = tahmin.map(lambda k, a=alerjen: a in k).to_numpy()
        satirlar.append(
            {
                "alerjen": alerjen,
                "dp": int((g & t).sum()),
                "yp": int((~g & t).sum()),
                "yn": int((g & ~t).sum()),
            }
        )
    tablo = pd.DataFrame(satirlar).set_index("alerjen")
    toplam = tablo.sum().rename("mikro")
    tablo = pd.concat([tablo, toplam.to_frame().T])
    tablo["destek"] = tablo.dp + tablo.yn
    with np.errstate(divide="ignore", invalid="ignore"):
        tablo["kesinlik"] = tablo.dp / (tablo.dp + tablo.yp)
        tablo["duyarlilik"] = tablo.dp / (tablo.dp + tablo.yn)
        tablo["f1"] = 2 * tablo.dp / (2 * tablo.dp + tablo.yp + tablo.yn)
    yeterli = tablo.drop(index="mikro").query("destek >= 5")
    tablo.loc["makro", ["kesinlik", "duyarlilik", "f1"]] = yeterli[
        ["kesinlik", "duyarlilik", "f1"]
    ].mean()
    tablo.loc["makro", "destek"] = len(yeterli)  # makro satırında: ortalamaya giren alerjen sayısı
    return tablo.round(3)


def _bolge(df: pd.DataFrame) -> pd.Series:
    return np.where(df.grup == "AB", "AB", "TR")


def degerlendir_off() -> dict[str, pd.DataFrame]:
    """Open Food Facts etiketleriyle uyum. Tablolar `reports/alerjen/` altına yazılır."""
    df = veri_kumesi(
        sutunlar=["code", "grup", "ic_dil", "ingredients_text", "allergens", "traces_tags"]
    )
    df = df[df.ingredients_text.notna()].copy()
    df["off_icerir"] = etiketler(df.allergens).map(_kume)
    df["off_icerebilir"] = etiketler(df.traces_tags).map(_kume)
    df["bolge"] = _bolge(df)
    # Yalnızca en az bir sütunu dolu ürünler: boş etiket "alerjen yok" demek değil
    icerir_dolu = df.allergens.notna() & (df.off_icerir.str.len() > 0)
    iz_dolu = df.traces_tags.notna() & (df.off_icerebilir.str.len() > 0)
    df = df[icerir_dolu | iz_dolu].copy()
    print(f"Değerlendirilen ürün: {df.bolge.value_counts().to_dict()}")
    df = df.join(tahmin_et(df.ingredients_text))

    RAPOR.mkdir(parents=True, exist_ok=True)
    sonuc = {}
    for bolge in ["TR", "AB"]:
        d = df[df.bolge == bolge]
        ic = d[d.off_icerir.str.len() > 0]
        iz = d[d.off_icerebilir.str.len() > 0]
        sonuc[f"icerir_{bolge}"] = olcutler(ic.off_icerir, ic.tahmin_icerir)
        sonuc[f"icerebilir_{bolge}"] = olcutler(iz.off_icerebilir, iz.tahmin_icerebilir)
        # Open Food Facts'teki iz miktar bilgisinin çoğu içindekiler metninde geçmiyor
        # (ambalajın başka yerinden ayrıca girilmiş). Metinden çıkarılabilecek olanı ölçmek
        # için yalnızca metninde uyarı ifadesi geçen ürünler:
        uyarili = iz[iz.ingredients_text.map(iz_uyarisi_var)]
        sonuc[f"icerebilir_uyarili_{bolge}"] = olcutler(
            uyarili.off_icerebilir, uyarili.tahmin_icerebilir
        )
    for ad, tablo in sonuc.items():
        tablo.to_csv(RAPOR / f"off_{ad}.csv")

    # Türkiye ürünlerinde uyuşmayan örnekler: kuralları geliştirmek için incelenir
    tr = df[(df.bolge == "TR") & (df.off_icerir.str.len() > 0)]
    fark = tr[tr.off_icerir != tr.tahmin_icerir].assign(
        eksik=lambda d: [sorted(g - t) for g, t in zip(d.off_icerir, d.tahmin_icerir, strict=True)],
        fazla=lambda d: [sorted(t - g) for g, t in zip(d.off_icerir, d.tahmin_icerir, strict=True)],
    )
    fark[["code", "ic_dil", "eksik", "fazla", "gerekce", "ingredients_text"]].to_csv(
        RAPOR / "off_tr_uyusmayanlar.csv", index=False
    )
    sonuc["tr_uyusmayanlar"] = fark
    return sonuc


def etiketleme_dosyasi_olustur(kume: str, seed: int = SEED) -> None:
    """Elle etiketlenecek Türkiye ürünlerini seçer ve `ETIKETLI[kume]` dosyasına yazar.

    Türkçe içindekiler metni olan ürünlerden rastgele seçilir. Tahminler dosyaya
    YAZILMAZ: etiketleyen kişi modelin cevabını görüp ondan etkilenmesin.
    """
    hedef = ETIKETLI[kume]
    if hedef.exists():
        raise FileExistsError(f"{hedef} zaten var; elle girilmiş etiketler silinmesin.")
    df = veri_kumesi(sutunlar=["code", "grup", "ic_dil", "ingredients_text"])
    aday = df[(df.grup != "AB") & (df.ic_dil == "tr") & df.ingredients_text.notna()]
    # Diğer kümelerdeki ürünler seçilmez: kümeler çakışmasın
    for yol in ETIKETLI.values():
        if yol.exists():
            aday = aday[~aday.code.isin(pd.read_csv(yol, dtype={"code": str}).code)]
    secim = aday.sample(KUME_BOYUTU[kume], random_state=seed).sort_values("code")
    secim = secim[["code", "grup", "ingredients_text"]].assign(kontrol="", icerir="", icerebilir="")
    secim.to_csv(hedef, index=False)
    print(f"{len(secim)} ürün yazıldı: {hedef}")


def _kisa_adlar(deger) -> frozenset:
    if not isinstance(deger, str) or not deger.strip():
        return frozenset()
    adlar = [a.strip() for a in deger.split(",") if a.strip()]
    bilinmeyen = [a for a in adlar if a not in KISA_AD]
    if bilinmeyen:
        raise ValueError(f"Bilinmeyen alerjen adı: {bilinmeyen}. Geçerli adlar: {list(KISA_AD)}")
    return frozenset(KISA_AD[a] for a in adlar)


def degerlendir_elle(kume: str) -> dict[str, pd.DataFrame]:
    """Elle etiketlenmiş Türkiye ürünlerinde ölçütler.

    `icerir` ve `icerebilir` sütunlarına virgülle ayrılmış kısa adlar yazılır
    (ör. `sut, gluten`; geçerli adlar KISA_AD'da). Alerjeni olmayan ürün için boş bırakılır.
    Boş satır "alerjen yok" ile "henüz bakılmadı"yı ayırt edemediği için, bakılan her
    satırın `kontrol` sütununa `x` yazılır; yalnızca bu satırlar değerlendirilir.
    """
    yol = ETIKETLI[kume]
    elle = pd.read_csv(yol, dtype={"code": str}, keep_default_na=False)
    elle = elle[elle.kontrol.str.strip().str.lower() == "x"].reset_index(drop=True)
    if elle.empty:
        raise ValueError(f"{yol.name} içinde kontrol sütunu 'x' olan satır yok.")
    print(f"Etiketlenmiş ürün: {len(elle)}")
    gercek_icerir = elle.icerir.map(_kisa_adlar)
    gercek_iz = elle.icerebilir.map(_kisa_adlar)
    tahmin = tahmin_et(elle.ingredients_text)
    sonuc = {
        "icerir": olcutler(gercek_icerir, tahmin.tahmin_icerir),
        "icerebilir": olcutler(gercek_iz, tahmin.tahmin_icerebilir),
    }
    RAPOR.mkdir(parents=True, exist_ok=True)
    for ad, tablo in sonuc.items():
        tablo.to_csv(RAPOR / f"elle_{kume}_{ad}.csv")
    hatalar = elle.assign(
        eksik=[sorted(g - t) for g, t in zip(gercek_icerir, tahmin.tahmin_icerir, strict=True)],
        fazla=[sorted(t - g) for g, t in zip(gercek_icerir, tahmin.tahmin_icerir, strict=True)],
        gerekce=tahmin.gerekce,
    )
    hatalar = hatalar[(hatalar.eksik.str.len() > 0) | (hatalar.fazla.str.len() > 0)]
    hatalar.to_csv(RAPOR / f"elle_{kume}_hatalar.csv", index=False)
    sonuc["hatalar"] = hatalar
    return sonuc


def main() -> None:
    ayristirici = argparse.ArgumentParser(prog="python -m gida.model.alerjen_degerlendir")
    ayristirici.add_argument("adim", choices=["off", "etiketleme-dosyasi", "elle"])
    ayristirici.add_argument(
        "--kume", choices=list(ETIKETLI), default="gelistirme", help="elle etiketlenmiş küme"
    )
    argumanlar = ayristirici.parse_args()
    adim, kume = argumanlar.adim, argumanlar.kume
    if adim == "off":
        for ad, tablo in degerlendir_off().items():
            if ad != "tr_uyusmayanlar":
                print(f"\n{ad}\n{tablo.loc[['mikro', 'makro'], ['kesinlik', 'duyarlilik', 'f1']]}")
    elif adim == "etiketleme-dosyasi":
        etiketleme_dosyasi_olustur(kume)
    else:
        for ad, tablo in degerlendir_elle(kume).items():
            if ad != "hatalar":
                print(f"\n{ad}\n{tablo}")


if __name__ == "__main__":
    main()
