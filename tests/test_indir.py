"""İndirilen dökümün kaynak bilgisi."""

import hashlib
import json

from gida.veri import indir


def test_kaynak_bilgisi(tmp_path):
    dosya = tmp_path / "products.csv.gz"
    dosya.write_bytes(b"ornek veri" * 1000)
    cikti = tmp_path / "kaynak.json"

    bilgi = indir.kaynak_bilgisi_yaz(dosya, "https://ornek/products.csv.gz", cikti)

    assert bilgi["sha256"] == hashlib.sha256(b"ornek veri" * 1000).hexdigest()
    assert bilgi["boyut_bayt"] == 10_000
    assert json.loads(cikti.read_text(encoding="utf-8")) == bilgi


def test_dosya_varsa_indirmez(tmp_path):
    dosya = tmp_path / "products.csv.gz"
    dosya.write_bytes(b"var")
    assert indir.indir("http://bu-adres-kullanilmaz.invalid/x", dosya) == dosya


def test_kaynak_bilgisi_guncel_mi(tmp_path):
    dosya = tmp_path / "products.csv.gz"
    dosya.write_bytes(b"ornek veri" * 1000)
    cikti = tmp_path / "kaynak.json"
    sunucu = tmp_path / "products.csv.gz.sunucu.json"
    sunucu.write_text(json.dumps({"last_modified": "Sat, 28 Nov 2026 10:12:57 GMT"}))

    assert not indir.kaynak_bilgisi_guncel_mi(dosya, cikti)  # kaynak.json yok

    indir.kaynak_bilgisi_yaz(dosya, "https://ornek/products.csv.gz", cikti)
    assert indir.kaynak_bilgisi_guncel_mi(dosya, cikti)

    # Sunucuda başka bir günün dökümü indirildi
    sunucu.write_text(json.dumps({"last_modified": "Mon, 14 Dec 2026 09:00:00 GMT"}))
    assert not indir.kaynak_bilgisi_guncel_mi(dosya, cikti)

    # Boyut farklı
    indir.kaynak_bilgisi_yaz(dosya, "https://ornek/products.csv.gz", cikti)
    dosya.write_bytes(b"baska veri")
    assert not indir.kaynak_bilgisi_guncel_mi(dosya, cikti)
