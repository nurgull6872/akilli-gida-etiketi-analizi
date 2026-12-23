"""OCR'ın değerlendirilmesi: etiket fotoğrafından okunan metin, Open Food Facts metnine karşı.

    python -m gida.model.ocr_degerlendir --n 100

İçindekiler metni Türkçe olan ve içindekiler fotoğrafı bulunan rastgele Türkiye ürünleri alınır.
Fotoğraf OCR ile okunur ve iki açıdan ölçülür:

- kelime geri çağırma: Open Food Facts metnindeki kelimelerin (3+ harf) ne kadarı OCR metninde var.
- uçtan uca: OCR metninden çıkan alerjen ve katkı maddeleri, Open Food Facts metninden çıkanlarla
  ne kadar örtüşüyor (asıl önemli olan: uygulamada kullanıcıya gösterilecek sonuç bu).

Dikkat: Open Food Facts metni "doğru" değil, referanstır. Kimi zaman fotoğraftan farklı bir
sürümü, başka bir dili ya da yalnızca bir kısmını içerir; bu durum skoru düşürür.
Çıktı: reports/ocr/ozet.csv, urunler.csv ve kelime.csv (Vision dışındaki motorlarda dosya adına
motor eklenir: ozet_tesseract.csv gibi). Görseller data/ara/ocr_gorseller altında saklanır.

Tesseract'ı macOS'ta ölçmek için Docker imajı kullanılabilir (bkz. README, 13. bölüm).
"""

import argparse
import re

import pandas as pd

from gida.alerjen import alerjenleri_bul, sadelestir
from gida.ayarlar import RAPORLAR, SEED, yollar
from gida.katki import ana_kod, katkilari_bul
from gida.ocr import icindekiler_ayikla, metin_oku, ocr_hazir
from gida.veri.kesif import gorsel_indir, kucuk_gorsel_url
from gida.veri.yukle import veri_kumesi

RAPOR = RAPORLAR / "ocr"


def _kelimeler(metin: str) -> set[str]:
    return {k for k in re.findall(r"[a-z]{3,}", sadelestir(metin or ""))}


def kelime_geri_cagirma(referans: str, ocr: str) -> float | None:
    ref = _kelimeler(referans)
    return len(ref & _kelimeler(ocr)) / len(ref) if ref else None


def _kumeler(metin: str) -> tuple[set, set, set]:
    a = alerjenleri_bul(metin)
    return set(a.icerir), set(a.icerebilir), {ana_kod(k.kod) for k in katkilari_bul(metin)}


def _prf(ciftler: list[tuple[set, set]]) -> dict:
    """Mikro kesinlik / duyarlılık / F1; her çift (referans, tahmin)."""
    dp = sum(len(r & t) for r, t in ciftler)
    yp = sum(len(t - r) for r, t in ciftler)
    yn = sum(len(r - t) for r, t in ciftler)
    kesinlik = dp / (dp + yp) if dp + yp else float("nan")
    duyarlilik = dp / (dp + yn) if dp + yn else float("nan")
    f1 = 2 * dp / (2 * dp + yp + yn) if dp + yp + yn else float("nan")
    return {"dp": dp, "yp": yp, "yn": yn, "kesinlik": round(kesinlik, 3),
            "duyarlilik": round(duyarlilik, 3), "f1": round(f1, 3)}  # fmt: skip


def degerlendir(n: int = 100) -> pd.DataFrame:
    motor = ocr_hazir()
    if motor is None:
        raise SystemExit("OCR motoru yok (bkz. gida/ocr.py).")
    df = veri_kumesi(
        n_ab=0, sutunlar=["code", "ingredients_text", "image_ingredients_url", "ic_dil"]
    )
    df = df[df.image_ingredients_url.notna() & df.ingredients_text.notna() & (df.ic_dil == "tr")]
    df = df[df.ingredients_text.str.len() >= 30].sample(frac=1, random_state=SEED)
    klasor = yollar().kok / "ara" / "ocr_gorseller"
    satirlar = []
    for r in df.itertuples(index=False):
        if len(satirlar) >= n:
            break
        yol = gorsel_indir(kucuk_gorsel_url(r.image_ingredients_url, "full"), klasor)
        if yol is None:
            continue
        try:
            ham = metin_oku(yol, motor)
        except ValueError:
            continue
        ocr = icindekiler_ayikla(ham)
        satirlar.append({"code": r.code, "kelime_geri_cagirma": kelime_geri_cagirma(r.ingredients_text, ocr),
                         "ocr": ocr, "ingredients_text": r.ingredients_text})  # fmt: skip
        print(f"{len(satirlar)}/{n} {r.code} {satirlar[-1]['kelime_geri_cagirma']:.2f}", flush=True)
    urunler = pd.DataFrame(satirlar)
    ref = urunler.ingredients_text.map(_kumeler)
    tah = urunler.ocr.map(_kumeler)

    def ozet_satirlari(maske, ad):
        r, t = ref[maske], tah[maske]
        for i, olcu in enumerate(["alerjen_icerir", "alerjen_icerebilir", "katki"]):
            yield {"kume": ad, "urun": int(maske.sum()), "olcu": olcu,
                   **_prf([(a[i], b[i]) for a, b in zip(r, t, strict=True)])}  # fmt: skip

    iyi = urunler.kelime_geri_cagirma >= 0.8
    ozet = pd.DataFrame([*ozet_satirlari(urunler.code.notna(), "hepsi"),
                         *ozet_satirlari(iyi, "okunakli (kelime geri çağırma >= 0,8)")])  # fmt: skip
    RAPOR.mkdir(parents=True, exist_ok=True)
    ek = "" if motor == "vision" else f"_{motor}"
    urunler.round(3).to_csv(RAPOR / f"urunler{ek}.csv", index=False)
    ozet.to_csv(RAPOR / f"ozet{ek}.csv", index=False)
    kgc = urunler.kelime_geri_cagirma
    dagilim = pd.DataFrame([{
        "motor": motor, "urun": len(urunler), "kelime_geri_cagirma_ortalama": round(kgc.mean(), 3),
        "medyan": round(kgc.median(), 3), "orani_0.8_ustu": round((kgc >= 0.8).mean(), 3),
        "orani_0.5_alti": round((kgc < 0.5).mean(), 3),
    }])  # fmt: skip
    dagilim.to_csv(RAPOR / f"kelime{ek}.csv", index=False)
    print(dagilim.to_string(index=False))
    print(ozet.to_string(index=False))
    return ozet


if __name__ == "__main__":
    ayr = argparse.ArgumentParser(prog="python -m gida.model.ocr_degerlendir")
    ayr.add_argument("--n", type=int, default=100)
    degerlendir(ayr.parse_args().n)
