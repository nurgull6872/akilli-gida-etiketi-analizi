"""Nutri-Score için dil modelleri: BERTurk ve XLM-R ince ayarı (fine-tuning).

Temel modelle (TF-IDF + lojistik regresyon, `gida.model.nutriscore`) aynı girdi, aynı bölme ve
aynı ölçütler kullanılır; böylece sonuçlar doğrudan karşılaştırılabilir. Girdi yalnızca ürün adı
ve içindekiler metnidir (besin değerleri sızıntı olur).

Adımlar:

    python -m gida.model.nutriscore_bert veri          # yerelde: Colab'a yüklenecek küçük dosya
    python -m gida.model.nutriscore_bert temel         # yerelde: temel modelin aynı verideki sonucu
    python -m gida.model.nutriscore_bert egit          # GPU'lu makinede (Colab): deneyler + test

`veri` adımı projenin kendi ortamında çalışır. `egit` adımı torch ve transformers ister ve GPU
olmadan çok yavaştır; `notebooks/07_nutriscore_dil_modelleri.ipynb` Colab'da adım adım çalıştırır.
Bu yüzden `egit` yalnızca numpy, pandas, scikit-learn, torch ve transformers'a dayanır.

Deneyler (seçim: Türkiye ürünlerinin doğrulama kümesindeki makro-F1; her deneyde en iyi epok):
    berturk_tr      BERTurk, yalnızca Türkiye eğitim verisi
    xlmr_tr         XLM-R, yalnızca Türkiye eğitim verisi
    berturk_tr_ab   BERTurk, Türkiye + Avrupa havuzunun ilk 20 bin ürününden eğitim kümesinde
                    olanlar (yaklaşık 14 bin)
    xlmr_tr_ab      XLM-R, aynı Türkiye + Avrupa verisi
Test kümesine yalnızca doğrulamada en iyi olan deneyle, bir kez bakılır.
Çıktı: bert_dogrulama.csv ve bert_test.csv (Colab'dan indirilip reports/nutriscore/ altına konur).
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from gida.model.olcutler import SINIFLAR, olc

VERI_DOSYASI = "nutriscore_bert_veri.csv.gz"
N_AB_EGITIM = 20_000
N_AB_DOGRULAMA = 3_000
MODELLER = {
    "berturk": "dbmdz/bert-base-turkish-cased",
    "xlmr": "FacebookAI/xlm-roberta-base",
}
DENEYLER = {
    "berturk_tr": {"model": "berturk", "ab": False, "epok": 8, "lr": 3e-5},
    "xlmr_tr": {"model": "xlmr", "ab": False, "epok": 8, "lr": 2e-5},
    "berturk_tr_ab": {"model": "berturk", "ab": True, "epok": 3, "lr": 3e-5},
    "xlmr_tr_ab": {"model": "xlmr", "ab": True, "epok": 3, "lr": 2e-5},
}
SEED = 42
MAKS_UZUNLUK = 256
YIGIN = 16


def veri_hazirla(hedef: Path | None = None) -> Path:
    """Eğitim için gereken satır ve sütunları tek bir küçük dosyaya yazar (Colab'a yüklenir)."""
    from gida.ayarlar import yollar
    from gida.model.nutriscore import GEREKEN_SUTUNLAR, HEDEF, kullanilabilir
    from gida.veri.yukle import avrupa_alt_kumesi, veri_kumesi

    df = kullanilabilir(veri_kumesi(sutunlar=GEREKEN_SUTUNLAR))
    tr = df[df.grup != "AB"]
    ab = df[df.grup == "AB"]
    # Avrupa: sabit rastgele sıradaki ilk ürünler (temel modelle aynı alt küme mantığı)
    ab_egitim = avrupa_alt_kumesi(ab[ab.kume == "train"], N_AB_EGITIM)
    ab_egitim = ab_egitim[ab_egitim.grup == "AB"]
    ab_val = ab[ab.kume == "val"].sort_values("ab_sira").head(N_AB_DOGRULAMA)
    sutunlar = ["code", "grup", "kume", "product_name", "ingredients_text", HEDEF]
    veri = pd.concat([tr, ab_egitim, ab_val], ignore_index=True)[sutunlar]
    hedef = hedef or yollar().kok / VERI_DOSYASI
    hedef.parent.mkdir(parents=True, exist_ok=True)
    veri.to_csv(hedef, index=False)
    print(pd.crosstab(veri.grup.where(veri.grup == "AB", "TR"), veri.kume).to_string())
    print(f"{len(veri)} satır, {hedef.stat().st_size / 1e6:.1f} MB: {hedef}")
    return hedef


def temel_sonuc() -> pd.DataFrame:
    """Temel modelin (TF-IDF + lojistik regresyon) aynı veri sürümündeki Türkiye sonuçları.

    Dil modelleriyle karşılaştırma aynı ürünler üzerinde yapılsın diye ayrıca hesaplanır.
    """
    from gida.model.nutriscore import (
        GEREKEN_SUTUNLAR,
        HEDEF,
        RAPOR,
        kullanilabilir,
        secilen_modeli_egit,
    )
    from gida.veri.yukle import veri_kumesi

    df = kullanilabilir(veri_kumesi(sutunlar=GEREKEN_SUTUNLAR))
    model = secilen_modeli_egit(df)
    satirlar = []
    for kume in ["val", "test"]:
        tr = df[(df.kume == kume) & (df.grup != "AB")]
        satirlar.append(
            {"deney": "temel_tfidf_logreg", "kume": kume, **olc(tr[HEDEF], model.predict(tr))}
        )
    tablo = pd.DataFrame(satirlar).round(4)
    tablo.to_csv(RAPOR / "bert_temel.csv", index=False)
    print(tablo.to_string(index=False))
    return tablo


def _olc(veri: pd.DataFrame, tahmin: np.ndarray) -> list[dict]:
    satirlar = []
    for grup, maske in [("TR", veri.grup != "AB"), ("AB", veri.grup == "AB")]:
        if maske.any():
            m = maske.to_numpy()
            satirlar.append({"grup": grup, **olc(veri.nutriscore_grade.to_numpy()[m], tahmin[m])})
    return satirlar


def egit(veri_yolu: Path, cikti: Path, deneyler: list[str], hizli: bool = False) -> None:
    import torch
    from torch.utils.data import DataLoader
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        get_linear_schedule_with_warmup,
    )

    cihaz = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Cihaz: {cihaz}" + ("" if cihaz == "cuda" else " (GPU yok: çok yavaş olur)"))
    veri = pd.read_csv(veri_yolu, dtype={"code": str}).fillna({"product_name": ""})
    if hizli:  # yalnızca kodun çalıştığını görmek için
        veri = veri.groupby(["grup", "kume"], group_keys=False).head(40)
    sinif_no = {s: i for i, s in enumerate(SINIFLAR)}
    cikti.mkdir(parents=True, exist_ok=True)

    def yukleyici(tok, df, karistir):
        def birlestir(yigin):
            kod = tok([y[0] for y in yigin], [y[1] for y in yigin], truncation="only_second",
                      max_length=MAKS_UZUNLUK, padding=True, return_tensors="pt")  # fmt: skip
            kod["labels"] = torch.tensor([y[2] for y in yigin])
            return kod

        ornekler = list(zip(df.product_name, df.ingredients_text,
                            df.nutriscore_grade.map(sinif_no), strict=True))  # fmt: skip
        uretec = torch.Generator().manual_seed(SEED)
        return DataLoader(ornekler, batch_size=YIGIN, shuffle=karistir, collate_fn=birlestir,
                          generator=uretec)  # fmt: skip

    def tahmin_et(model, yuk):
        model.eval()
        tahmin = []
        with torch.no_grad():
            for yigin in yuk:
                yigin = {k: v.to(cihaz) for k, v in yigin.items() if k != "labels"}
                tahmin.append(model(**yigin).logits.argmax(-1).cpu().numpy())
        return np.array(SINIFLAR)[np.concatenate(tahmin)]

    def calistir(ad: str, test: bool = False):
        d = DENEYLER[ad]
        torch.manual_seed(SEED)
        egitim = veri[(veri.kume == "train") & (d["ab"] | (veri.grup != "AB"))]
        val = veri[veri.kume == "val"]
        tok = AutoTokenizer.from_pretrained(MODELLER[d["model"]])
        model = AutoModelForSequenceClassification.from_pretrained(
            MODELLER[d["model"]], num_labels=len(SINIFLAR)
        ).to(cihaz)
        # Sınıflar dengesiz: az örnekli sınıfın hatası daha ağır (temel modeldeki "balanced" gibi)
        sayim = egitim.nutriscore_grade.map(sinif_no).value_counts().reindex(range(5), fill_value=1)
        agirlik = torch.tensor((len(egitim) / (5 * sayim)).to_numpy(), dtype=torch.float).to(cihaz)
        kayip = torch.nn.CrossEntropyLoss(weight=agirlik)
        egitim_yuk = yukleyici(tok, egitim, True)
        val_yuk = yukleyici(tok, val, False)
        epok = 1 if hizli else d["epok"]
        adim = len(egitim_yuk) * epok
        opt = torch.optim.AdamW(model.parameters(), lr=d["lr"], weight_decay=0.01)
        plan = get_linear_schedule_with_warmup(opt, int(0.1 * adim), adim)
        # torch.amp.GradScaler eski torch sürümlerinde yok
        olcekleyici = torch.cuda.amp.GradScaler(enabled=cihaz == "cuda")
        satirlar, en_iyi = [], (-1.0, None)
        for e in range(1, epok + 1):
            model.train()
            bas, toplam = time.time(), 0.0
            for yigin in egitim_yuk:
                yigin = {k: v.to(cihaz) for k, v in yigin.items()}
                etiket = yigin.pop("labels")
                with torch.autocast(device_type=cihaz, enabled=cihaz == "cuda"):
                    k = kayip(model(**yigin).logits.float(), etiket)
                opt.zero_grad()
                olcekleyici.scale(k).backward()
                olcekleyici.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                olcekleyici.step(opt)
                olcekleyici.update()
                plan.step()
                toplam += k.item()
            olcum = _olc(val, tahmin_et(model, val_yuk))
            tr_f1 = next(o["makro_f1"] for o in olcum if o["grup"] == "TR")
            for o in olcum:
                satirlar.append({"deney": ad, "epok": e, "egitim_n": len(egitim),
                                 "egitim_kaybi": round(toplam / len(egitim_yuk), 4), **o})  # fmt: skip
            print(f"{ad} epok {e}/{epok}: kayıp {toplam / len(egitim_yuk):.3f}, "
                  f"TR doğrulama makro-F1 {tr_f1:.3f} ({time.time() - bas:.0f} sn)", flush=True)  # fmt: skip
            if tr_f1 > en_iyi[0]:
                en_iyi = (tr_f1, e)
                if test:
                    torch.save(model.state_dict(), cikti / "en_iyi.pt")
        if test:
            model.load_state_dict(torch.load(cikti / "en_iyi.pt"))
            test_kumesi = veri[veri.kume == "test"]
            sonuc = pd.DataFrame(
                _olc(test_kumesi, tahmin_et(model, yukleyici(tok, test_kumesi, False)))
            )
            sonuc.insert(0, "deney", ad)
            sonuc.insert(1, "epok", en_iyi[1])
            return satirlar, sonuc
        return satirlar, None

    tum = []
    for ad in deneyler:
        satirlar, _ = calistir(ad)
        tum += satirlar
        pd.DataFrame(tum).round(4).to_csv(cikti / "bert_dogrulama.csv", index=False)
    dogrulama = pd.DataFrame(tum)
    tr = dogrulama[dogrulama.grup == "TR"]
    en_iyi = tr.loc[tr.makro_f1.idxmax()]
    print(tr.loc[tr.groupby("deney").makro_f1.idxmax()].round(3).to_string(index=False))
    print(f"\nSeçilen: {en_iyi.deney} (epok {en_iyi.epok}); test için yeniden eğitiliyor…")
    # Seçilen deney aynı tohumla yeniden eğitilir; en iyi epoktaki ağırlıklarla teste bakılır
    _, test_sonucu = calistir(en_iyi.deney, test=True)
    test_sonucu.round(4).to_csv(cikti / "bert_test.csv", index=False)
    (cikti / "bert_secilen.json").write_text(json.dumps(
        {"deney": en_iyi.deney, "epok": int(en_iyi.epok), "model": MODELLER[DENEYLER[en_iyi.deney]["model"]],
         "dogrulama_tr_makro_f1": round(float(en_iyi.makro_f1), 4)}, indent=2) + "\n")  # fmt: skip
    print(test_sonucu.round(3).to_string(index=False))


def main() -> None:
    ayr = argparse.ArgumentParser(prog="python -m gida.model.nutriscore_bert")
    ayr.add_argument("adim", choices=["veri", "temel", "egit"])
    ayr.add_argument("--veri", type=Path, default=Path(VERI_DOSYASI))
    ayr.add_argument("--cikti", type=Path, default=Path("bert_sonuc"))
    ayr.add_argument("--deneyler", nargs="+", default=list(DENEYLER), choices=list(DENEYLER))
    ayr.add_argument("--hizli", action="store_true", help="küçük örnekle kodu dene")
    arg = ayr.parse_args()
    if arg.adim == "veri":
        veri_hazirla()
    elif arg.adim == "temel":
        temel_sonuc()
    else:
        egit(arg.veri, arg.cikti, arg.deneyler, arg.hizli)


if __name__ == "__main__":
    main()
