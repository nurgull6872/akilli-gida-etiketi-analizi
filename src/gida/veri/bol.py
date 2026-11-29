"""Eğitim / doğrulama / test bölmesi ve sızıntı kontrolleri.

İki bölme stratejisi:
    kume           Marka bazlı (ana bölme): bir markanın bütün ürünleri tek bir kümede.
                   Aynı markanın ürünleri birbirine çok benzer ("Çikolatalı Gofret",
                   "Fındıklı Gofret"); marka iki kümeye birden düşerse model markayı
                   ezberleyip gerçekte olduğundan iyi görünür.
    kume_rastgele  Tabakalı rastgele bölme (karşılaştırma için). İki bölmedeki skor farkı,
                   marka sızıntısının büyüklüğünü ölçer.

Tabaka etiketi `grup + Nutri-Score` (ör. TR_ulke_d, AB_a): hem Türkiye/Avrupa oranı hem
sınıf dağılımı kümelerde korunur. Nutri-Score'u olmayanlar `yok` sınıfında.
"""

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold, train_test_split

from gida.ayarlar import SEED

# %70 / %15 / %15: veri 20 parçaya bölünür, 14 parça eğitim, 3 doğrulama, 3 test
N_PARCA, N_EGITIM, N_DOGRULAMA = 20, 14, 3


def marka_anahtari(df: pd.DataFrame) -> pd.Series:
    """`brands_tags` içindeki ilk marka; dil öneki (xx:) temizlenir.

    Markası boş ürünler kendi barkodlarıyla ayrı grup sayılır; hepsi tek dev bir gruba
    toplanmasın diye.

    Bilinen sınırlama: aynı marka farklı yazımlarla geçebiliyor (marks-spencer, m-s).
    Bu durumda marka sızıntısı tamamen sıfırlanamaz.
    """
    ilk = (
        df.brands_tags.fillna("")
        .str.split(",")
        .str[0]
        .str.strip()
        .str.replace(r"^[a-z]{2}:", "", regex=True)
    )
    return pd.Series(np.where(ilk != "", ilk, "markasiz_" + df.code), index=df.index)


def tabaka(df: pd.DataFrame) -> pd.Series:
    return df.grup + "_" + df.nutriscore_grade.where(df.ns_var, "yok").fillna("yok")


def marka_bazli_bol(df: pd.DataFrame, seed: int = SEED) -> pd.Series:
    """Her ürün için train / val / test.

    Büyük markalar tek parçaya sığmak zorunda olduğu için oranlar tam %70/15/15 çıkmayabilir.
    """
    sgkf = StratifiedGroupKFold(n_splits=N_PARCA, shuffle=True, random_state=seed)
    parca = np.empty(len(df), dtype=int)
    for i, (_, test_idx) in enumerate(sgkf.split(df, tabaka(df), groups=df.marka_anahtari)):
        parca[test_idx] = i
    kume = np.select(
        [parca < N_EGITIM, parca < N_EGITIM + N_DOGRULAMA], ["train", "val"], default="test"
    )
    return pd.Series(kume, index=df.index)


def _nadirleri_birlestir(t: pd.Series, en_az: int) -> pd.Series:
    # Çok az örneği olan tabakalar tabakalı bölmeyi bozar; en kalabalık tabakaya katılırlar
    say = t.value_counts()
    return t.where(t.map(say) >= en_az, say.index[0])


def rastgele_bol(df: pd.DataFrame, seed: int = SEED) -> pd.Series:
    t = _nadirleri_birlestir(tabaka(df), 10)
    _, idx_kalan = train_test_split(df.index, test_size=0.30, stratify=t, random_state=seed)
    t_kalan = _nadirleri_birlestir(t[idx_kalan], 2)
    idx_val, idx_test = train_test_split(
        idx_kalan, test_size=0.50, stratify=t_kalan, random_state=seed
    )
    kume = pd.Series("train", index=df.index)
    kume.loc[idx_val] = "val"
    kume.loc[idx_test] = "test"
    return kume


def bol(df: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    """`marka_anahtari`, `kume` ve `kume_rastgele` sütunlarını ekler."""
    df = df.copy()
    df["marka_anahtari"] = marka_anahtari(df)
    df["kume"] = marka_bazli_bol(df, seed)
    df["kume_rastgele"] = rastgele_bol(df, seed)
    return df


def sizinti_tablosu(df: pd.DataFrame) -> pd.DataFrame:
    """Birden fazla kümede geçen marka ve ürün adı sayısı, iki bölme için.

    Aynı ürün adının marka bazlı bölmede de birden fazla kümede geçmesi mümkündür: farklı
    markalar aynı genel adı kullanabilir ("Süzme Yoğurt"). Bu sızıntı sayılmaz.
    """
    ad = df.product_name.fillna("").str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    dolu = df.assign(_ad=ad)[ad != ""]

    def coklu(anahtar_df, anahtar, sutun):
        return int((anahtar_df.groupby(anahtar)[sutun].nunique() > 1).sum())

    return pd.DataFrame(
        {
            "marka_bazli": [coklu(df, "marka_anahtari", "kume"), coklu(dolu, "_ad", "kume")],
            "rastgele": [
                coklu(df, "marka_anahtari", "kume_rastgele"),
                coklu(dolu, "_ad", "kume_rastgele"),
            ],
        },
        index=["Birden fazla kümede geçen marka", "Birden fazla kümede geçen ürün adı"],
    )


def kontrol_et(df: pd.DataFrame) -> None:
    """Marka bazlı bölmede hiçbir marka birden fazla kümede olmamalı."""
    sizan = df.groupby("marka_anahtari").kume.nunique()
    sizan = sizan[sizan > 1]
    if len(sizan):
        raise ValueError(
            f"Marka bazlı bölmede {len(sizan)} marka birden fazla kümede: {list(sizan.index[:5])}"
        )
