"""Açıklamanın Gemini ile akıcı Türkçeye çevrilmesi (isteğe bağlı katman).

Hibrit yapı:

1. Bilgiler kurallardan ve bilgi tabanından toplanır (`bilgiler`): alerjenler, dikkat edilmesi
   gerekenler, katkı sayısı, Nutri-Score ve besin değerleri. Gemini burada yok.
2. Gemini yalnızca özet, alerjen, dikkat ve besin bölümlerini sade Türkçe cümlelere çevirir:
   System Instruction ile kurallar, Few-Shot örnekleri (`data/aciklama_ornekleri.json`) ve
   JSON Schema ile sabit biçimli cevap.
3. Katkı maddeleri bölümünü her zaman şablon yazar: en uzun ve en hataya açık bölüm (çok katkılı
   üründe atlama, anlam kayması) ve bilgisi zaten bilgi tabanından geliyor.
4. Cevap kodla denetlenir (`denetle`): bilgi paketinde olmayan bir E kodu, alerjen ya da hüküm
   kelimesi geçiyorsa veya bulunan bir alerjen ya da uyarı atlanmışsa cevap atılır.
5. Anahtar yoksa, Gemini hata verirse ya da denetim geçmezse şablonun tamamı kullanılır.

Anahtar proje kökündeki `.env` dosyasından okunur (Git'e girmez):

    GEMINI_API_KEY=...
    GEMINI_MODEL=gemini-3.5-flash-lite # isteğe bağlı

Komut satırı:

    python -m gida.llm_aciklama "Buğday unu, şeker, süt tozu. Fındık içerebilir."
    python -m gida.llm_aciklama --kod 8691070634701
    python -m gida.llm_aciklama deneme --n 50      # rastgele Türkiye ürünlerinde deneme
"""

import argparse
import json
import os
import re
import time
from dataclasses import dataclass

from gida.aciklama import _ALERJEN_KISA, _NUTRISCORE, UYARI, Aciklama, aciklama_olustur
from gida.alerjen import alerjenleri_bul
from gida.ayarlar import PROJE_KOKU, RAPORLAR, SEED
from gida.katki import katkilari_bul

VARSAYILAN_MODEL = "gemini-3.5-flash-lite"
ZAMAN_ASIMI_MS = 60_000  # daha uzun süren istekte şablon gösterilir
TEKRAR_BEKLE = 5.0  # 429 / 503 sonrası tekrar denemeden önce saniye
ORNEK_YOLU = PROJE_KOKU / "data" / "aciklama_ornekleri.json"
RAPOR = RAPORLAR / "aciklama"

SISTEM = """Sen bir gıda etiketi asistanısın. Görevin, sana JSON olarak verilen ürün bilgilerini \
tüketicinin kolayca anlayacağı sade, kısa ve akıcı Türkçe cümlelere çevirmek.

Kurallar:
1. Yalnızca verilen bilgileri kullan. Bilgide olmayan hiçbir alerjen, katkı maddesi, E kodu, \
besin değeri ya da özellik ekleme. Kendi bilgini kullanma.
2. "alerjenler.icerir" ve "alerjenler.icerebilir" içindeki her alerjeni mutlaka yaz; hiçbirini \
atlama. Alerjen yoksa bunu bir cümleyle söyle.
3. Katkı maddelerini tek tek anlatma ve E kodu yazma; ayrı bir bölümde listeleniyorlar. Özette \
yalnızca "katki_sayisi" ile kaç katkı olduğunu söyleyebilirsin.
4. "dikkat" listesindeki her maddeyi anlamını değiştirmeden aktar; yeni uyarı ekleme.
5. Besin bölümünde Nutri-Score'u "nutriscore_anlami" ile, besin değerlerini "besin" listesindeki \
düzeylerle (düşük/orta/yüksek) anlat; yüksek olanları öne çıkar.
6. Ürün hakkında "sağlıklı", "zararlı", "tehlikeli" gibi hüküm verme; tıbbi tavsiye verme.
7. Bilgi verilmeyen bir bölüm için boş metin döndür.
8. Özet en fazla iki cümle olsun. Siz/sen hitabı kullanma; nesnel ve sakin bir dil kullan.
9. Kısa ve gündelik cümleler kur: "barındırmaktadır", "bulunmaktadır" yerine "var", "içeriyor" de.
"""

SEMA = {
    "type": "object",
    "properties": {
        "ozet": {"type": "string", "description": "En fazla iki cümlelik genel özet"},
        "alerjenler": {"type": "string", "description": "İçerdiği ve içerebileceği alerjenler"},
        "dikkat": {"type": "array", "items": {"type": "string"},
                   "description": "Dikkat edilmesi gerekenler, her biri bir cümle"},
        "besin": {"type": "string", "description": "Nutri-Score ve besin değeri yorumu"},
    },
    "required": ["ozet", "alerjenler", "dikkat", "besin"],
}  # fmt: skip

# Çıktıda geçerse bilgi paketinde de geçmesi gereken kelimeler (alerjen adları ve hükümler)
_DENETLENEN = sorted(
    set(_ALERJEN_KISA.values())
    | {"buğday", "arpa", "çavdar", "yulaf", "glüten", "fındık", "ceviz", "badem", "fıstık",
       "kaju", "laktoz", "peynir", "tereyağı", "karides", "midye", "sülfit", "kükürt",
       "sağlıklı", "sağlıksız", "zararlı", "tehlikeli", "kanser", "zehir", "doğal", "katkısız",
       "organik", "riskli", "glutensiz", "vegan", "vejetaryen", "helal", "şekersiz", "diyabet"}
)  # fmt: skip
# Etiket yabancı dildeyse Gemini ifadeyi Türkçeye çevirir ("wheat" -> "buğday"). Bilgide bu
# karşılıklardan biri geçiyorsa kelime uydurma sayılmaz.
_KARSILIK = {
    "buğday": ("wheat", "weizen", "blé", "froment", "trigo"),
    "arpa": ("barley", "gerste", "orge"),
    "çavdar": ("rye", "roggen", "seigle"),
    "yulaf": ("oat", "hafer", "avoine"),
    "glüten": ("gluten",),
    "fındık": ("hazelnut", "haselnuss", "haselnüsse", "noisette"),
    "ceviz": ("walnut", "walnuss", "noix"),
    "badem": ("almond", "mandel", "amande"),
    "fıstık": ("fıstığ", "peanut", "pistachio", "erdnuss", "erdnüsse", "arachide", "pistache"),
    "kaju": ("cashew",),
    "laktoz": ("lactose", "laktose"),
    "peynir": ("cheese", "käse", "fromage"),
    "tereyağı": ("butter", "beurre"),
    "karides": ("shrimp", "prawn", "garnele", "crevette"),
    "midye": ("mussel", "muschel", "moule"),
    "sülfit": ("sulphite", "sulfite", "sulfit"),
    "kükürt": ("sulphur", "sulfur", "schwefel"),
}
_E_KODU = re.compile(r"\be\s?-?(\d{3,4})\s?([a-h])?\b", re.IGNORECASE)


def _kucuk(metin: str) -> str:
    return metin.replace("I", "ı").replace("İ", "i").lower()


@dataclass(frozen=True)
class Sonuc:
    aciklama: Aciklama
    kaynak: str  # "gemini" ya da "sablon"
    sebep: str = ""  # şablona düşüldüyse neden


def _ifade(alerjen: str, ifade: str | None) -> str | None:
    """Metindeki ifade (küçük harf); alerjenin adıyla aynıysa None."""
    ifade = _kucuk(ifade or "").strip()
    return ifade if ifade and ifade != _ALERJEN_KISA[alerjen] else None


def bilgiler(icindekiler, nutriscore=None, besin=None, urun_adi=None) -> dict:
    """Gemini'ye verilecek bilgi paketi: yalnızca kurallardan ve bilgi tabanından gelir."""
    sablon = aciklama_olustur(icindekiler, nutriscore, besin, urun_adi)
    alerjen = alerjenleri_bul(icindekiler)
    ifade = {}
    for b in alerjen.bulgular:
        ifade.setdefault((b.alerjen, b.tur), b.ifade)
    ns = (nutriscore if isinstance(nutriscore, str) else "").strip().upper()
    return {
        "urun_adi": urun_adi.strip() if isinstance(urun_adi, str) and urun_adi.strip() else None,
        "icindekiler_var": isinstance(icindekiler, str) and bool(icindekiler.strip()),
        "alerjenler": {
            "icerir": [
                {
                    "alerjen": _ALERJEN_KISA[a],
                    "metindeki_ifade": _ifade(a, ifade.get((a, "icerir"))),
                }
                for a in alerjen.icerir
            ],
            "icerebilir": [_ALERJEN_KISA[a] for a in alerjen.icerebilir],
        },
        "dikkat": sablon.bolumler["Dikkat edilmesi gerekenler"],
        "katki_sayisi": len(katkilari_bul(icindekiler)),
        "nutriscore": ns if ns in "ABCDE" and ns else None,
        "nutriscore_anlami": _NUTRISCORE.get(ns.lower()) if ns else None,
        "besin": [m for m in sablon.bolumler["Besin değeri"] if not m.startswith("Nutri-Score")],
    }


def denetle(cikti: dict, bilgi: dict) -> str:
    """Boş metin: cevap güvenli. Aksi hâlde reddetme sebebi."""
    if not isinstance(cikti, dict) or set(SEMA["required"]) - set(cikti):
        return "eksik alan"
    if not isinstance(cikti["dikkat"], list) or not all(
        isinstance(c, str) for c in cikti["dikkat"]
    ):
        return "dikkat listesi bozuk"
    metin = _kucuk(" ".join([cikti["ozet"], cikti["alerjenler"], cikti["besin"], *cikti["dikkat"]]))
    kaynak = _kucuk(json.dumps(bilgi, ensure_ascii=False))

    # 1. Uydurma: bilgi paketinde olmayan E kodu ya da denetlenen kelime. Katkılar ayrı bölümde;
    # E kodu yalnızca bilgide geçiyorsa yazılabilir (ör. "Karmin (E120) içerdiği için vegan değil")
    bilgideki = {m.group(1) for m in _E_KODU.finditer(kaynak)}
    for m in _E_KODU.finditer(metin):
        if m.group(1) not in bilgideki:
            return f"bilgide olmayan E kodu: E{m.group(1)}"
    for kelime in _DENETLENEN:
        bilgide = kelime in kaynak or any(k in kaynak for k in _KARSILIK.get(kelime, ()))
        if re.search(rf"\b{re.escape(kelime)}", metin) and not bilgide:
            return f"bilgide olmayan ifade: {kelime}"
    ns = re.search(r"nutri-?score\W{0,3}([a-e])\b", metin)
    if ns and (bilgi["nutriscore"] or "").lower() != ns.group(1):
        return "Nutri-Score yanlış"

    # 2. Eksik: bulunan her alerjen ve dikkat maddesi yazılmış olmalı
    for a in bilgi["alerjenler"]["icerir"]:
        if _kucuk(a["alerjen"]) not in metin and _kucuk(a["metindeki_ifade"] or "-") not in metin:
            return f"atlanan alerjen: {a['alerjen']}"
    for a in bilgi["alerjenler"]["icerebilir"]:
        if _kucuk(a) not in metin:
            return f"atlanan alerjen (içerebilir): {a}"
    if bilgi["dikkat"] and not cikti["dikkat"]:
        return "dikkat maddeleri atlandı"
    for anahtar in ("vegan", "glutensiz", "çölyak"):
        if any(anahtar in _kucuk(d) for d in bilgi["dikkat"]) and anahtar not in metin:
            return f"dikkat maddesi atlandı: {anahtar}"
    return ""


def _aciklamaya(cikti: dict, sablon: Aciklama) -> Aciklama:
    """Gemini'nin bölümleri + şablonun katkı bölümü."""
    katki = next(b for b in sablon.bolumler if b.startswith("Katkı maddeleri"))
    return Aciklama(
        cikti["ozet"].strip(),
        {
            "Alerjenler": [cikti["alerjenler"].strip()] if cikti["alerjenler"].strip() else [],
            "Dikkat edilmesi gerekenler": [d.strip() for d in cikti["dikkat"] if d.strip()],
            katki: sablon.bolumler[katki],
            "Besin değeri": [cikti["besin"].strip()] if cikti["besin"].strip() else [],
        },
        UYARI,
    )


def env_yukle() -> None:
    """Proje kökündeki .env dosyasını ortam değişkenlerine ekler (var olanları ezmez)."""
    yol = PROJE_KOKU / ".env"
    if not yol.exists():
        return
    for satir in yol.read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if satir and not satir.startswith("#") and "=" in satir:
            ad, deger = satir.split("=", 1)
            os.environ.setdefault(ad.strip(), deger.strip().strip("'\""))


def istemci():
    """Gemini istemcisi; anahtar yoksa None."""
    env_yukle()
    anahtar = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not anahtar:
        return None
    from google import genai

    return genai.Client(api_key=anahtar, http_options={"timeout": ZAMAN_ASIMI_MS})


def _ornekler() -> list[dict]:
    return json.loads(ORNEK_YOLU.read_text(encoding="utf-8"))


def _istek(bilgi: dict, model: str = VARSAYILAN_MODEL) -> tuple[list, dict]:
    icerik = []
    for o in _ornekler():
        icerik.append(
            {"role": "user", "parts": [{"text": json.dumps(o["girdi"], ensure_ascii=False)}]}
        )
        icerik.append(
            {"role": "model", "parts": [{"text": json.dumps(o["cikti"], ensure_ascii=False)}]}
        )
    icerik.append({"role": "user", "parts": [{"text": json.dumps(bilgi, ensure_ascii=False)}]})
    ayar = {
        "system_instruction": SISTEM,
        "response_mime_type": "application/json",
        "response_json_schema": SEMA,
        "temperature": 0.2,
        # Görev yalnızca yeniden yazmak: düşünme en aza indirilir (2.x ve 3.x farklı ayar alır)
        "thinking_config": {"thinking_budget": 0}
        if model.startswith("gemini-2")
        else {"thinking_level": "low"},
    }
    return icerik, ayar


def aciklama_uret(icindekiler, nutriscore=None, besin=None, urun_adi=None, client="varsayilan",
                  model: str | None = None) -> Sonuc:  # fmt: skip
    """Gemini ile açıklama; olmazsa şablon. `client=None` Gemini'yi kapatır."""
    sablon = aciklama_olustur(icindekiler, nutriscore, besin, urun_adi)
    bilgi = bilgiler(icindekiler, nutriscore, besin, urun_adi)
    if not bilgi["icindekiler_var"]:
        return Sonuc(sablon, "sablon", "içindekiler metni yok")
    if client == "varsayilan":
        client = istemci()
    if client is None:
        return Sonuc(sablon, "sablon", "GEMINI_API_KEY yok")
    model = model or os.environ.get("GEMINI_MODEL") or VARSAYILAN_MODEL
    icerik, ayar = _istek(bilgi, model)
    try:
        for deneme_no in range(2):  # geçici yoğunluk ya da kota hatasında bir kez daha denenir
            try:
                cevap = client.models.generate_content(model=model, contents=icerik, config=ayar)
                break
            except Exception as e:
                if deneme_no == 0 and getattr(e, "code", None) in (429, 503):
                    time.sleep(TEKRAR_BEKLE)
                    continue
                raise
        cikti = json.loads(cevap.text or "")
    except Exception as e:  # noqa: BLE001 — ağ, kota, model adı, bozuk JSON: hepsinde şablon
        return Sonuc(sablon, "sablon", f"hata: {type(e).__name__}: {str(e)[:200]}")
    sebep = denetle(cikti, bilgi)
    if sebep:
        return Sonuc(sablon, "sablon", f"denetim: {sebep}")
    return Sonuc(_aciklamaya(cikti, sablon), "gemini")


def deneme(n: int = 50, bekle: float = 4.0, tur: int = 3, tur_bekle: float = 60.0) -> None:
    """Rastgele n Türkiye ürününde dener; sonuçlar reports/aciklama/gemini_deneme.csv.

    Google tarafındaki geçici hatalarda (yoğunluk, zaman aşımı) ürün, `tur_bekle` saniye sonra
    en fazla `tur` kez daha denenir. Böylece ölçüm Google'ın o anki yoğunluğunu değil, bizim
    denetimimizi gösterir; hâlâ hata verenler raporda ayrıca sayılır.
    """
    import pandas as pd

    from gida.veri.yukle import veri_kumesi

    client = istemci()
    if client is None:
        raise SystemExit(".env dosyasında GEMINI_API_KEY yok.")
    df = veri_kumesi(n_ab=0)
    df = df[df.ingredients_text.notna() & (df.ingredients_text.str.len() > 20)]
    df = df.sample(n, random_state=SEED)
    sonuc: dict[str, dict] = {}
    bekleyen = list(df.itertuples(index=False))
    for t in range(1 + tur):
        if t:
            print(
                f"--- {len(bekleyen)} ürün hata verdi; {tur_bekle:g} sn sonra {t}. tekrar",
                flush=True,
            )
            time.sleep(tur_bekle)
        hatali = []
        for i, r in enumerate(bekleyen, 1):
            besin = r._asdict()
            bas = time.time()
            s = aciklama_uret(r.ingredients_text, r.nutriscore_grade, besin, r.product_name,
                              client=client)  # fmt: skip
            sure = time.time() - bas
            sablon = aciklama_olustur(r.ingredients_text, r.nutriscore_grade, besin, r.product_name)
            sonuc[r.code] = {"code": r.code, "kaynak": s.kaynak, "sebep": s.sebep,
                             "deneme_turu": t, "sure_sn": round(sure, 1),
                             "gemini": s.aciklama.metin if s.kaynak == "gemini" else "",
                             "sablon": sablon.metin,
                             "ingredients_text": r.ingredients_text}  # fmt: skip
            print(
                f"{i}/{len(bekleyen)} {r.code} {s.kaynak} {s.sebep[:80]} ({sure:.1f} sn)",
                flush=True,
            )
            if s.sebep.startswith("hata"):
                hatali.append(r)
            time.sleep(bekle)
        bekleyen = hatali
        if not bekleyen:
            break
    tablo = pd.DataFrame([sonuc[k] for k in df.code])
    tablo["durum"] = tablo.sebep.map(
        lambda x: "gemini" if not x else "google_hatasi" if x.startswith("hata") else
        "denetimde_reddedildi" if x.startswith("denetim") else "diger"
    )  # fmt: skip
    RAPOR.mkdir(parents=True, exist_ok=True)
    tablo.to_csv(RAPOR / "gemini_deneme.csv", index=False)
    print(tablo.durum.value_counts().to_string())
    print(tablo[tablo.sebep != ""].sebep.str[:80].value_counts().to_string())
    gem = tablo[tablo.durum == "gemini"]
    if len(gem):
        print(
            f"Gemini cevabı süresi (sn): medyan {gem.sure_sn.median():.1f}, en uzun {gem.sure_sn.max():.1f}"
        )


def main() -> None:
    ayr = argparse.ArgumentParser(prog="python -m gida.llm_aciklama")
    ayr.add_argument("metin", nargs="?", help="içindekiler metni ya da 'deneme'")
    ayr.add_argument("--kod", help="veri kümesindeki bir ürünün barkodu")
    ayr.add_argument("--n", type=int, default=50)
    ayr.add_argument("--bekle", type=float, default=4.0, help="istekler arası saniye (kota)")
    ayr.add_argument("--tur", type=int, default=3, help="Google hatası verenler için tekrar turu")
    arg = ayr.parse_args()
    if arg.metin == "deneme":
        deneme(arg.n, arg.bekle, arg.tur)
        return
    if arg.kod:
        from gida.veri.yukle import veri_kumesi

        df = veri_kumesi(n_ab=0)
        satir = df[df.code == arg.kod]
        if satir.empty:
            raise SystemExit(f"{arg.kod} veri kümesinde yok.")
        r = satir.iloc[0]
        s = aciklama_uret(r.ingredients_text, r.nutriscore_grade, r.to_dict(), r.product_name)
    elif arg.metin:
        s = aciklama_uret(arg.metin)
    else:
        ayr.error("metin, --kod ya da 'deneme' gerekli")
    print(f"[kaynak: {s.kaynak}{' — ' + s.sebep if s.sebep else ''}]\n")
    print(s.aciklama.metin)


if __name__ == "__main__":
    main()
