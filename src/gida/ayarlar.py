"""Projenin bütün sabitleri ve dosya yolları tek yerde.

Büyük veri dosyalarının yeri `GIDA_VERI_DIZINI` ortam değişkeniyle değiştirilebilir.
Tanımlı değilse depodaki `data/` klasörü kullanılır. Böylece aynı kod
bilgisayarda, Docker'da ya da kiralık bir GPU makinesinde değişmeden çalışır.
"""

import os
from dataclasses import dataclass
from pathlib import Path


def _proje_koku() -> Path:
    """Deponun kök klasörü (reports/ ve data/kaynak.json burada).

    Paket `pip install -e` ile kurulduysa kaynak koddan bulunur. Normal kurulumda kod
    site-packages içinde olur; o zaman `GIDA_PROJE_KOKU` ortam değişkeni ya da çalışma
    klasörü kullanılır.
    """
    if "GIDA_PROJE_KOKU" in os.environ:
        return Path(os.environ["GIDA_PROJE_KOKU"]).resolve()
    aday = Path(__file__).resolve().parents[2]
    return aday if (aday / "pyproject.toml").exists() else Path.cwd()


PROJE_KOKU = _proje_koku()

# Git'te duran küçük dosyalar: her zaman depodaki yerlerinde
RAPORLAR = PROJE_KOKU / "reports"
KAYNAK_BILGISI = PROJE_KOKU / "data" / "kaynak.json"  # indirilen dökümün tarihi ve özeti
DIL_DOGRULAMA = PROJE_KOKU / "data" / "dil_dogrulama_etiketli.csv"  # elle etiketlenmiş 60 örnek

CSV_URL = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"

SEED = 42  # tekrar üretilebilirlik için sabit tohum
AB_ULKELER = ["france", "germany", "spain", "italy", "belgium", "netherlands"]


@dataclass(frozen=True)
class Yollar:
    """Büyük veri dosyaları. Git'e girmez, betiklerle yeniden üretilir."""

    kok: Path

    @property
    def ham_csv(self) -> Path:
        return self.kok / "ham" / "products.csv.gz"

    @property
    def slim(self) -> Path:
        return self.kok / "ara" / "off_slim.parquet"

    @property
    def dataset(self) -> Path:
        return self.kok / "islenmis" / "dataset.parquet"

    @property
    def dataset_dil(self) -> Path:
        return self.kok / "islenmis" / "dataset_dil.parquet"

    @property
    def split(self) -> Path:
        return self.kok / "islenmis" / "split.csv"


def yollar() -> Yollar:
    return Yollar(Path(os.environ.get("GIDA_VERI_DIZINI", PROJE_KOKU / "data")))
