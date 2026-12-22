"""Nutri-Score temel modeli: TF-IDF öznitelikleri + doğrusal modeller.

Girdi yalnızca ürün adı ve içindekiler metni. Nutri-Score besin değerlerinden doğrudan
hesaplandığı için o sütunlar (`donustur.SIZINTI_SUTUNLARI`) hiçbir zaman girdi olmaz:
özellik çıkarıcı yalnızca GIRDILER'deki metin sütunlarını okur.

Deneyler (hepsi doğrulama kümesinde; test kümesine yalnızca `test` adımında, bir kez bakılır):
    ab      Avrupa verisi miktarı: 0, 10 bin, 30 bin, 100 bin, hepsi
            (--agirlik grup_esit ile Türkiye ve Avrupa eşit toplam ağırlıkta)
    secim   Model ve ayar seçimi: çoğunluk sınıfı, lojistik regresyon, doğrusal SVM;
            iki girdi biçimi (ad + içindekiler, yalnızca içindekiler)
    avrupa  Seçilen model, Türkiye + 100 bin Avrupa havuzu (ağırlıklı) ile
    bolme   Seçilen modelle marka bazlı ve rastgele bölme karşılaştırması
    test    Seçilen model test kümesinde
    kaydet  Seçilen modeli eğitip servis için kaydeder (test raporlarına dokunmaz)

Seçim ölçütü: Türkiye ürünlerinin (TR_ulke + TR_barkod) doğrulama kümesindeki makro-F1.
Projenin odağı Türkiye ürünleri; Avrupa skorları da ayrıca raporlanır.

Bu çalışmada uygulanan sıra (ab deneyinde Avrupa verisi Türkiye'de yardım etmedi):
    python -m gida.model.nutriscore ab
    python -m gida.model.nutriscore ab --agirlik grup_esit
    python -m gida.model.nutriscore secim --n-ab 0
    python -m gida.model.nutriscore avrupa
    python -m gida.model.nutriscore bolme
    python -m gida.model.nutriscore test
"""

import argparse
import json
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.svm import LinearSVC

from gida.ayarlar import RAPORLAR, SEED, yollar
from gida.model.olcutler import SINIFLAR, makro_f1_guven_araligi, olc
from gida.onisleme import normalize
from gida.veri.yukle import avrupa_alt_kumesi, veri_kumesi

RAPOR = RAPORLAR / "nutriscore"
SECILEN = RAPOR / "secilen_model.json"
HEDEF = "nutriscore_grade"

GIRDILER = {
    "ad_icindekiler": ["product_name", "ingredients_text"],  # ana model
    "icindekiler": ["ingredients_text"],  # karşılaştırma: yalnızca etiket metni
}
ANA_GIRDI = "ad_icindekiler"

AB_MIKTARLARI = [0, 10_000, 30_000, 100_000, None]  # None: havuzun tamamı
VARSAYILAN_LOGREG = {"C": 1.0, "class_weight": "balanced"}
IZGARA = {
    "cogunluk": [{}],
    "logreg": [{"C": c, "class_weight": w} for c in (0.3, 1.0, 3.0) for w in (None, "balanced")],
    "svm": [{"C": c, "class_weight": w} for c in (0.03, 0.1, 0.3) for w in (None, "balanced")],
}

GRUPLAR = {
    "TR": lambda d: d.grup != "AB",
    "TR_ulke": lambda d: d.grup == "TR_ulke",
    "TR_barkod": lambda d: d.grup == "TR_barkod",
    "AB": lambda d: d.grup == "AB",
}
GEREKEN_SUTUNLAR = [
    "code", "grup", "ab_sira", "kume", "kume_rastgele",
    "ns_var", "metin", "ad", "product_name", "ingredients_text", HEDEF,
]  # fmt: skip


def ozellik_cikarici(girdi: str) -> ColumnTransformer:
    """Her metin sütunu için iki tür öznitelik:

    - kelime: 1-2 kelimelik ifadeler (TF-IDF). Ağırlıkları okunabilir: modelin neye
      baktığını gösterir ("şeker", "tam buğday").
    - harf: 3-5 harflik parçalar. Ekleri, yazım farklarını ve farklı dilleri yakalar
      (şeker / şekerli / sucre / sugar). Sözlük kurmak yerine özetleme (hashing)
      kullanılır; 400 bin metinde bile bellek sabit kalır.
    """
    donusturuculer = []
    for sutun in GIRDILER[girdi]:
        kisa = "ad" if sutun == "product_name" else "ic"
        kelime = TfidfVectorizer(
            preprocessor=normalize,
            ngram_range=(1, 2),
            min_df=2,
            max_features=200_000,
            sublinear_tf=True,
            dtype=np.float32,
        )
        harf = make_pipeline(
            HashingVectorizer(
                preprocessor=normalize,
                analyzer="char_wb",
                ngram_range=(3, 5),
                n_features=2**20,
                alternate_sign=False,
                norm=None,
                dtype=np.float32,
            ),
            TfidfTransformer(sublinear_tf=True),
        )
        donusturuculer += [(f"{kisa}_kelime", kelime, sutun), (f"{kisa}_harf", harf, sutun)]
    return ColumnTransformer(donusturuculer, sparse_threshold=1.0)


def model_kur(ad: str, **ayar):
    if ad == "cogunluk":
        return DummyClassifier(strategy="most_frequent")
    if ad == "logreg":
        return LogisticRegression(max_iter=2000, **ayar)
    if ad == "svm":
        return LinearSVC(random_state=SEED, **ayar)
    raise ValueError(f"Bilinmeyen model: {ad}")


def kullanilabilir(df: pd.DataFrame) -> pd.DataFrame:
    """Nutri-Score'u, adı ve içindekiler metni olan ürünler."""
    return df[df.ns_var & df.metin & df.ad].reset_index(drop=True)


def egitim_kumesi(df: pd.DataFrame, n_ab: int | None, bolme: str = "kume") -> pd.DataFrame:
    egitim = df[df[bolme] == "train"]
    return egitim if n_ab is None else avrupa_alt_kumesi(egitim, n_ab)


def degerlendir(veri: pd.DataFrame, tahmin: np.ndarray) -> list[dict]:
    """Grup bazında ölçütler; Türkiye gruplarında makro-F1 için güven aralığı da."""
    satirlar = []
    y = veri[HEDEF].to_numpy()
    for grup, secici in GRUPLAR.items():
        maske = secici(veri).to_numpy()
        if not maske.any():
            continue
        satir = {"grup": grup, **olc(y[maske], tahmin[maske])}
        if grup.startswith("TR"):
            satir["makro_f1_alt"], satir["makro_f1_ust"] = makro_f1_guven_araligi(
                y[maske], tahmin[maske]
            )
        satirlar.append(satir)
    return satirlar


def ornek_agirliklari(egitim: pd.DataFrame, agirlik: str) -> np.ndarray | None:
    """Eğitim örneklerinin ağırlıkları.

    yok        Her ürün eşit.
    grup_esit  Türkiye ve Avrupa ürünlerinin toplam ağırlığı eşit. Avrupa ürünleri
               sayıca kat kat fazla olduğunda Türkiye verisinin bastırılmasını önler.
    """
    tr = (egitim.grup != "AB").to_numpy()
    if agirlik == "yok" or tr.all() or not tr.any():
        return None
    if agirlik == "grup_esit":
        n = len(egitim)
        return np.where(tr, n / (2 * tr.sum()), n / (2 * (~tr).sum()))
    raise ValueError(f"Bilinmeyen ağırlıklandırma: {agirlik}")


def calistir(
    egitim: pd.DataFrame,
    degerlendirme: pd.DataFrame,
    girdi: str,
    modeller: dict,
    agirlik: str = "yok",
) -> pd.DataFrame:
    """Öznitelikleri bir kez çıkarır; her model ve ayar için eğitip değerlendirir."""
    t0 = time.time()
    oc = ozellik_cikarici(girdi)
    X_e = oc.fit_transform(egitim)
    X_d = oc.transform(degerlendirme)
    agirliklar = ornek_agirliklari(egitim, agirlik)
    n_ab = int((egitim.grup == "AB").sum())
    print(f"  [{girdi}, ağırlık: {agirlik}] {len(egitim):,} eğitim ürünü ({n_ab:,} AB), "
          f"{X_e.shape[1]:,} öznitelik, {time.time() - t0:.0f} sn")  # fmt: skip

    satirlar = []
    for model_adi, ayarlar in modeller.items():
        for ayar in ayarlar:
            t = time.time()
            model = model_kur(model_adi, **ayar)
            model.fit(X_e, egitim[HEDEF], sample_weight=agirliklar)
            tahmin = model.predict(X_d)
            sure = round(time.time() - t, 1)
            sonuc = degerlendir(degerlendirme, tahmin)
            for s in sonuc:
                satirlar.append(
                    {
                        "girdi": girdi,
                        "agirlik": agirlik,
                        "model": model_adi,
                        "ayar": json.dumps(ayar),
                        "n_egitim": len(egitim),
                        "n_egitim_ab": n_ab,
                        "sure_sn": sure,
                        **s,
                    }
                )
            tr = next((s for s in sonuc if s["grup"] == "TR"), None)
            if tr is None:  # değerlendirme kümesinde Türkiye ürünü yok
                print(f"    {model_adi} {ayar}: Türkiye ürünü yok ({sure} sn)")
            else:
                print(f"    {model_adi} {ayar}: TR makro-F1 {tr['makro_f1']:.3f} "
                      f"[{tr['makro_f1_alt']:.3f}-{tr['makro_f1_ust']:.3f}] ({sure} sn)")  # fmt: skip
    return pd.DataFrame(satirlar)


def _kaydet(tablo: pd.DataFrame, ad: str) -> None:
    RAPOR.mkdir(parents=True, exist_ok=True)
    tablo.round(4).to_csv(RAPOR / ad, index=False)


def _secilen() -> dict:
    return json.loads(SECILEN.read_text(encoding="utf-8"))


def deney_ab(df: pd.DataFrame, agirlik: str = "yok") -> pd.DataFrame:
    """Avrupa verisinin miktarı Türkiye ürünlerindeki başarımı nasıl etkiliyor?

    agirlik="grup_esit" ile yalnızca 30 bin ve 100 bin denenir: ağırlıksız sonuçta
    Avrupa verisi yardım etmedi; soru, Türkiye verisini bastırıp bastırmadığı.
    """
    dogrulama = df[df.kume == "val"]
    ad = "ab_miktari.csv" if agirlik == "yok" else f"ab_miktari_{agirlik}.csv"
    miktarlar = AB_MIKTARLARI if agirlik == "yok" else [30_000, 100_000]
    dosya = RAPOR / ad
    # Her miktar bitince kaydedilir; yarıda kalırsa yeniden çalıştırınca biten miktarlar atlanır
    tablo = pd.read_csv(dosya) if dosya.exists() else pd.DataFrame()
    for n in miktarlar:
        egitim = egitim_kumesi(df, n)
        n_egitim_ab = int((egitim.grup == "AB").sum())
        if len(tablo) and (tablo.n_egitim_ab == n_egitim_ab).any():
            print(f"Avrupa ürünü {n_egitim_ab:,}: zaten var, atlanıyor")
            continue
        print(f"Avrupa ürünü: {'hepsi' if n is None else f'{n:,}'}")
        sonuc = calistir(
            egitim, dogrulama, ANA_GIRDI, {"logreg": [VARSAYILAN_LOGREG]}, agirlik=agirlik
        )
        tablo = pd.concat([tablo, sonuc], ignore_index=True)
        _kaydet(tablo, ad)
    return tablo


def deney_secim(df: pd.DataFrame, n_ab: int | None, agirlik: str = "yok") -> pd.DataFrame:
    """Bütün model ve ayarlar, iki girdi biçimiyle. En iyisi secilen_model.json'a yazılır."""
    egitim, dogrulama = egitim_kumesi(df, n_ab), df[df.kume == "val"]
    tablo = pd.concat(
        [calistir(egitim, dogrulama, g, IZGARA, agirlik=agirlik) for g in GIRDILER],
        ignore_index=True,
    )
    _kaydet(tablo, "model_secimi.csv")

    adaylar = tablo[(tablo.grup == "TR") & (tablo.girdi == ANA_GIRDI) & (tablo.model != "cogunluk")]
    en_iyi = adaylar.sort_values("makro_f1", ascending=False).iloc[0]
    secilen = {
        "n_ab": n_ab,
        "agirlik": agirlik,
        "girdi": en_iyi.girdi,
        "model": en_iyi.model,
        "ayar": json.loads(en_iyi.ayar),
        "dogrulama_tr_makro_f1": round(float(en_iyi.makro_f1), 4),
    }
    SECILEN.write_text(json.dumps(secilen, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Seçilen:", secilen)
    return tablo


def deney_bolme(df: pd.DataFrame) -> pd.DataFrame:
    """Aynı model rastgele bölmeyle eğitilip değerlendirilince skor ne kadar şişiyor?"""
    s = _secilen()
    rastgele = calistir(
        egitim_kumesi(df, s["n_ab"], bolme="kume_rastgele"),
        df[df.kume_rastgele == "val"],
        s["girdi"],
        {s["model"]: [s["ayar"]]},
        agirlik=s["agirlik"],
    )
    tablo = pd.concat(
        [_secilen_satirlar(s).assign(bolme="marka_bazli"), rastgele.assign(bolme="rastgele")],
        ignore_index=True,
    )
    tablo = tablo[["bolme", *[c for c in tablo.columns if c != "bolme"]]]
    _kaydet(tablo, "bolme_karsilastirma.csv")
    return tablo


def _secilen_satirlar(s: dict) -> pd.DataFrame:
    """Seçilen modelin model_secimi.csv'deki (doğrulama kümesi) sonuçları."""
    secim = pd.read_csv(RAPOR / "model_secimi.csv")
    return secim[
        (secim.girdi == s["girdi"])
        & (secim.model == s["model"])
        & (secim.ayar == json.dumps(s["ayar"]))
    ]


def deney_avrupa(df: pd.DataFrame, n_ab: int = 100_000, agirlik: str = "grup_esit") -> pd.DataFrame:
    """Seçilen model ve ayar, Avrupa verisi eklenip ağırlıklandırılınca ne oluyor?

    Deney 1'de Avrupa verisi varsayılan ayarlarla yardım etmedi. Bu adım, seçilen (en iyi)
    ayarlarla da aynı sonucun çıkıp çıkmadığını gösterir.
    """
    s = _secilen()
    avrupa = calistir(
        egitim_kumesi(df, n_ab),
        df[df.kume == "val"],
        s["girdi"],
        {s["model"]: [s["ayar"]]},
        agirlik=agirlik,
    )
    tablo = pd.concat([_secilen_satirlar(s), avrupa], ignore_index=True)
    _kaydet(tablo, "avrupa_karsilastirma.csv")
    return tablo


def en_etkili_kelimeler(model: Pipeline, k: int = 15) -> pd.DataFrame:
    """Her sınıf için ağırlığı en yüksek kelime öznitelikleri (harf parçaları okunamaz)."""
    oc, siniflandirici = model[0], model[-1]
    satirlar = []
    for ad, donusturucu in oc.named_transformers_.items():
        if not ad.endswith("_kelime"):
            continue
        isimler = donusturucu.get_feature_names_out()
        dilim = oc.output_indices_[ad]
        for i, sinif in enumerate(siniflandirici.classes_):
            agirlik = siniflandirici.coef_[i, dilim]
            for j in np.argsort(agirlik)[::-1][:k]:
                satirlar.append(
                    {
                        "sinif": sinif,
                        "kaynak": "ad" if ad.startswith("ad") else "icindekiler",
                        "ozellik": isimler[j],
                        "agirlik": float(agirlik[j]),
                    }
                )
    return pd.DataFrame(satirlar)


def test(df: pd.DataFrame) -> pd.DataFrame:
    """Seçilen modelin test kümesindeki sonucu. Yalnızca bir kez, en sonda çalıştırılır."""
    test_kumesi = df[df.kume == "test"]
    model = secilen_modeli_egit(df)
    tahmin = model.predict(test_kumesi)

    tablo = pd.DataFrame(degerlendir(test_kumesi, tahmin))
    _kaydet(tablo, "test.csv")

    karisiklik = []
    for grup in ["TR", "AB"]:
        maske = GRUPLAR[grup](test_kumesi).to_numpy()
        m = pd.crosstab(
            pd.Categorical(test_kumesi[HEDEF].to_numpy()[maske], SINIFLAR),
            pd.Categorical(tahmin[maske], SINIFLAR),
            normalize="index",
            dropna=False,
        )
        m.index.name, m.columns.name = "gercek", "tahmin"
        karisiklik.append(m.reset_index().assign(grup=grup))
    _kaydet(pd.concat(karisiklik, ignore_index=True), "test_karisiklik.csv")
    _kaydet(en_etkili_kelimeler(model), "en_etkili_kelimeler.csv")

    print(tablo.to_string(index=False))
    modeli_kaydet(model)
    return tablo


def model_yolu():
    return yollar().kok / "modeller" / "nutriscore_temel.joblib"


def secilen_modeli_egit(df: pd.DataFrame) -> Pipeline:
    """Seçilen model ve ayarla, eğitim kümesinde eğitilmiş model."""
    s = _secilen()
    egitim = egitim_kumesi(df, s["n_ab"])
    model = make_pipeline(ozellik_cikarici(s["girdi"]), model_kur(s["model"], **s["ayar"]))
    son_adim = model.steps[-1][0]
    agirliklar = ornek_agirliklari(egitim, s["agirlik"])
    model.fit(egitim, egitim[HEDEF], **{f"{son_adim}__sample_weight": agirliklar})
    return model


def modeli_kaydet(model: Pipeline) -> None:
    hedef = model_yolu()
    hedef.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, hedef, compress=3)
    print(f"Model kaydedildi: {hedef}")


def modeli_yukle() -> Pipeline | None:
    """Servis için kaydedilmiş model; dosya yoksa None (`kaydet` adımıyla üretilir)."""
    return joblib.load(model_yolu()) if model_yolu().exists() else None


def _n_ab(deger: str) -> int | None:
    return None if deger == "hepsi" else int(deger)


def main() -> None:
    ayristirici = argparse.ArgumentParser(prog="python -m gida.model.nutriscore")
    ayristirici.add_argument("adim", choices=["ab", "secim", "avrupa", "bolme", "test", "kaydet"])
    ayristirici.add_argument(
        "--n-ab",
        type=_n_ab,
        default=argparse.SUPPRESS,
        help="secim için Avrupa ürünü sayısı ya da 'hepsi'",
    )
    ayristirici.add_argument(
        "--agirlik",
        choices=["yok", "grup_esit"],
        default="yok",
        help="ab ve secim için örnek ağırlıklandırma (bkz. ornek_agirliklari)",
    )
    argumanlar = ayristirici.parse_args()
    if argumanlar.adim == "secim" and not hasattr(argumanlar, "n_ab"):
        ayristirici.error("secim adımı için --n-ab gerekli (sayı ya da 'hepsi')")

    df = kullanilabilir(veri_kumesi(sutunlar=GEREKEN_SUTUNLAR))
    {
        "ab": lambda: deney_ab(df, argumanlar.agirlik),
        "secim": lambda: deney_secim(df, argumanlar.n_ab, argumanlar.agirlik),
        "avrupa": lambda: deney_avrupa(df),
        "bolme": lambda: deney_bolme(df),
        "test": lambda: test(df),
        "kaydet": lambda: modeli_kaydet(secilen_modeli_egit(df)),
    }[argumanlar.adim]()


if __name__ == "__main__":
    main()
