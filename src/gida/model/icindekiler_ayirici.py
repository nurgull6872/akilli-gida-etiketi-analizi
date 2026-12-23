"""Etiket fotoğrafından okunan metinde hangi parçaların içindekiler listesi olduğunu bulan model.

Fotoğrafta "İçindekiler" başlığı yoksa okunan metnin tamamını içindekiler saymak hatalıdır: su
şişesinin etiketindeki adres, izin numarası ya da mineral tablosu da analize girer. Bu modül
elle yazılmış kelime kuralları yerine veriden öğrenen küçük bir model kullanır.

Veri, elle etiketlenmeden üretilir: içindekiler fotoğrafı olan Türkiye ürünlerinin fotoğrafı
OCR ile okunur, metin parçalara bölünür ve her parça Open Food Facts'teki içindekiler metniyle
karşılaştırılır. Kelimelerinin çoğu o metinde geçen parça "içindekiler", neredeyse hiçbiri
geçmeyen parça "değil" sayılır; arada kalanlar eğitime girmez. Open Food Facts metinlerine kimi
zaman saklama koşulu, üretici adresi ya da besin tablosu da yazılmış olur; karşılaştırmadan önce
bu kısımlar, OCR'daki bölüm sonu kontrolüyle (`icindekiler_ayikla(..., kirp=True)`) kesilir.

Karar parça parça değil, blok olarak verilir: içindekiler listesi etikette tek bir blok hâlinde
durur. Metindeki en olası blok aranır; yeterince güçlü bir blok yoksa fotoğrafta içindekiler
listesi yok sayılır (su etiketi, besin tablosu, üretici bilgisi gibi).

    python -m gida.model.icindekiler_ayirici topla --n 400   # fotoğrafları okur (macOS'ta Vision)
    python -m gida.model.icindekiler_ayirici degerlendir     # reports/ocr/ayirici_*.csv
    python -m gida.model.icindekiler_ayirici kaydet          # data/modeller/icindekiler_ayirici.joblib

Test kümesi, OCR değerlendirmesindeki 100 üründür (reports/ocr/urunler.csv); eğitim kümesi aynı
sıralamada onlardan sonra gelen ürünlerdir, bu yüzden iki küme ortak ürün içermez.
"""

import argparse
import re
from functools import cache

import numpy as np
import pandas as pd

from gida.alerjen import sadelestir
from gida.ayarlar import RAPORLAR, SEED, yollar

RAPOR = RAPORLAR / "ocr"
PUAN_ESIGI = 0.5  # "liste var" için en iyi bloğun en az puanı; kaydedilen modelde eğitimde seçilir
EN_AZ_KELIME = 3  # seçilen blokta toplam en az bu kadar kelime yoksa "bulunamadı"

# Parçalara bölme: virgül, noktalı virgül ve cümle sonu. Parantez içindeki virgüller de böler;
# karar parça parça verildiği için bu sorun olmaz.
_AYRAC = re.compile(r"\s*(?:[,;]|\.(?=\s|$))\s*")
_KELIME = re.compile(r"[a-z]{3,}")


def parcala(metin: str) -> list[str]:
    return [p for p in (x.strip(" :-") for x in _AYRAC.split(metin or "")) if p]


def _kelimeler(metin: str) -> list[str]:
    return _KELIME.findall(sadelestir(metin))


def _ham_yolu():
    """Okunan fotoğraf metinleri (Git'te: model Mac olmadan da yeniden eğitilebilsin)."""
    from gida.ayarlar import PROJE_KOKU

    return PROJE_KOKU / "data" / "ayirici_ocr_metinleri.csv"


def _model_yolu():
    return yollar().kok / "modeller" / "icindekiler_ayirici.joblib"


# --- veri -----------------------------------------------------------------------------------


def topla(n: int = 400) -> pd.DataFrame:
    """Test kümesindeki 100 ürünü ve onlardan sonra gelen `n` ürünü OCR ile okur (önbellekli)."""
    from gida.model.ocr_degerlendir import gorsel_indir, kucuk_gorsel_url
    from gida.ocr import metin_oku, ocr_hazir
    from gida.veri.yukle import veri_kumesi

    motor = ocr_hazir()
    if motor is None:
        raise SystemExit("OCR motoru yok (bkz. gida/ocr.py).")
    test = set(pd.read_csv(RAPOR / "urunler.csv", dtype={"code": str}).code)
    df = veri_kumesi(
        n_ab=0, sutunlar=["code", "ingredients_text", "image_ingredients_url", "ic_dil"]
    )
    df = df[df.image_ingredients_url.notna() & df.ingredients_text.notna() & (df.ic_dil == "tr")]
    df = df[df.ingredients_text.str.len() >= 30].sample(frac=1, random_state=SEED)

    yol = _ham_yolu()
    eski = pd.read_csv(yol, dtype={"code": str}) if yol.exists() else pd.DataFrame()
    okunan = set(eski.code) if len(eski) else set()
    klasor = yollar().kok / "ara" / "ocr_gorseller"
    satirlar, egitim = [], int((eski.kume == "egitim").sum()) if len(eski) else 0
    for r in df.itertuples(index=False):
        kume = "test" if r.code in test else "egitim"
        if r.code in okunan or (kume == "egitim" and egitim >= n):
            continue
        g = gorsel_indir(kucuk_gorsel_url(r.image_ingredients_url, "full"), klasor)
        if g is None:
            continue
        try:
            ham = metin_oku(g, motor)
        except ValueError:
            continue
        satirlar.append({"code": r.code, "kume": kume, "ham": ham,
                         "ingredients_text": r.ingredients_text})  # fmt: skip
        egitim += kume == "egitim"
        print(f"{kume} {len(satirlar)} (eğitim {egitim}/{n})", flush=True)
        if len(satirlar) % 25 == 0:
            pd.concat([eski, pd.DataFrame(satirlar)]).to_csv(yol, index=False)
    tum = pd.concat([eski, pd.DataFrame(satirlar)], ignore_index=True)
    tum.to_csv(yol, index=False)
    return tum


def etiketle(ham: str, referans: str) -> list[tuple[str, int | None]]:
    """Ham OCR metninin parçaları ve otomatik etiketleri (1 içindekiler, 0 değil, None belirsiz)."""
    from gida.ocr import icindekiler_ayikla

    ref = set(_kelimeler(icindekiler_ayikla(referans, kirp=True) or referans))
    sonuc = []
    for p in parcala(ham):
        k = _kelimeler(p)
        if not k:
            sonuc.append((p, None))
            continue
        oran = sum(x in ref for x in k) / len(k)
        sonuc.append((p, 1 if oran >= 0.7 else 0 if oran <= 0.3 else None))
    return sonuc


def parca_tablosu(df: pd.DataFrame) -> pd.DataFrame:
    satirlar = []
    for r in df.itertuples(index=False):
        for i, (p, y) in enumerate(etiketle(r.ham, r.ingredients_text)):
            satirlar.append({"code": r.code, "kume": r.kume, "sira": i, "parca": p, "y": y})
    return pd.DataFrame(satirlar)


# --- model ----------------------------------------------------------------------------------


def _model():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    return make_pipeline(
        TfidfVectorizer(
            preprocessor=sadelestir,
            analyzer="char_wb",
            ngram_range=(2, 5),
            min_df=2,
            sublinear_tf=True,
        ),
        LogisticRegression(C=2.0, max_iter=2000, class_weight="balanced"),
    )


def egit(parcalar: pd.DataFrame):
    t = parcalar[parcalar.y.notna()]
    return _model().fit(t.parca.tolist(), t.y.astype(int).to_numpy())


def _yumusat(olasilik: np.ndarray, kelimesiz: np.ndarray) -> np.ndarray:
    """Kelimesiz parçalar (yalnız sayı) komşularından karar alır; sonra komşularla ortalama.

    İçindekiler listesi etikette tek bir blok hâlinde durur, bu yüzden bir parçanın komşuları da
    karar için bilgi taşır.
    """
    p = olasilik.astype(float).copy()
    p[kelimesiz] = np.nan
    dolu = pd.Series(p).interpolate(limit_direction="both").fillna(0.0).to_numpy()
    if len(dolu) < 3:
        return dolu
    yastik = np.pad(dolu, 1, mode="edge")
    return 0.25 * yastik[:-2] + 0.5 * yastik[1:-1] + 0.25 * yastik[2:]


def parca_olasiliklari(model, parcalar: list[str]) -> np.ndarray:
    """Her parçanın içindekiler olma olasılığı, komşularla yumuşatılmış."""
    if not parcalar:
        return np.array([])
    ham = model.predict_proba(parcalar)[:, 1]
    kelimesiz = np.array([not _kelimeler(p) for p in parcalar])
    return _yumusat(ham, kelimesiz)


def _en_iyi_blok(puan: np.ndarray) -> tuple[float, int, int]:
    """Toplamı en büyük ardışık dilim (Kadane): (toplam, başlangıç, bitiş dahil)."""
    en, bas, son, toplam, aday = -np.inf, 0, -1, 0.0, 0
    for i, v in enumerate(puan):
        if toplam <= 0:
            toplam, aday = v, i
        else:
            toplam += v
        if toplam > en:
            en, bas, son = toplam, aday, i
    return en, bas, son


def blok_sec(p: np.ndarray, puan_esigi: float = PUAN_ESIGI) -> tuple[int, int] | None:
    """İçindekiler bloğunun parça aralığı (başlangıç, bitiş dahil); blok yoksa None.

    Her parçanın puanı `olasılık - 0,5`; toplamı en büyük ardışık dilim aranır. Bu toplam
    `puan_esigi`nin altındaysa metinde içindekiler listesi yok sayılır: tek bir parçanın zar zor
    "içindekiler" görünmesi yetmez, listenin birkaç parça boyunca sürmesi gerekir.
    """
    if len(p) == 0:
        return None
    en, bas, son = _en_iyi_blok(p - 0.5)
    return (bas, son) if en >= puan_esigi else None


def ayikla(ayirici: dict, metin: str) -> str:
    """Metindeki içindekiler listesi; bulunamazsa boş metin.

    Blok bulunduğunda bloğun başı bir başlık gibi kullanılır ve metnin sonuna kadar alınır.
    Başlıklı fotoğraflarda da böyle yapılıyor: OCR'ın bozduğu bir parça yüzünden listeyi erken
    kesmek alerjen kaçırtır, fazladan metin ise kurallara az zarar verir (bkz.
    gida.ocr.icindekiler_ayikla).
    """
    ps = parcala(metin)
    aralik = blok_sec(parca_olasiliklari(ayirici["model"], ps), ayirici["puan_esigi"])
    if aralik is None:
        return ""
    secilen = ps[aralik[0] :]
    if sum(len(_kelimeler(x)) for x in secilen) < EN_AZ_KELIME:
        return ""
    return ", ".join(secilen)


@cache
def yukle() -> dict | None:
    """Kaydedilmiş ayırıcı ({"model", "puan_esigi"}); yoksa None (metnin tamamı kullanılır)."""
    import joblib

    yol = _model_yolu()
    return joblib.load(yol) if yol.exists() else None


def _elle_yolu(kume: str):
    from gida.ayarlar import PROJE_KOKU

    return PROJE_KOKU / "data" / f"ayirici_{kume}_elle.csv"


def puan_esigi_sec(parcalar: pd.DataFrame, katman: int = 5) -> float:
    """ "Liste var mı?" eşiğini eğitim kümesinde seçer.

    Eğitim kümesindeki başlıksız fotoğraflar elle işaretlendi (data/ayirici_egitim_elle.csv:
    fotoğrafta içindekiler listesi var mı). Bu fotoğrafların blok puanları, fotoğrafı görmemiş
    modellerle (ürünlere göre çapraz doğrulama) hesaplanır ve elle işaretle en iyi uyan eşik
    seçilir. Ölçüt dengeli doğruluk: listeli fotoğrafları kabul etme ve listesizleri reddetme
    oranlarının ortalaması. Eşitlikte küçük eşik seçilir (liste kaçırmak daha zararlı).
    """
    elle = pd.read_csv(_elle_yolu("egitim"), dtype={"code": str})
    elle = elle[elle.code.isin(parcalar.code)]
    rng = np.random.default_rng(SEED)
    kodlar = rng.permutation(np.asarray(parcalar.code.unique(), dtype=object))
    kat = parcalar.code.map({k: i % katman for i, k in enumerate(kodlar)})
    puan = {}
    for i in range(katman):
        model = egit(parcalar[kat != i])
        secili = parcalar[(kat == i) & parcalar.code.isin(elle.code)]
        for kod, g in secili.groupby("code", sort=False):
            puan[kod] = _en_iyi_blok(parca_olasiliklari(model, g.parca.tolist()) - 0.5)[0]
    p = elle.code.map(puan).to_numpy()
    var = elle.liste_var.to_numpy() == 1

    def dengeli(e):
        return ((p >= e)[var].mean() + (p < e)[~var].mean()) / 2

    adaylar = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.75, 1.0, 1.5]
    return max(adaylar, key=lambda e: (round(dengeli(e), 6), -e))


def ayirici_egit(parcalar: pd.DataFrame) -> dict:
    return {"model": egit(parcalar), "puan_esigi": puan_esigi_sec(parcalar)}


# --- değerlendirme --------------------------------------------------------------------------


def degerlendir() -> pd.DataFrame:
    """Test kümesinde (100 ürün) uygulamadaki akış: eski (başlık ya da metnin tamamı) ile yeni
    (yakın eşleşmeli başlık ya da model) karşılaştırılır."""
    from gida.model.ocr_degerlendir import _kumeler, _prf
    from gida.ocr import _BASLANGIC, _TR_BASLANGIC, _baslik_sonu, icindekiler_ayikla

    df = pd.read_csv(_ham_yolu(), dtype={"code": str})
    parcalar = parca_tablosu(df)
    egitim = parcalar[parcalar.kume == "egitim"]
    ayirici = ayirici_egit(egitim)
    td = df[df.kume == "test"].reset_index(drop=True)

    def eski(h):
        if _TR_BASLANGIC.search(h) or _BASLANGIC.search(h):
            return icindekiler_ayikla(h), "baslik"
        return h, "tamami"

    def yeni(h):
        if _baslik_sonu(h) is not None:
            return icindekiler_ayikla(h), "baslik"
        return ayikla(ayirici, h), "model"

    sonuc = {"eski": [eski(h) for h in td.ham], "yeni": [yeni(h) for h in td.ham]}
    ref = td.ingredients_text.map(_kumeler).tolist()
    satirlar = []
    for ad, cikti in sonuc.items():
        tah = [_kumeler(m) for m, _ in cikti]
        for i, olcu in enumerate(["alerjen_icerir", "alerjen_icerebilir", "katki"]):
            satirlar.append({"yontem": ad, "olcu": olcu, "urun": len(td),
                             **_prf([(a[i], b[i]) for a, b in zip(ref, tah, strict=True)])})  # fmt: skip
    # Fotoğraf düzeyi: başlıksız test fotoğrafları elle işaretlendi (liste var mı?)
    elle = pd.read_csv(_elle_yolu("test"), dtype={"code": str}).set_index("code")
    for ad, cikti in sonuc.items():
        bulunan = {k: bool(m) and y != "tamami" for k, (m, y) in zip(td.code, cikti, strict=True)}
        if ad == "eski":  # eski yöntem başlık yoksa her zaman metnin tamamını kabul eder
            bulunan = {k: True for k in td.code}
        e = elle[elle.index.isin(td.code)]
        b = e.index.map(bulunan).to_numpy(dtype=bool)
        var = e.liste_var.to_numpy() == 1
        satirlar.append({"yontem": ad, "olcu": "liste_bulma (başlıksız, elle)", "urun": len(e),
                         "kesinlik": (b & var).sum() / max(b.sum(), 1),
                         "duyarlilik": (b & var).sum() / var.sum(),
                         "listesiz_reddedilen": int((~b & ~var).sum()),
                         "listesiz": int((~var).sum())})  # fmt: skip
    ozet = pd.DataFrame(satirlar).round(3)
    urunler = pd.DataFrame({
        "code": td.code,
        "eski_yontem": [y for _, y in sonuc["eski"]], "yeni_yontem": [y for _, y in sonuc["yeni"]],
        "yeni_bos": [not m for m, _ in sonuc["yeni"]], "yeni_metin": [m for m, _ in sonuc["yeni"]],
    })  # fmt: skip
    RAPOR.mkdir(parents=True, exist_ok=True)
    ozet.to_csv(RAPOR / "ayirici_ozet.csv", index=False)
    urunler.to_csv(RAPOR / "ayirici_urunler.csv", index=False)
    print(f"eğitim: {egitim.code.nunique()} ürün, {int(egitim.y.notna().sum())} parça; "
          f"seçilen puan eşiği {ayirici['puan_esigi']}; test: {len(td)} ürün")  # fmt: skip
    print(urunler.groupby(["eski_yontem", "yeni_yontem", "yeni_bos"]).size().to_string())
    print(ozet.to_string(index=False))
    return ozet


def kaydet():
    import joblib

    df = pd.read_csv(_ham_yolu(), dtype={"code": str})
    ayirici = ayirici_egit(parca_tablosu(df))  # eğitim + test: yayımlanan model bütün veriyi görür
    yol = _model_yolu()
    yol.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(ayirici, yol, compress=3)
    print(yol, "puan eşiği:", ayirici["puan_esigi"])


if __name__ == "__main__":
    ayr = argparse.ArgumentParser(prog="python -m gida.model.icindekiler_ayirici")
    alt = ayr.add_subparsers(dest="komut", required=True)
    alt.add_parser("topla").add_argument("--n", type=int, default=400)
    alt.add_parser("degerlendir")
    alt.add_parser("kaydet")
    a = ayr.parse_args()
    {"topla": lambda: topla(a.n), "degerlendir": degerlendir, "kaydet": kaydet}[a.komut]()
