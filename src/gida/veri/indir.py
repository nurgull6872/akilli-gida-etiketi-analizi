"""Open Food Facts dökümünü indirme.

- İndirme yarıda kesilirse kaldığı yerden devam eder (`.part` dosyası).
- Open Food Facts dosyayı her gece yeniden üretir. Kaldığı yerden devam ederken
  sunucudaki dosya değişmişse iki farklı günün parçaları birbirine karışmasın diye
  `If-Range` başlığı kullanılır: dosya değiştiyse indirme baştan başlar.
- İndirilen dosyanın tarihi ve SHA-256 özeti `data/kaynak.json` dosyasına yazılır.
  Bu dosya Git'te tutulur; sonuçların hangi veri sürümüyle elde edildiği bellidir.
"""

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

PARCA = 1 << 20  # 1 MB


def indir(url: str, hedef: Path, deneme: int = 10) -> Path:
    if hedef.exists():
        print(f"Zaten var, atlanıyor: {hedef} ({hedef.stat().st_size / 1e9:.2f} GB)")
        return hedef

    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_name(hedef.name + ".part")
    for i in range(1, deneme + 1):
        try:
            _devam_ettir(url, gecici, _bilgi_dosyasi(hedef))
            gecici.replace(hedef)
            return hedef
        except (urllib.error.URLError, http.client.HTTPException, OSError) as hata:
            if i == deneme:
                raise
            bekle = min(2**i, 60)  # toplamda ~5 dakikalık kesintiye dayanır
            print(f"\nBağlantı koptu ({hata}). {bekle} sn sonra kaldığı yerden devam edilecek...")
            time.sleep(bekle)
    return hedef


def _bilgi_dosyasi(hedef: Path) -> Path:
    return hedef.with_name(hedef.name + ".sunucu.json")


def _devam_ettir(url: str, gecici: Path, bilgi_yolu: Path) -> None:
    mevcut = gecici.stat().st_size if gecici.exists() else 0
    sunucu = json.loads(bilgi_yolu.read_text(encoding="utf-8")) if bilgi_yolu.exists() else {}

    istek = urllib.request.Request(url)
    dogrulayici = sunucu.get("etag") or sunucu.get("last_modified")
    if mevcut and dogrulayici:
        istek.add_header("Range", f"bytes={mevcut}-")
        istek.add_header("If-Range", dogrulayici)
    else:
        mevcut = 0

    try:
        yanit = urllib.request.urlopen(istek, timeout=60)
    except urllib.error.HTTPError as hata:
        if hata.code == 416:  # istenen aralık yok: dosya zaten tamamen inmiş
            return
        raise

    with yanit:
        if yanit.status == 200:  # baştan (ilk indirme ya da sunucudaki dosya değişti)
            mevcut = 0
            bilgi_yolu.write_text(
                json.dumps(
                    {
                        "etag": yanit.headers.get("ETag"),
                        "last_modified": yanit.headers.get("Last-Modified"),
                    }
                ),
                encoding="utf-8",
            )
        toplam = mevcut + int(yanit.headers.get("Content-Length") or 0)
        inen, son = mevcut, mevcut
        with open(gecici, "ab" if mevcut else "wb") as f:
            while parca := yanit.read(PARCA):
                f.write(parca)
                inen += len(parca)
                if inen - son >= 50 * PARCA:
                    print(f"\r{inen / 1e9:.2f} / {toplam / 1e9:.2f} GB", end="", flush=True)
                    son = inen
    print(f"\r{inen / 1e9:.2f} / {toplam / 1e9:.2f} GB")
    if toplam and inen != toplam:
        raise ConnectionError(f"Eksik indirme: {inen:,} / {toplam:,} bayt")


def sha256(dosya: Path) -> str:
    ozet = hashlib.sha256()
    with open(dosya, "rb") as f:
        while parca := f.read(8 * PARCA):
            ozet.update(parca)
    return ozet.hexdigest()


def kaynak_bilgisi_guncel_mi(dosya: Path, cikti: Path) -> bool:
    """`cikti` (kaynak.json) diskteki dökümü mü anlatıyor?

    Depodan çekilen kaynak.json başka bir günün dökümüne ait olabilir. SHA-256 hesaplamak
    yavaş olduğu için önce ucuz bilgiler karşılaştırılır: dosya boyutu ve sunucudaki tarih.
    """
    if not cikti.exists():
        return False
    kayitli = json.loads(cikti.read_text(encoding="utf-8"))
    if kayitli.get("boyut_bayt") != dosya.stat().st_size:
        return False
    bilgi_yolu = _bilgi_dosyasi(dosya)
    if bilgi_yolu.exists():
        sunucu = json.loads(bilgi_yolu.read_text(encoding="utf-8"))
        if sunucu.get("last_modified") != kayitli.get("sunucudaki_tarih"):
            return False
    return True


def kaynak_bilgisi_yaz(dosya: Path, url: str, cikti: Path) -> dict:
    """İndirilen dökümün kimliğini (tarih, boyut, SHA-256) JSON olarak kaydeder."""
    bilgi_yolu = _bilgi_dosyasi(dosya)
    sunucu = json.loads(bilgi_yolu.read_text(encoding="utf-8")) if bilgi_yolu.exists() else {}
    bilgi = {
        "url": url,
        "sunucudaki_tarih": sunucu.get("last_modified"),
        "indirme_tarihi": datetime.fromtimestamp(dosya.stat().st_mtime, tz=UTC).isoformat(
            timespec="seconds"
        ),
        "boyut_bayt": dosya.stat().st_size,
        "sha256": sha256(dosya),
    }
    cikti.parent.mkdir(parents=True, exist_ok=True)
    cikti.write_text(json.dumps(bilgi, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return bilgi
