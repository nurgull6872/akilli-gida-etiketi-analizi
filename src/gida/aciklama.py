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

from gida.alerjen import ALERJENLER, alerjenleri_bul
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
    ad = ad[:1].lower() + ad[1:]
    return f"{ad} ({k.kod})" if ad else k.kod


def _alerjen_adi(alerjen: str, ifade: str | None) -> str:
    """'süt' ya da metindeki ifade farklıysa 'gluten (buğday unu)'."""
    ad = _ALERJEN_KISA[alerjen]
    ifade = (ifade or "").strip().lower()
    return f"{ad} ({ifade})" if ifade and ifade != ad else ad


def _bas_harf(metin: str) -> str:
    return metin[:1].upper() + metin[1:]


def _ondalik(sayi: float) -> str:
    return f"{round(sayi, 1):g}".replace(".", ",")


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
    metin_var = isinstance(icindekiler, str) and bool(icindekiler.strip())
    alerjen = alerjenleri_bul(icindekiler)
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
    if metin_var and not alerjen_maddeleri:
        alerjen_maddeleri.append("İçindekiler metninde yasal olarak bildirilmesi zorunlu 14 alerjenden hiçbiri bulunmadı.")  # fmt: skip

    # Uygunluk: yalnızca kesin olan sonuçlar söylenir
    uygunluk = []
    if "gluten" in alerjen.icerir:
        uygunluk.append("Gluten içerdiği için glutensiz beslenenlere uygun değil.")
    elif "gluten" in alerjen.icerebilir:
        uygunluk.append("Gluten bulaşma riski var; çölyak hastaları için uygun olmayabilir.")
    hayvansal = [ad for a, ad in _HAYVANSAL.items() if a in alerjen.icerir]
    hayvansal += [_katki_adi(k) for k in katkilar if (_bilgi(k) or {}).get("vegan") == "değil"]
    if metin_var and _JELATIN.search(icindekiler):
        hayvansal.append("jelatin")
    if hayvansal:
        uygunluk.append(_bas_harf(f"{_liste(hayvansal)} içerdiği için vegan değil."))
    else:
        belirsiz = [_katki_adi(k) for k in katkilar
                    if (_bilgi(k) or {}).get("vegan") == "kaynağa bağlı"]  # fmt: skip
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
