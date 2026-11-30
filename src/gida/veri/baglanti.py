"""Bellek ve iş parçacığı sınırları ayarlanmış DuckDB bağlantısı.

DuckDB varsayılan ayarlarla bilgisayarın belleğinin %80'ini ve bütün çekirdekleri
kullanmaya çalışır. 211 sütunluk ham CSV okunurken her iş parçacığı kendi tamponunu
tuttuğu için 16 GB'lık bir bilgisayarda bellek yetmedi (OutOfMemoryException).
Sınırla birlikte DuckDB, belleğe sığmayan ara sonuçları geçici klasöre yazar.

Daha güçlü bir makinede sınırlar ortam değişkenleriyle yükseltilebilir:
    GIDA_DUCKDB_BELLEK=12GB  GIDA_DUCKDB_IS_PARCACIGI=8
"""

import os

import duckdb

from gida.ayarlar import yollar


def baglanti() -> duckdb.DuckDBPyConnection:
    gecici = yollar().kok / "ara" / "duckdb_gecici"
    gecici.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(
        config={
            "memory_limit": os.environ.get("GIDA_DUCKDB_BELLEK", "6GB"),
            "threads": int(os.environ.get("GIDA_DUCKDB_IS_PARCACIGI", "4")),
            "preserve_insertion_order": False,  # sıra gereken yerde sorgu ORDER BY kullanıyor
            "temp_directory": gecici.as_posix(),
        }
    )
