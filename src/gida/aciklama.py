"""Ürün için sade Türkçe açıklama (şablonla, dil modeli olmadan).

Açıklamadaki her bilgi kurallardan gelir; hiçbir şey tahmin edilmez ya da uydurulmaz:

- alerjenler `gida.alerjen`, katkı maddeleri `gida.katki` çıkarımından,
- katkıların aşırı tüketim riski Open Food Facts katkı sözlüğündeki EFSA değerlendirmesinden,
- besin değerleri yorumu Birleşik Krallık gıda ajansının (FSA) "trafik ışığı" eşiklerinden
  (100 g için; içecekler için ayrı eşikler burada kullanılmıyor),
- katkıların ne işe yaradığı `data/katki_aciklamalari.csv` bilgi tabanından (E koduyla doğrudan
  bakılır; bilgi tabanında olmayan katkıların yalnızca adı yazılır),
- Nutri-Score verilirse olduğu gibi aktarılır.

İleride bir dil modeli eklenirse aynı `Aciklama` nesnesini girdi olarak alıp yalnızca
cümleleri akıcılaştıracak; bilgi kaynağı yine bu modül olacak.

Komut satırı:

    python -m gida.aciklama "Buğday unu, şeker, süt tozu, E322. Fındık içerebilir."
    python -m gida.aciklama --kod 8690504000000     # veri kümesindeki bir ürün
"""

import argparse
import csv
import json
import math
import re
from dataclasses import dataclass, field
from functools import cache

from gida.alerjen import ALERJENLER, alerjenleri_bul, belirsiz_un, glutensiz_tahil, sadelestir
from gida.ayarlar import PROJE_KOKU
from gida.katki import Katki, ana_kod, katkilari_bul

SOZLUK_YOLU = PROJE_KOKU / "data" / "katki_sozlugu.json"
# Sık görülen katkıların elle yazılıp kontrol edilmiş sade Türkçe açıklamaları (bilgi tabanı)
ACIKLAMA_YOLU = PROJE_KOKU / "data" / "katki_aciklamalari.csv"

UYARI = (
    "Bu açıklama içindekiler metninden otomatik çıkarılmıştır ve hatalı ya da eksik olabilir. "
    "Alerjiniz ya da özel bir sağlık durumunuz varsa ambalajdaki bilgiyi kontrol edin."
)

# Alerjenlerin kısa, cümle içinde kullanılacak adları
_ALERJEN_KISA = {
    "gluten": "gluten",
    "crustaceans": "kabuklu deniz ürünleri",
    "eggs": "yumurta",
    "fish": "balık",
    "peanuts": "yer fıstığı",
    "soybeans": "soya",
    "milk": "süt",
    "nuts": "sert kabuklu meyveler",
    "celery": "kereviz",
    "mustard": "hardal",
    "sesame-seeds": "susam",
    "sulphur-dioxide-and-sulphites": "sülfit",
    "lupin": "acı bakla (lupin)",
    "molluscs": "yumuşakçalar",
}
assert _ALERJEN_KISA.keys() == ALERJENLER.keys()

# Hayvansal kaynaklı alerjenler: bulunursa ürün vegan değildir (bulunmaması vegan olduğunu göstermez)
_HAYVANSAL = {"milk": "süt", "eggs": "yumurta", "fish": "balık",
              "crustaceans": "kabuklu deniz ürünü", "molluscs": "yumuşakça"}  # fmt: skip

# Alerjen ya da katkı sayılmayan ama kesin hayvansal olan içerik: jelatin (AB'de katkı maddesi
# değil, bu yüzden katkı çıkarımı onu atlar). Hariç: "bitkisel / vegan jelatin", "jelatinsiz" ve
# jelatinleştirilmiş nişasta ("jelatinize", "gelatinierte Stärke"; bitkisel).
_JELATIN = re.compile(
    r"(?<!bitkisel )(?<!vegan )(?:\b|(?<=rinder)|(?<=runder)|(?<=schweine)|(?<=speise)|(?<=fisch))"
    r"(?:jelatin|gelatin|gélatin)(?!i[zs]|ier|siz|\s*i[çc]ermez)",
    re.IGNORECASE,
)

# Alerjen ya da katkı olmayan hayvansal içerikler (sadeleştirilmiş metinde aranır). Fransızca
# "et" (ve) yüzünden tek başına "et" aranmaz; "bal kabağı", "balık", "balsamik" bal değildir;
# "vegan / bitkisel tavuk", "tavuk aroması" (aroma vericinin kaynağı belli değil) sayılmaz.
_HAYVANSAL_ICERIK = [
    (
        "et",
        r"(?<!vegan )(?<!bitkisel )\b(?:(?:dana|sigir|kuzu|koyun|keci|hindi|tavuk|pilic|domuz|at) )?eti\b(?! ?aroma)",
    ),
    ("et", r"\bet (?:suyu|ozu|parca\w*|bulyon\w*)\b"),
    ("et", r"(?<!vegan )(?<!bitkisel )\b(?:kiyma\w*|sucuk\w*|pastirma\w*|kavurma\w*)"),
    (
        "et",
        r"(?<!vegan )(?<!plant based )\b(?:chicken|beef|pork|lamb|turkey meat|meat|bacon|ham)\b(?! ?(?:flavou?r|aroma|substitute|free))",
    ),
    ("et", r"\b(?:viande|poulet|boeuf|porc|fleisch|huhn|rind|schwein\w*|speck)\b(?! ?aroma)"),
    ("tavuk", r"(?<!vegan )(?<!bitkisel )\btavuk\b(?! ?(?:aroma|cesni|lezzet))"),
    (
        "hayvansal yağ",
        r"\b(?:hayvansal yag\w*|ic yag\w*|kuyruk yag\w*|domuz yag\w*|animal fat|lard|tallow|saindoux|schmalz)\b",
    ),
    ("bal", r"(?<!bal )\b(?:bal|honey|miel|honig)\b(?! ?(?:kabag\w*|mumu|aroma\w*|flavou?r))"),
    ("arı ürünü", r"\b(?:ari sutu|propolis|royal jelly)\b"),
    ("kolajen", r"\b(?:kolajen|kollajen|collagen\w*|kollagen\w*)"),
    ("kemik suyu", r"\b(?:kemik suyu|bone broth)\b"),
]
_HAYVANSAL_ICERIK_RE = [(ad, re.compile(k)) for ad, k in _HAYVANSAL_ICERIK]

# Katkının kaynağı yazılmışsa ("E471 (bitkisel)", "ayçiçek lesitini", "émulsifiant végétal")
# vegan durumu "kaynağa bağlı" değildir
_BITKISEL_KAYNAK = re.compile(
    r"\b(?:bitkisel|vegetable|vegetal\w*|pflanzlich\w*|plant|aycicek\w*|soya|soy|sunflower|"
    r"palm\w*|kanola|kolza|rapeseed|colza|tournesol|misir|corn|vegan)\b"
)
_HAYVANSAL_KAYNAK = re.compile(
    r"\b(?:hayvansal|animal|tierisch\w*|sigir|domuz|pork|beef|yumurta|egg)\b"
)


def icerik_metni_mi(metin) -> bool:
    """İçindekiler metni olarak değerlendirilebilir mi? En az iki harfli bir sözcük olmalı.

    E-kodu da yeter ("E102, E441"). ".", "a", "12345" ya da barkod numarası içindekiler
    değildir; bunlar için "alerjen yok"
    demek yanlış güven verir.
    """
    return isinstance(metin, str) and bool(
        re.search(r"[^\W\d_]{2,}", metin) or re.search(r"\b[eE] ?-?\d{3,4}", metin)
    )


def _kucuk(metin: str) -> str:
    """Türkçe küçük harf: "PEYNİR" → "peynir" (str.lower "peyni̇r" yapar)."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


_YABANCI_HARF = re.compile(r"[äßéèêàâëïîôœûùÿñwqx]")


_NUTRISCORE = {
    "a": "besin kalitesi en yüksek grupta",
    "b": "besin kalitesi iyi",
    "c": "besin kalitesi orta",
    "d": "besin kalitesi düşük",
    "e": "besin kalitesi en düşük grupta",
}

# FSA trafik ışığı eşikleri, 100 g yiyecek için: (düşük üst sınırı, yüksek alt sınırı)
_ESIK = {
    "fat_100g": ("yağ", 3.0, 17.5),
    "saturated_fat_100g": ("doymuş yağ", 1.5, 5.0),
    "sugars_100g": ("şeker", 5.0, 22.5),
    "salt_100g": ("tuz", 0.3, 1.5),
}

_RISK = {"en:high": "yüksek", "en:moderate": "orta"}


@dataclass(frozen=True)
class Aciklama:
    ozet: str
    bolumler: dict[str, list[str]] = field(default_factory=dict)
    uyari: str = UYARI

    @property
    def metin(self) -> str:
        satirlar = [self.ozet, ""]
        for baslik, maddeler in self.bolumler.items():
            if maddeler:
                satirlar.append(f"{baslik}:")
                satirlar += [f"- {m}" for m in maddeler]
                satirlar.append("")
        satirlar.append(self.uyari)
        return "\n".join(satirlar)


@cache
def _riskler() -> dict[str, str]:
    """Ana kod → EFSA aşırı tüketim riski ('yüksek' / 'orta')."""
    if not SOZLUK_YOLU.exists():
        return {}
    katkilar = json.loads(SOZLUK_YOLU.read_text(encoding="utf-8"))["katkilar"]
    return {k: _RISK[v["efsa_asiri_maruziyet_riski"]] for k, v in katkilar.items()
            if v.get("efsa_asiri_maruziyet_riski") in _RISK}  # fmt: skip


@cache
def katki_bilgisi() -> dict[str, dict[str, str]]:
    """Bilgi tabanı: ana kod (küçük harf) → {ad, aciklama, not, vegan}."""
    if not ACIKLAMA_YOLU.exists():
        return {}
    with ACIKLAMA_YOLU.open(encoding="utf-8") as f:
        return {r["kod"].strip().lower(): r for r in csv.DictReader(f)}


def _bilgi(k: Katki) -> dict[str, str] | None:
    """E150a gibi alt türler için bilgi tabanında yoksa ana numaraya (E150) düşer."""
    bilgi = katki_bilgisi()
    a = ana_kod(k.kod)
    return bilgi.get(a) or bilgi.get(a.rstrip("abcdefgh"))


def _liste(ogeler: list[str]) -> str:
    """['a', 'b', 'c'] → 'a, b ve c'."""
    if len(ogeler) <= 1:
        return "".join(ogeler)
    return ", ".join(ogeler[:-1]) + " ve " + ogeler[-1]


def _katki_adi(k: Katki) -> str:
    ad = k.ad if k.ad.upper() != k.kod.upper() else ""
    ad = _kucuk(ad[:1]) + ad[1:]
    return f"{ad} ({k.kod})" if ad else k.kod


def _alerjen_adi(alerjen: str, ifade: str | None) -> str:
    """'süt' ya da metindeki ifade farklıysa 'gluten (buğday unu)'.

    Yabancı dildeki ifade ("Eiweiß", "milk") parantezde gösterilmez: Türkçe açıklamaya bir
    şey katmaz.
    """
    ad = _ALERJEN_KISA[alerjen]
    ifade = _kucuk((ifade or "").strip())
    if not ifade or ifade == ad or _YABANCI_HARF.search(ifade) or not _turkce_mi(ifade):
        return ad
    return f"{ad} ({ifade})"


def _turkce_mi(ifade: str) -> bool:
    """Türkçe harf içeriyor ya da Türkçe alerjen sözcüklerinden biri mi?"""
    if re.search(r"[çğıöşü]", ifade):
        return True
    return bool(re.search(r"\b(?:un|unu|yulaf|arpa|cavdar|kepek|irmik|bulgur|peynir\w*|krema|kaymak|"
                          r"yumurta\w*|balik\w*|karides|midye|kalamar|soya|susam|badem|ceviz|kaju|"
                          r"kereviz|hardal|tereyag\w*|yogurt\w*|gluten|laktoz|kazein|peynir alti suyu)\b",
                          sadelestir(ifade)))  # fmt: skip


def _bas_harf(metin: str) -> str:
    return metin[:1].upper() + metin[1:]


def _ondalik(sayi: float) -> str:
    """1'den küçük değerler iki basamak (0,03 g "0 g" görünmesin), diğerleri bir basamak."""
    return f"{round(sayi, 2 if sayi < 1 else 1):g}".replace(".", ",")


def _sayi(deger) -> float | None:
    try:
        sayi = float(deger)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(sayi) or sayi < 0 else sayi


def _besin_maddeleri(besin: dict | None) -> list[str]:
    maddeler = []
    for sutun, (ad, dusuk, yuksek) in _ESIK.items():
        deger = _sayi((besin or {}).get(sutun))
        if deger is None:
            continue
        duzey = "yüksek" if deger > yuksek else "düşük" if deger <= dusuk else "orta"
        maddeler.append(f"{ad.capitalize()} {duzey}: 100 g'da {_ondalik(deger)} g")
    return maddeler


def _kaynak_yazili(k: Katki, icindekiler: str) -> bool:
    """Katkının bitkisel kaynağı metinde yazılı mı? ("E471 (bitkisel)", "ayçiçek lesitini")

    Katkının metindeki ifadesinin hemen öncesine ve sonrasına (aynı öğe içinde) bakılır.
    """
    sade, ifade = sadelestir(icindekiler), sadelestir(k.ifade)
    i = sade.find(ifade)
    if i < 0:
        return False
    once = re.split(r"[,;]", sade[max(0, i - 30) : i])[-1]
    sonra = re.split(r"[,;]", sade[i + len(ifade) : i + len(ifade) + 30])[0]
    pencere = once + " " + ifade + " " + sonra
    return bool(_BITKISEL_KAYNAK.search(pencere)) and not _HAYVANSAL_KAYNAK.search(pencere)


def aciklama_olustur(
    icindekiler: str | None,
    nutriscore: str | None = None,
    besin: dict | None = None,
    urun_adi: str | None = None,
) -> Aciklama:
    """İçindekiler metninden (ve varsa Nutri-Score ile 100 g besin değerlerinden) açıklama.

    `besin` anahtarları Open Food Facts sütun adlarıdır: fat_100g, saturated_fat_100g,
    sugars_100g, salt_100g.
    """
    metin_var = icerik_metni_mi(icindekiler)
    if not metin_var:
        icindekiler = None
    sade = sadelestir(icindekiler) if metin_var else ""
    alerjen = alerjenleri_bul(icindekiler)
    un_belirsiz = metin_var and "gluten" not in alerjen.icerir and belirsiz_un(icindekiler)
    katkilar = katkilari_bul(icindekiler)
    riskler = _riskler()

    # Alerjenler: gerekçe olarak metindeki ilk ifade gösterilir
    ifade = {}
    for b in alerjen.bulgular:
        ifade.setdefault((b.alerjen, b.tur), b.ifade)
    alerjen_maddeleri = []
    if alerjen.icerir:
        parcalar = [_alerjen_adi(a, ifade.get((a, "icerir"))) for a in alerjen.icerir]
        alerjen_maddeleri.append("İçerir: " + _liste(parcalar))
    if alerjen.icerebilir:
        parcalar = [_ALERJEN_KISA[a] for a in alerjen.icerebilir]
        alerjen_maddeleri.append("Eser miktarda içerebilir: " + _liste(parcalar))
    if un_belirsiz:
        alerjen_maddeleri.append("Cinsi yazılmamış un var; buğday, arpa ya da çavdar unuysa gluten içerir.")  # fmt: skip
    if metin_var and not alerjen_maddeleri:
        alerjen_maddeleri.append("İçindekiler metninde yasal olarak bildirilmesi zorunlu 14 alerjenden hiçbiri bulunmadı.")  # fmt: skip

    # Uygunluk: yalnızca kesin olan sonuçlar söylenir
    uygunluk = []
    if "gluten" in alerjen.icerir:
        uygunluk.append("Gluten içerdiği için glutensiz beslenenlere uygun değil.")
    elif "gluten" in alerjen.icerebilir:
        uygunluk.append("Gluten bulaşma riski var; çölyak hastaları için uygun olmayabilir.")
    elif un_belirsiz:
        uygunluk.append("Unun cinsi yazılmadığı için glutensiz beslenenlere uygun olup olmadığı anlaşılamıyor.")  # fmt: skip
    if "gluten" not in alerjen.icerir and glutensiz_tahil(icindekiler):
        uygunluk.append(
            "Glutensiz olarak belirtilmiş tahıl (yulaf ya da buğday nişastası) içeriyor; çölyak "
            "hastalarının çoğu için uygundur, yulafa duyarlı olanlar dikkat etmeli."
        )
    hayvansal = [ad for a, ad in _HAYVANSAL.items() if a in alerjen.icerir]
    for ad, kalip in _HAYVANSAL_ICERIK_RE:
        if ad not in hayvansal and kalip.search(sade):
            hayvansal.append(ad)
    hayvansal += [_katki_adi(k) for k in katkilar if (_bilgi(k) or {}).get("vegan") == "değil"]
    if metin_var and _JELATIN.search(icindekiler):
        hayvansal.append("jelatin")
    if hayvansal:
        uygunluk.append(_bas_harf(f"{_liste(hayvansal)} içerdiği için vegan değil."))
    else:
        belirsiz = [_katki_adi(k) for k in katkilar
                    if (_bilgi(k) or {}).get("vegan") == "kaynağa bağlı"
                    and not _kaynak_yazili(k, icindekiler)]  # fmt: skip
        if belirsiz:
            uygunluk.append(
                _bas_harf(
                    f"{_liste(belirsiz)} bitkisel ya da hayvansal kaynaklı olabilir; "
                    "vegan olup olmadığı etiketten anlaşılamıyor."
                )
            )

    # Katkılar metindeki sırasıyla. İşlev (renklendirici, koruyucu...) gösterilmez: aynı katkının
    # birden fazla işlevi olabilir ve üründe hangisiyle kullanıldığı sözlükten bilinemez.
    # Bilgi tabanında açıklaması olanlar ayrı satırda açıklamasıyla, diğerleri tek satırda.
    katki_maddeleri = []
    digerleri = []
    for k in katkilar:
        bilgi = _bilgi(k)
        if bilgi:
            satir = _bas_harf(f"{_katki_adi(k)}: {bilgi['aciklama']}")
            if bilgi["not"]:
                satir += f" {bilgi['not']}"
            katki_maddeleri.append(satir)
        else:
            digerleri.append(_katki_adi(k))
    if digerleri:
        katki_maddeleri.append(
            _bas_harf(("Diğer: " if katki_maddeleri else "") + _liste(digerleri))
        )
    for duzey in ("yüksek", "orta"):
        riskli = [_katki_adi(k) for k in katkilar if riskler.get(ana_kod(k.kod)) == duzey]
        if riskli:
            katki_maddeleri.append(
                f"EFSA'ya göre {_liste(riskli)} için bazı kişilerde günlük kabul edilebilir miktarın "
                f"aşılma riski {duzey}. Bu, tek bir ürüne değil toplam tüketime bağlıdır."
            )

    besin_maddeleri = []
    ns = (nutriscore if isinstance(nutriscore, str) else "").strip().lower()
    if ns in _NUTRISCORE:
        besin_maddeleri.append(f"Nutri-Score {ns.upper()}: {_NUTRISCORE[ns]}.")
    besin_maddeleri += _besin_maddeleri(besin)

    # Özet: tek cümle
    if not metin_var:
        ozet = "Bu ürünün içindekiler bilgisi yok; alerjen ve katkı maddesi değerlendirilemedi."
    else:
        parcalar = []
        if alerjen.icerir:
            parcalar.append(_liste([_ALERJEN_KISA[a] for a in alerjen.icerir]) + " içeriyor")
        elif un_belirsiz:
            parcalar.append("cinsi yazılmamış un içeriyor, gluten içerip içermediği belli değil")
        else:
            parcalar.append("bildirimi zorunlu alerjen içermiyor görünüyor")
        parcalar.append(
            f"{len(katkilar)} katkı maddesi var" if katkilar else "katkı maddesi bulunmadı"
        )
        ozet = "; ".join(parcalar) + "."
        ozet = ozet[0].upper() + ozet[1:]
    if ns in _NUTRISCORE:
        ozet += f" Nutri-Score: {ns.upper()}."
    if urun_adi and isinstance(urun_adi, str) and urun_adi.strip():
        ozet = f"{urun_adi.strip()}: {ozet}"

    return Aciklama(
        ozet,
        {
            "Alerjenler": alerjen_maddeleri,
            "Dikkat edilmesi gerekenler": uygunluk,
            f"Katkı maddeleri ({len(katkilar)})": katki_maddeleri,
            "Besin değeri": besin_maddeleri,
        },
    )


def main() -> None:
    ayr = argparse.ArgumentParser(prog="python -m gida.aciklama")
    ayr.add_argument("metin", nargs="?", help="içindekiler metni")
    ayr.add_argument("--kod", help="veri kümesindeki bir ürünün barkodu")
    arg = ayr.parse_args()
    if arg.kod:
        from gida.veri.yukle import veri_kumesi

        df = veri_kumesi(n_ab=0)
        satir = df[df.code == arg.kod]
        if satir.empty:
            raise SystemExit(f"{arg.kod} veri kümesinde yok.")
        r = satir.iloc[0]
        a = aciklama_olustur(r.ingredients_text, r.nutriscore_grade, r.to_dict(), r.product_name)
    elif arg.metin:
        a = aciklama_olustur(arg.metin)
    else:
        ayr.error("metin ya da --kod gerekli")
    print(a.metin)


if __name__ == "__main__":
    main()
