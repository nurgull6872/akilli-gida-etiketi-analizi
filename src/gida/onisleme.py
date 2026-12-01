"""Metin ön işleme. Eğitimde ve serviste aynı fonksiyon kullanılır.

İkisinde farklı temizlik yapılırsa model canlıda, eğitimde hiç görmediği biçimde
metinlerle karşılaşır ve sessizce kötüleşir.
"""

import re
import unicodedata

_BOSLUK = re.compile(r"\s+")


def normalize(metin) -> str:
    """Küçük harfe çevirir ve Open Food Facts'e özgü gürültüyü temizler.

    - NFKC: aynı karakterin farklı Unicode yazımlarını birleştirir.
    - 'İ' → 'i': Python'un lower() fonksiyonu 'İ'yi 'i' + birleşik nokta (U+0307)
      yapar; Türkçe büyük harfli etiketlerde ("İÇİNDEKİLER") tuhaf karakterler oluşur.
    - '_' → boşluk: Open Food Facts alerjenleri _süt_ biçiminde işaretliyor.
    """
    if not isinstance(metin, str):
        return ""
    metin = unicodedata.normalize("NFKC", metin).replace("İ", "i").lower().replace("_", " ")
    return _BOSLUK.sub(" ", metin).strip()
