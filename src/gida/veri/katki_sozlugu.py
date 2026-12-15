"""Katkı maddesi sözlüğünü Open Food Facts'in katkı maddesi taksonomisinden oluşturur.

Taksonomi herkese açık (ODbL) ve her katkı maddesi için E-numarasını, birçok dilde adını
ve eş anlamlılarını, sınıfını (koruyucu, renklendirici...) içeriyor. Tekrar üretilebilirlik
için belirli bir sürüm (git commit) indirilir; sürüm `TAKSONOMI_SURUMU` sabitinde.

Çıktı: `data/katki_sozlugu.json` (Git'te tutulur). Yalnızca İngilizce adı E-numarasıyla
başlayan kayıtlar ve
Türkçe, İngilizce, Fransızca, Almanca adlar alınır.

    python -m gida.veri.katki_sozlugu
"""

import json
import re
import urllib.request

from gida.ayarlar import PROJE_KOKU

TAKSONOMI_SURUMU = "4036a887b8ea2b74937af8e80bb076574e90d079"  # 11 Aralık 2026
TAKSONOMI_URL = (
    "https://raw.githubusercontent.com/openfoodfacts/openfoodfacts-server/"
    f"{TAKSONOMI_SURUMU}/taxonomies/additives.txt"
)
SOZLUK = PROJE_KOKU / "data" / "katki_sozlugu.json"
DILLER = ("tr", "en", "fr", "de")

_DIL_SATIRI = re.compile(r"^([a-z]{2}):\s*(.+)$")
_OZELLIK = re.compile(r"^([a-z_]+):([a-z]{2}):\s*(.+)$")


def ayristir(metin: str) -> dict[str, dict]:
    """Taksonomi metnini kayıtlara ayırır. Anahtar: `e330` gibi küçük harfli E-kodu."""
    kayitlar = {}
    for blok in re.split(r"\n\s*\n", metin):
        adlar: dict[str, list[str]] = {}
        ozellik: dict[str, str] = {}
        ebeveyn = []
        for satir in blok.splitlines():
            satir = satir.strip()
            if not satir or satir.startswith("#"):
                continue
            if satir.startswith("<"):
                ebeveyn.append(satir[1:].strip())
            elif m := _OZELLIK.match(satir):
                if m.group(2) == "en":
                    ozellik[m.group(1)] = m.group(3).strip()
            elif m := _DIL_SATIRI.match(satir):
                adlar[m.group(1)] = [a.strip() for a in m.group(2).split(",") if a.strip()]
        en = adlar.get("en") or adlar.get("xx")
        if not en:  # E-numarası adın başından alınır (bazı kayıtlarda e_number alanı yok)
            continue
        kod = en[0].replace(" ", "").lower()  # "E330" → "e330"; "E322(i)" → "e322(i)"
        kod = re.sub(r"[()]", "", kod)
        if not re.fullmatch(r"e\d{3,4}[a-z]*", kod):
            continue
        kayitlar[kod] = {
            "kod": _gorunen_kod(kod),
            "adlar": {d: adlar[d] for d in DILLER if d in adlar},
            "siniflar": [
                s.strip().removeprefix("en:")
                for s in ozellik.get("additives_classes", "").split(",")
                if s.strip()
            ],
            "ebeveyn": [
                e.removeprefix("en:").lower() for e in ebeveyn if e.lower().startswith("en:e")
            ],
            "efsa_asiri_maruziyet_riski": ozellik.get("efsa_evaluation_overexposure_risk"),
        }
    return kayitlar


def _gorunen_kod(kod: str) -> str:
    """`e322i` → `E322i`, `e150d` → `E150d`, `e14xx` → `E14XX`."""
    return "E" + kod[1:] if not kod.endswith("xx") else "E" + kod[1:].upper()


def olustur() -> dict[str, dict]:
    with urllib.request.urlopen(TAKSONOMI_URL, timeout=60) as yanit:
        metin = yanit.read().decode("utf-8")
    kayitlar = ayristir(metin)
    SOZLUK.write_text(
        json.dumps(
            {"kaynak": TAKSONOMI_URL, "lisans": "ODbL (Open Food Facts)", "katkilar": kayitlar},
            ensure_ascii=False,
            indent=1,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"{len(kayitlar)} katkı maddesi yazıldı: {SOZLUK}")
    return kayitlar


if __name__ == "__main__":
    olustur()
