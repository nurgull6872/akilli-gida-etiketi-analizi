"""Veri hazırlama hattının adımları ve hepsini sırayla çalıştıran fonksiyon.

Her adım çıktısı zaten varsa atlanır; `zorla=True` ile yeniden hesaplanır.
Özet tablolar `reports/` klasörüne yazılır (Git'te tutulur).
"""

from pathlib import Path

import pandas as pd

from gida.ayarlar import CSV_URL, DIL_DOGRULAMA, KAYNAK_BILGISI, RAPORLAR, SEED, yollar
from gida.veri import bol, dil, donustur, indir, kume


def _rapor(tablo: pd.DataFrame, ad: str, index: bool = True) -> None:
    RAPORLAR.mkdir(parents=True, exist_ok=True)
    tablo.to_csv(RAPORLAR / ad, index=index)


def _eskimis(cikti: Path, girdi: Path) -> bool:
    """Çıktı yoksa ya da girdisinden daha eskiyse yeniden üretilmeli."""
    return not cikti.exists() or cikti.stat().st_mtime < girdi.stat().st_mtime


def ham_veriyi_indir() -> None:
    y = yollar()
    indir.indir(CSV_URL, y.ham_csv)
    if not indir.kaynak_bilgisi_guncel_mi(y.ham_csv, KAYNAK_BILGISI):
        if KAYNAK_BILGISI.exists():
            print(
                f"Uyarı: {KAYNAK_BILGISI.name} başka bir dökümü anlatıyor; güncelleniyor. "
                "reports/ altındaki sonuçlar eski dökümle üretilmiş olabilir."
            )
        print("SHA-256 hesaplanıyor...")
        bilgi = indir.kaynak_bilgisi_yaz(y.ham_csv, CSV_URL, KAYNAK_BILGISI)
        print(f"Kaynak bilgisi yazıldı: {KAYNAK_BILGISI.name} ({bilgi['indirme_tarihi']})")


def parquete_cevir(zorla: bool = False) -> None:
    y = yollar()
    donustur.parquete_cevir(y.ham_csv, y.slim, zorla=zorla)


def veri_kumesini_olustur(zorla: bool = False) -> pd.DataFrame:
    y = yollar()
    zorla = zorla or _eskimis(y.dataset, y.slim)
    kume.veri_kumesi_olustur(y.slim, y.dataset, seed=SEED, zorla=zorla)
    df = pd.read_parquet(y.dataset)
    beklenen = kume.ab_aday_sayisi(kume.baglan(y.slim))
    kume.kontrol_et(df, beklenen)

    bayraklar = ["ns_var", "metin", "ic_gorsel", "besin_gorsel", "on_gorsel"]
    _rapor(df.groupby("grup")[bayraklar].sum(), "dataset_grup_ozeti.csv")
    ns = df[df.ns_var].groupby(["grup", "nutriscore_grade"]).size().unstack(fill_value=0)
    _rapor(ns, "nutriscore_dagilimi.csv")
    print(f"Veri kümesi: {len(df):,} ürün, AB adayı {beklenen:,}. Kontroller geçti.")
    return df


def dil_ve_bolme(zorla: bool = False) -> pd.DataFrame:
    y = yollar()
    if not (zorla or _eskimis(y.dataset_dil, y.dataset) or _eskimis(y.split, y.dataset)):
        print(f"Zaten var, atlanıyor: {y.dataset_dil}")
        df = pd.read_parquet(y.dataset_dil)
    else:
        df = pd.read_parquet(y.dataset)
        print(f"Dil tespiti: {len(df):,} ürün...")
        df = dil.dil_ekle(df)
        print("Bölme...")
        df = bol.bol(df, seed=SEED)
        df.to_parquet(y.dataset_dil, index=False)
        df[["code", "kume", "kume_rastgele"]].to_csv(y.split, index=False)
    bol.kontrol_et(df)

    dil_tablosu = df[df.ic_dil.notna()].groupby(["grup", "ic_dil"]).size().unstack(fill_value=0)
    _rapor(dil_tablosu[dil_tablosu.sum().sort_values(ascending=False).index], "dil_dagilimi.csv")
    _rapor(bol.sizinti_tablosu(df), "sizinti_kontrolu.csv")
    _rapor(pd.crosstab(df.grup, df.kume)[["train", "val", "test"]], "bolme_grup_dagilimi.csv")
    ns = df[df.ns_var]
    _rapor(
        (pd.crosstab(ns.kume, ns.nutriscore_grade, normalize="index") * 100)
        .round(1)
        .loc[["train", "val", "test"]],
        "bolme_nutriscore_dagilimi.csv",
    )

    dogrulama = dil.dogrulama_skoru(pd.read_csv(DIL_DOGRULAMA, dtype={"code": str}))
    _rapor(
        dogrulama.groupby("grup").dogru.mean().round(3).to_frame("dogruluk"), "dil_dogrulama.csv"
    )
    print(f"Dil tespiti doğruluğu (elle etiketlenmiş 60 örnek): {dogrulama.dogru.mean():.1%}")
    print("Marka sızıntısı yok. Kontroller geçti.")
    return df


def hepsini_calistir(zorla: bool = False, doluluk: bool = False) -> None:
    ham_veriyi_indir()
    parquete_cevir(zorla)
    veri_kumesini_olustur(zorla)
    dil_ve_bolme(zorla)
    if doluluk:  # yalnızca keşif amaçlı; en ağır sorgu olduğu için en sonda
        print("Sütun doluluk raporu hesaplanıyor (uzun sürebilir)...")
        y = yollar()
        donustur.sutun_doluluk(y.ham_csv, RAPORLAR / "sutun_doluluk.csv", zorla=zorla)
