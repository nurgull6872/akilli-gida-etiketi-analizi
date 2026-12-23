"""FastAPI servisi: içindekiler metni ya da barkoddan ürün analizi.

    uvicorn gida.servis:app --reload          # http://127.0.0.1:8000/docs

Uçlar:
    GET  /saglik           servis ayakta mı, hangi bileşenler hazır
    POST /analiz           içindekiler metni (ve varsa ad, Nutri-Score, besin değerleri) → analiz
    GET  /urun/{barkod}    önce yerel veri kümesinde, yoksa Open Food Facts'te arar → analiz
    GET  /ara?q=...        yerel veri kümesinde ürün adıyla arama (en çok 8 sonuç)
    POST /ocr              etiket fotoğrafı → içindekiler metni → analiz (OCR kuruluysa)

Analiz: Nutri-Score (üründe varsa o, yoksa modelin tahmini), alerjenler, katkı maddeleri ve
sade Türkçe açıklama. `llm=true` ile açıklama Gemini'ye yazdırılır; anahtar yoksa ya da
denetim geçmezse şablon döner (bkz. `gida.llm_aciklama`).

Web arayüzü: `web/` klasöründeki React uygulaması derlendiyse (`web/dist`) ana adreste sunulur.

Ayarlar (ortam değişkenleri):
    GIDA_OFF_CANLI=0       yerelde bulunmayan barkod için Open Food Facts'e gitme
"""

import os
from contextlib import asynccontextmanager
from functools import cache

import pandas as pd
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from gida.aciklama import _ESIK, _bilgi, _riskler, aciklama_olustur, icerik_metni_mi
from gida.alerjen import ALERJENLER, alerjenleri_bul, sadelestir
from gida.ayarlar import PROJE_KOKU, yollar
from gida.katki import ana_kod, katkilari_bul
from gida.llm_aciklama import aciklama_uret
from gida.model.nutriscore import modeli_yukle

OFF_URL = "https://world.openfoodfacts.org/api/v2/product/{barkod}.json"
OFF_ALANLAR = (
    "code,product_name,brands,image_front_url,ingredients_text,ingredients_text_tr,"
    "nutriscore_grade,nutriments"
)
BESIN_SUTUNLARI = ["fat_100g", "saturated_fat_100g", "sugars_100g", "salt_100g"]
TAHMIN_NOTU = (
    "Nutri-Score, ürün adı ve içindekiler metninden modelle tahmin edildi; resmî değer "
    "değildir ve bir sınıf yukarı ya da aşağı sapabilir."
)


class Istek(BaseModel):
    icindekiler: str = Field(..., min_length=1, max_length=10_000, examples=[
        "Buğday unu, şeker, yağsız süt tozu, koruyucu (potasyum sorbat). Fındık içerebilir."
    ])  # fmt: skip
    urun_adi: str | None = Field(None, max_length=300)
    nutriscore: str | None = Field(None, pattern="^[a-eA-E]$", description="Biliniyorsa")
    besin: dict[str, float | None] | None = Field(
        None, description="100 g için: fat_100g, saturated_fat_100g, sugars_100g, salt_100g"
    )
    llm: bool = Field(False, description="Açıklamayı Gemini ile akıcılaştır")

    @field_validator("besin")
    @classmethod
    def _besin_araligi(cls, besin):
        for anahtar, deger in (besin or {}).items():
            if deger is not None and not 0 <= deger <= 100:
                raise ValueError(f"{anahtar} 100 g için 0 ile 100 arasında olmalı.")
        return besin


@cache
def _model():
    return modeli_yukle()


@cache
def _urunler() -> pd.DataFrame | None:
    """Yerel veri kümesindeki Türkiye ürünleri (barkod araması için); dosya yoksa None."""
    yol = yollar().dataset_dil
    if not yol.exists():
        return None
    sutunlar = ["code", "grup", "product_name", "brands", "image_url", "ingredients_text",
                "nutriscore_grade", *BESIN_SUTUNLARI]  # fmt: skip
    df = pd.read_parquet(yol, columns=sutunlar)
    df = df[df.grup != "AB"].drop_duplicates("code").set_index("code")
    df["_ad_arama"] = df.product_name.fillna("").map(sadelestir)
    return df


def _metin(deger) -> str | None:
    return deger.strip() if isinstance(deger, str) and deger.strip() else None


def _harf(deger) -> str | None:
    """Nutri-Score harfi (A-E); "unknown", "not-applicable" ya da boşsa None."""
    harf = (_metin(deger) or "").upper()
    return harf if harf in {"A", "B", "C", "D", "E"} else None


def nutriscore_bul(urun_adi: str | None, icindekiler: str | None, verilen: str | None) -> dict:
    verilen = _harf(verilen)
    if verilen:
        return {"deger": verilen, "kaynak": "urun", "olasiliklar": None, "not": None}
    model = _model()
    if model is None or not _metin(icindekiler):
        return {"deger": None, "kaynak": None, "olasiliklar": None, "not": None}
    girdi = pd.DataFrame({"product_name": [urun_adi or ""], "ingredients_text": [icindekiler]})
    olasilik = model.predict_proba(girdi)[0]
    siniflar = [str(c).upper() for c in model.classes_]
    return {
        "deger": siniflar[int(olasilik.argmax())],
        "kaynak": "tahmin",
        "olasiliklar": {c: round(float(p), 3) for c, p in zip(siniflar, olasilik, strict=True)},
        "not": TAHMIN_NOTU,
    }


def besin_duzeyleri(besin: dict | None) -> list[dict]:
    """Yağ, doymuş yağ, şeker ve tuz için 100 g'daki değer ve FSA düzeyi (düşük / orta / yüksek)."""
    sonuc = []
    for sutun, (ad, dusuk, yuksek) in _ESIK.items():
        deger = (besin or {}).get(sutun)
        if deger is None or pd.isna(deger):
            continue
        duzey = "yüksek" if deger > yuksek else "düşük" if deger <= dusuk else "orta"
        sonuc.append({"anahtar": sutun, "ad": ad, "deger": round(float(deger), 2), "duzey": duzey,
                      "esik_dusuk": dusuk, "esik_yuksek": yuksek})  # fmt: skip
    return sonuc


def analiz_et(icindekiler, urun_adi=None, nutriscore=None, besin=None, llm=False) -> dict:
    icindekiler, urun_adi = _metin(icindekiler), _metin(urun_adi)
    if not icerik_metni_mi(icindekiler):
        # ".", "12345" gibi metinlerle tahmin yapılmaz ve "alerjen yok" denmez
        icindekiler = None
    ns = nutriscore_bul(urun_adi, icindekiler, nutriscore)
    alerjen = alerjenleri_bul(icindekiler)
    ifade = {}
    for b in alerjen.bulgular:
        ifade.setdefault((b.alerjen, b.tur), b.ifade)
    riskler = _riskler()
    katkilar = []
    for k in katkilari_bul(icindekiler):
        bilgi = _bilgi(k) or {}
        katkilar.append({
            "kod": k.kod, "ad": k.ad, "siniflar": list(k.siniflar), "metindeki_ifade": k.ifade,
            "aciklama": bilgi.get("aciklama") or None, "not": bilgi.get("not") or None,
            "vegan": bilgi.get("vegan") or None, "efsa_asiri_tuketim_riski": riskler.get(ana_kod(k.kod)),
        })  # fmt: skip
    # Açıklamada Nutri-Score yalnızca ürünün kendi değeriyse kullanılır; tahmin ayrı alanda kalır
    ns_aciklama = ns["deger"] if ns["kaynak"] == "urun" else None
    if llm:
        s = aciklama_uret(icindekiler, ns_aciklama, besin, urun_adi)
        aciklama, kaynak, sebep = s.aciklama, s.kaynak, s.sebep
    else:
        aciklama = aciklama_olustur(icindekiler, ns_aciklama, besin, urun_adi)
        kaynak, sebep = "sablon", ""
    return {
        "urun_adi": urun_adi,
        "icindekiler": icindekiler,
        "nutriscore": ns,
        "alerjenler": {
            "icerir": [
                {"alerjen": a, "ad": ALERJENLER[a], "metindeki_ifade": ifade.get((a, "icerir"))}
                for a in alerjen.icerir
            ],
            "icerebilir": [{"alerjen": a, "ad": ALERJENLER[a]} for a in alerjen.icerebilir],
        },
        "katkilar": katkilar,
        "besin_duzeyleri": besin_duzeyleri(besin),
        # İçindekiler metninde bulunan ifadeler (arayüz metni vurgulamak için kullanır)
        "vurgular": [
            *({"ifade": b.ifade, "tur": "alerjen", "alerjen": b.alerjen} for b in alerjen.bulgular),
            *({"ifade": k["metindeki_ifade"], "tur": "katki", "kod": k["kod"]} for k in katkilar),
        ],
        "aciklama": {
            "ozet": aciklama.ozet,
            "bolumler": {b: m for b, m in aciklama.bolumler.items() if m},
            "uyari": aciklama.uyari,
            "metin": aciklama.metin,
            "kaynak": kaynak,
            "sablona_donus_sebebi": sebep or None,
        },
    }


def off_urun(barkod: str) -> dict | None:
    """Open Food Facts'ten canlı ürün bilgisi; bulunamazsa None."""
    import httpx

    try:
        cevap = httpx.get(
            OFF_URL.format(barkod=barkod),
            params={"fields": OFF_ALANLAR},
            headers={"User-Agent": "akilli-gida-etiketi/0.1"},
            timeout=10,
        )
        veri = cevap.json() if cevap.status_code == 200 else {}
    except (
        httpx.HTTPError,
        ValueError,
    ):  # bağlantı hatası ya da JSON olmayan cevap (bakım sayfası)
        return None
    if (
        not isinstance(veri, dict)
        or veri.get("status") != 1
        or not isinstance(veri.get("product"), dict)
    ):
        return None
    u = veri["product"]
    besin = u.get("nutriments") or {}
    return {
        "product_name": u.get("product_name"),
        "brands": u.get("brands"),
        "image_url": u.get("image_front_url"),
        "ingredients_text": u.get("ingredients_text_tr") or u.get("ingredients_text"),
        "nutriscore_grade": u.get("nutriscore_grade"),
        "fat_100g": besin.get("fat_100g"),
        "saturated_fat_100g": besin.get("saturated-fat_100g"),
        "sugars_100g": besin.get("sugars_100g"),
        "salt_100g": besin.get("salt_100g"),
    }


@asynccontextmanager
async def _baslangic(app: FastAPI):
    _model()  # ilk istekte beklememek için
    yield


app = FastAPI(
    title="Akıllı Gıda Etiketi",
    description="İçindekiler metninden Nutri-Score tahmini, alerjen ve katkı maddesi çıkarımı, "
    "sade Türkçe açıklama.",
    version="0.1.0",
    lifespan=_baslangic,
)


@app.exception_handler(RequestValidationError)
async def _dogrulama_hatasi(istek: Request, hata: RequestValidationError) -> JSONResponse:
    """Doğrulama hataları Türkçe tek bir mesajla (arayüz `detail` metnini gösterir)."""
    mesajlar = []
    for h in hata.errors():
        alan = ".".join(str(p) for p in h.get("loc", ())[1:]) or "istek"
        if h.get("type") == "missing":
            mesajlar.append(f"{alan} alanı eksik.")
        elif h.get("type") == "string_too_long":
            mesajlar.append(f"{alan} en çok {h['ctx']['max_length']} karakter olabilir.")
        elif h.get("type") == "string_too_short":
            mesajlar.append(f"{alan} boş olamaz.")
        elif alan == "nutriscore":
            mesajlar.append("Nutri-Score A ile E arasında bir harf olmalı.")
        elif h.get("type") == "value_error":
            mesajlar.append(str(h.get("ctx", {}).get("error") or h.get("msg")))
        else:
            mesajlar.append(f"{alan} geçersiz.")
    return JSONResponse(status_code=422, content={"detail": " ".join(dict.fromkeys(mesajlar))})


@app.get("/saglik")
def saglik() -> dict:
    from gida.llm_aciklama import env_yukle
    from gida.ocr import ocr_hazir

    env_yukle()
    urunler = _urunler()
    return {
        "durum": "ok",
        "nutriscore_modeli": _model() is not None,
        "yerel_urun_sayisi": 0 if urunler is None else len(urunler),
        "gemini_anahtari": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")),
        "ocr": ocr_hazir(),
    }  # fmt: skip


@app.post("/analiz")
def analiz(istek: Istek) -> dict:
    if not icerik_metni_mi(istek.icindekiler):
        raise HTTPException(422, "İçindekiler metni bir içerik listesine benzemiyor; etiketteki "
                                 "içindekiler yazısını gir.")  # fmt: skip
    return analiz_et(istek.icindekiler, istek.urun_adi, istek.nutriscore, istek.besin, istek.llm)


@app.get("/urun/{barkod}")
def urun(barkod: str, llm: bool = False) -> dict:
    barkod = barkod.strip().replace(" ", "")
    # isascii: "١٢٣" (Arapça rakam) gibi değerler de isdigit sayılır
    if not (barkod.isascii() and barkod.isdigit()) or not 6 <= len(barkod) <= 14:
        raise HTTPException(422, "Barkod 6-14 haneli bir sayı olmalı.")
    urunler = _urunler()
    # 12 haneli UPC-A, veri kümesinde başına 0 eklenmiş 13 haneli EAN olarak durabilir
    adaylar = [barkod, barkod.zfill(13)] if len(barkod) == 12 else [barkod]
    yerel = next((b for b in adaylar if urunler is not None and b in urunler.index), None)
    if yerel:
        u, kaynak = urunler.loc[yerel].to_dict(), "yerel"
    elif os.environ.get("GIDA_OFF_CANLI", "1") != "0" and (u := off_urun(barkod)):
        kaynak = "openfoodfacts"
    else:
        raise HTTPException(404, f"{barkod} barkodlu ürün bulunamadı. Numarayı kontrol et ya da "
                                 "etiketin fotoğrafıyla dene.")  # fmt: skip
    besin = {s: (None if pd.isna(u.get(s)) else float(u[s])) for s in BESIN_SUTUNLARI}
    sonuc = analiz_et(u.get("ingredients_text"), u.get("product_name"), u.get("nutriscore_grade"),
                      besin, llm)  # fmt: skip
    return {"barkod": barkod, "urun_kaynagi": kaynak, "besin": besin,
            "marka": _metin(u.get("brands")), "gorsel": _metin(u.get("image_url")), **sonuc}  # fmt: skip


@app.get("/ara")
def ara(q: str) -> list[dict]:
    """Yerel veri kümesinde ürün adıyla arama: önce adı sorguyla başlayanlar, sonra içerenler."""
    urunler = _urunler()
    sorgu = sadelestir(q).strip()
    if urunler is None or len(sorgu) < 2:
        return []
    ad = urunler._ad_arama
    # Barkodu 14 haneden uzun kayıtlar (/urun ucunun kabul etmediği) gösterilmez
    kod = urunler.index.to_series()
    gecerli = kod.str.len().between(6, 14) & kod.str.isdigit()
    bulunan = urunler[gecerli & ad.str.contains(sorgu, regex=False)]
    bulunan = bulunan.assign(_bas=~bulunan._ad_arama.str.startswith(sorgu),
                             _icerik=bulunan.ingredients_text.isna())  # fmt: skip
    bulunan = bulunan.sort_values(["_icerik", "_bas", "_ad_arama"]).head(8)
    return [
        {"barkod": kod, "ad": r.product_name, "marka": _metin(r.brands), "gorsel": _metin(r.image_url),
         "nutriscore": _harf(r.nutriscore_grade)}
        for kod, r in bulunan.iterrows()
    ]  # fmt: skip


@app.post("/ocr")
def ocr(dosya: UploadFile, llm: bool = False) -> dict:
    # async değil: OCR saniyeler sürer, düz fonksiyon iş parçacığı havuzunda çalışır ve servis
    # bu sırada diğer isteklere cevap vermeye devam eder
    from gida.ocr import icindekiler_bul, metin_oku, ocr_hazir

    if not ocr_hazir():
        raise HTTPException(503, "OCR kurulu değil (bkz. README).")
    veri = dosya.file.read(10 * 1024 * 1024 + 1)
    if len(veri) > 10 * 1024 * 1024:
        raise HTTPException(413, "Görsel 10 MB'tan büyük olamaz.")
    try:
        ham = metin_oku(veri)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    icindekiler, yontem = icindekiler_bul(ham)
    if yontem == "bos":
        raise HTTPException(422, "Görselde okunabilir bir metin bulunamadı.")
    if not icindekiler:
        # Metin okundu ama içindekiler listesine benzeyen bir kısım yok (su etiketi, adres, tablo):
        # okunan metin geri verilir, kullanıcı isterse düzenleyip metin olarak analiz eder.
        raise HTTPException(422, {
            "mesaj": "Fotoğrafta içindekiler listesi bulunamadı. Etiketin içindekiler kısmını "
                     "çekmeyi dene ya da okunan metni düzenleyip analiz et.",
            "ocr_metni": ham,
        })  # fmt: skip
    return {"ocr_metni": ham, "icindekiler_kaynagi": yontem, **analiz_et(icindekiler, llm=llm)}


# Derlenmiş web arayüzü (web/dist) varsa ana adreste; API uçları önce tanımlandığı için öncelikli
_ARAYUZ = PROJE_KOKU / "web" / "dist"
if _ARAYUZ.is_dir():
    app.mount("/", StaticFiles(directory=_ARAYUZ, html=True), name="arayuz")
