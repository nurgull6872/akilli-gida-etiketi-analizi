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
