"""Keşifsel veri analizi için yardımcı fonksiyonlar (04 not defteri bunları çağırır).

- Metin uzunlukları: dil modellerinin girdi sınırını (ör. BERT'te 512 parça) aşan metin
  oranını ve OCR'ın okuması gereken metin miktarını görmek için.
- Etiket sıklıkları: Open Food Facts'in `en:milk,en:gluten` biçimindeki alerjen, katkı
  maddesi ve içerik etiketlerinin gruplara göre ne kadar yaygın olduğu.
- Görseller: ürün fotoğraflarının küçük sürümlerini indirip yerelde saklama.
"""

import http.client
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from gida.onisleme import normalize

_KELIME = re.compile(r"\w+")
_DIL_ONEKI = re.compile(r"^[a-z]{2}:")


def metin_uzunlugu(metinler: pd.Series) -> pd.DataFrame:
    """Her metin için karakter ve kelime sayısı (ön işlemeden sonra). Boş metinler NaN."""
    temiz = metinler.map(normalize)
    bos = temiz == ""
    return pd.DataFrame(
        {
            "karakter": temiz.str.len().where(~bos).astype("Float64"),
            "kelime": temiz.map(lambda m: len(_KELIME.findall(m))).where(~bos).astype("Float64"),
        },
        index=metinler.index,
    )


def uzunluk_ozeti(uzunluk: pd.Series, gruplar: pd.Series) -> pd.DataFrame:
    """Gruplara göre uzunluk dağılımı: sayı, yüzdelikler ve ortalama."""
    veri = pd.DataFrame({"u": uzunluk.astype(float), "g": gruplar}).dropna()
    ozet = veri.groupby("g").u.describe(percentiles=[0.1, 0.25, 0.5, 0.75, 0.9, 0.99])
    ozet = ozet.drop(columns=["std"]).rename(columns={"count": "n", "mean": "ortalama"})
    ozet["n"] = ozet["n"].astype(int)
    ozet.index.name = gruplar.name
    return ozet.round(1)


def etiketler(seri: pd.Series) -> pd.Series:
    """`en:milk, en:gluten` → ['milk', 'gluten']. Boş değerler boş liste."""

    def ayir(deger) -> list[str]:
        if not isinstance(deger, str):
            return []
        parcalar = (_DIL_ONEKI.sub("", p.strip()) for p in deger.split(","))
        # Aynı etiket bir üründe bir kez sayılsın
        return list(dict.fromkeys(p for p in parcalar if p))

    return seri.map(ayir)


def etiket_sikligi(
    df: pd.DataFrame, sutun: str, grup: str = "grup", en_az_urun: int = 1
) -> pd.DataFrame:
    """Her etiketin, her grupta o sütunu dolu olan ürünlerin yüzde kaçında geçtiği.

    Payda, sütunu dolu olan ürünlerdir: alerjen bilgisi hiç girilmemiş ürünler "alerjen
    yok" sayılmasın diye. Her grubun payda sayısı `.attrs["payda"]` içinde döner.
    """
    listeler = etiketler(df[sutun])
    dolu = listeler.str.len() > 0
    acik = (
        pd.DataFrame({"grup": df.loc[dolu, grup], "etiket": listeler[dolu]})
        .explode("etiket")
        .dropna()
    )
    payda = df.loc[dolu, grup].value_counts()
    sayi = acik.groupby(["etiket", "grup"]).size().unstack(fill_value=0)
    sayi = sayi[sayi.sum(axis=1) >= en_az_urun]
    yuzde = (sayi / payda.reindex(sayi.columns) * 100).round(1)
    yuzde = yuzde.loc[sayi.sum(axis=1).sort_values(ascending=False).index]
    yuzde.columns.name = None
    yuzde.attrs["payda"] = payda.to_dict()
    return yuzde


def iceren_orani(
    df: pd.DataFrame, sutun: str, aranan: list[str], gruplar: list[str]
) -> pd.DataFrame:
    """`aranan` etiketlerin her birini içeren ürünlerin yüzdesi, `gruplar`a göre.

    Ör. şeker ve palm yağı içeren ürün oranı Nutri-Score sınıflarına göre nasıl değişiyor?
    Yalnızca `sutun`u dolu olan ürünler sayılır.
    """
    listeler = etiketler(df[sutun])
    dolu = listeler.str.len() > 0
    kumeler = listeler[dolu].map(set)
    tablo = pd.DataFrame(
        {a: kumeler.map(lambda k, a=a: a in k).astype(float) * 100 for a in aranan},
        index=kumeler.index,
    )
    sonuc = tablo.groupby([df.loc[dolu, g] for g in gruplar]).mean().round(1)
    sonuc["n"] = tablo.groupby([df.loc[dolu, g] for g in gruplar]).size()
    return sonuc


def kucuk_gorsel_url(url: str, boyut: int = 200) -> str:
    """Open Food Facts görsel adresini istenen boyuttaki sürüme çevirir.

    Adresler `.../front_tr.12.400.jpg` biçiminde; sondaki sayı piksel boyutu
    (100, 200, 400 ya da `full`).
    """
    return re.sub(r"\.(\d+|full)\.jpg$", f".{boyut}.jpg", url)


def gorsel_indir(url: str, klasor: Path, deneme: int = 3) -> Path | None:
    """Görseli bir kez indirip `klasor` altında saklar; indirilemezse None.

    Dosya adı adresten türetilir (barkod + görsel adı). Zaten varsa yeniden indirilmez.
    """
    yol = urllib.parse.urlparse(url).path.split("/images/products/")[-1]
    hedef = klasor / yol.replace("/", "_")
    if hedef.exists():
        return hedef
    klasor.mkdir(parents=True, exist_ok=True)
    istek = urllib.request.Request(url, headers={"User-Agent": "gida-etiket-analizi/0.1"})
    for i in range(deneme):
        try:
            with urllib.request.urlopen(istek, timeout=30) as yanit:
                hedef.write_bytes(yanit.read())
            return hedef
        except urllib.error.HTTPError as hata:
            if hata.code == 404:
                return None
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException):
            pass
        time.sleep(2**i)
    return None


def ornek_sec(df: pd.DataFrame, sinif_sutunu: str, n: int, seed: int) -> pd.DataFrame:
    """Her sınıftan tekrar üretilebilir biçimde `n` rastgele ürün."""
    rng = np.random.default_rng(seed)
    parcalar = []
    for _, g in df.groupby(sinif_sutunu, sort=True):
        secim = rng.choice(len(g), size=min(n, len(g)), replace=False)
        parcalar.append(g.iloc[np.sort(secim)])
    return pd.concat(parcalar) if parcalar else df.iloc[:0]
