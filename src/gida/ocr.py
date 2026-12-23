"""Etiket fotoğrafından içindekiler metni (OCR).

İki motor desteklenir; hangisi kuruluysa o kullanılır (`GIDA_OCR_MOTORU` ile seçilebilir):

- vision     macOS'un yerleşik metin tanıması (`pip install ocrmac`). Kurulum gerektirmez,
             Türkçe destekler. Yalnızca macOS'ta çalışır.
- tesseract  Tesseract (`pip install pytesseract` + sistemde `tesseract` ve Türkçe dil paketi).
             Linux ve Docker için.

Akış: görsel → ham metin (`metin_oku`) → içindekiler bölümü (`icindekiler_ayikla`) →
alerjen ve katkı çıkarımı. OCR hataları (ör. "maltodekstrin" → "maltodet") çıkarımı etkiler;
ne kadar etkilediği `gida.model.ocr_degerlendir` ile ölçülür.
"""

import io
import os
import re
import shutil
import sys
from pathlib import Path

DILLER_VISION = ["tr-TR", "en-US", "de-DE", "fr-FR"]
DILLER_TESSERACT = "tur+eng+deu+fra"

# İçindekiler bölümünün başlangıcı ve bittiği yerler (sadeleştirilmemiş metinde, harf duyarsız)
_BASLANGIC = re.compile(
    r"(?:[iİıI][çc][iİıI]ndek[iİıI]ler|ingredients?|zutaten|ingr[ée]dients)\s*[:;.\-]?\s*",
    re.IGNORECASE,
)
_TR_BASLANGIC = re.compile(r"[iİıI][çc][iİıI]ndek[iİıI]ler\s*[:;.\-]?\s*", re.IGNORECASE)
_BITIS = re.compile(
    r"(?:besin de[ğg]er|enerji ve besin|nutrition|n[äa]hrwert|valeurs nutritionnelles|"
    r"saklama ko[şs]ul|muhafaza|serin ve kuru|[üu]retici|imalat[çc][ıi]|[üu]retim yeri|"
    r"son t[üu]ketim|tavsiye edilen t[üu]ketim|t\.?e\.?t\.?t|net\s*(?:miktar|a[ğg][ıi]rl[ıi]k)|"
    r"parti no|best before|storage|produced by|manufactured)",
    re.IGNORECASE,
)


_HEDEF_BASLIK = "icindekiler"
_KELIME = re.compile(r"[^\W\d_]+")


def _uzaklik(a: str, b: str) -> int:
    """Levenshtein uzaklığı: birini ötekine çeviren en az harf ekleme, silme ya da değiştirme."""
    onceki = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        simdi = [i]
        for j, cb in enumerate(b, 1):
            simdi.append(min(onceki[j] + 1, simdi[j - 1] + 1, onceki[j - 1] + (ca != cb)))
        onceki = simdi
    return onceki[-1]


def _yakin_baslik(ham: str) -> re.Match | None:
    """OCR'ın bozduğu "İçindekiler" başlığı: "İçindekil r:", "Jondekiler." gibi.

    Bir kelime en fazla 3, arada boşluk kalmış iki parça en fazla 2 harf farkla "içindekiler"e
    benziyor ve hemen ardından iki nokta, nokta ya da noktalı virgül geliyorsa başlık sayılır.
    Noktalama şartı, cümle içinde geçen benzer kelimeleri ayıklar.
    """
    from gida.alerjen import sadelestir

    kelimeler = list(_KELIME.finditer(ham))
    for i, k in enumerate(kelimeler):
        for son in kelimeler[i : i + 2]:
            parca = ham[k.start() : son.end()]
            if son is not k and son.start() - k.end() > 2:
                break
            aday = re.sub(r"\s+", "", sadelestir(parca))
            sinir = 3 if son is k else 2  # iki parçada daha sıkı: "için değildir" benzemesin
            if not 7 <= len(aday) <= 13 or _uzaklik(aday, _HEDEF_BASLIK) > sinir:
                continue
            m = re.compile(r"\s*[:;.]\s*").match(ham, son.end())
            if m:
                return m
    return None


def _baslik_sonu(ham: str) -> int | None:
    """İçindekiler başlığının bittiği yer; başlık yoksa None. Türkçe başlık önceliklidir."""
    for desen in (_TR_BASLANGIC, _BASLANGIC):
        if m := desen.search(ham):
            return m.end()
    m = _yakin_baslik(ham)
    return m.end() if m else None


def _motor() -> str | None:
    istenen = os.environ.get("GIDA_OCR_MOTORU")
    adaylar = [istenen] if istenen else ["vision", "tesseract"]
    for motor in adaylar:
        if motor == "vision" and sys.platform == "darwin":
            try:
                import ocrmac  # noqa: F401
            except ImportError:
                continue
            return "vision"
        if motor == "tesseract" and shutil.which("tesseract"):
            try:
                import pytesseract  # noqa: F401
            except ImportError:
                continue
            return "tesseract"
    return None


def ocr_hazir() -> str | None:
    """Kullanılabilir OCR motorunun adı; yoksa None."""
    return _motor()


# Açılmadan önce boyutu denetlenir: küçük bir dosya çok büyük bir görsele açılabilir
# (sıkıştırma bombası). 50 megapiksel telefon fotoğraflarına yeter.
EN_FAZLA_PIKSEL = 50_000_000


def _gorsel(kaynak):
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:  # HEIC/HEIF (iPhone): pillow-heif kuruluysa açılır
        from pillow_heif import register_heif_opener

        register_heif_opener()
    except ImportError:
        pass
    try:
        gorsel = Image.open(kaynak if isinstance(kaynak, (str, Path)) else io.BytesIO(kaynak))
        if gorsel.width * gorsel.height > EN_FAZLA_PIKSEL:
            raise ValueError("Görsel çok büyük; daha küçük bir fotoğraf yükle.")
        gorsel = ImageOps.exif_transpose(gorsel)
        if gorsel.mode in ("RGBA", "LA", "PA") or "transparency" in gorsel.info:
            # Saydam PNG: saydam kısımlar siyah olmasın, beyaz zemine yerleştirilir
            gorsel = gorsel.convert("RGBA")
            zemin = Image.new("RGB", gorsel.size, "white")
            zemin.paste(gorsel, mask=gorsel.getchannel("A"))
            return zemin
        return gorsel.convert("RGB")
    except Image.DecompressionBombError as e:
        raise ValueError("Görsel çok büyük; daha küçük bir fotoğraf yükle.") from e
    except UnidentifiedImageError as e:
        if not isinstance(kaynak, (str, Path)) and kaynak[4:12] in (
            b"ftypheic",
            b"ftypheix",
            b"ftypmif1",
            b"ftyphevc",
        ):
            raise ValueError(
                "HEIC biçimindeki fotoğraf açılamadı. Telefonda JPEG olarak kaydet ya da ekran "
                "görüntüsü yükle."
            ) from e
        raise ValueError("Dosya bir görsel olarak açılamadı.") from e
    except OSError as e:
        raise ValueError("Dosya bir görsel olarak açılamadı.") from e


def _satirlari_birlestir(satirlar: list[str]) -> str:
    """Satır sonunda tireyle bölünmüş kelimeleri birleştirir: 'emül-' + 'gatör' → 'emülgatör'."""
    metin = ""
    for satir in (s.strip() for s in satirlar if s and s.strip()):
        if metin.endswith("-") and satir[:1].islower():
            metin = metin[:-1] + satir
        else:
            metin = f"{metin} {satir}" if metin else satir
    return re.sub(r"\s+", " ", metin).strip()


def metin_oku(kaynak, motor: str | None = None) -> str:
    """Görseldeki (dosya yolu ya da bayt) bütün metin, okuma sırasıyla tek satır."""
    motor = motor or _motor()
    if motor is None:
        raise RuntimeError("OCR motoru yok: macOS'ta `pip install ocrmac`, Linux'ta Tesseract.")
    gorsel = _gorsel(kaynak)
    if motor == "vision":
        from ocrmac import ocrmac

        sonuc = ocrmac.OCR(gorsel, language_preference=DILLER_VISION, unit="line").recognize()
        # Kutu (x, y, genişlik, yükseklik), y aşağıdan yukarı: yukarıdan aşağı, soldan sağa sırala
        sonuc.sort(key=lambda s: (-round(s[2][1] + s[2][3], 2), s[2][0]))
        return _satirlari_birlestir([s[0] for s in sonuc])
    import pytesseract

    return _satirlari_birlestir(
        pytesseract.image_to_string(gorsel, lang=DILLER_TESSERACT).splitlines()
    )


def icindekiler_bul(ham: str) -> tuple[str, str]:
    """Uygulamada kullanılan ayıklama: (içindekiler metni, nasıl bulundu).

    Başlık varsa ondan sonrası alınır ("baslik"). Başlık yoksa metnin tamamını içindekiler saymak
    yerine, veriden eğitilmiş model içindekiler listesine benzeyen parçaları seçer ("model"; bkz.
    gida.model.icindekiler_ayirici). Model hiçbir parçayı seçmezse metin boş döner: fotoğrafta
    içindekiler listesi yok demektir. Model dosyası yoksa eski davranış sürer ("tamami").
    """
    if not isinstance(ham, str) or not ham.strip():
        return "", "bos"
    if _baslik_sonu(ham) is not None:
        return icindekiler_ayikla(ham), "baslik"
    from gida.model.icindekiler_ayirici import ayikla, yukle

    model = yukle()
    if model is None:
        return icindekiler_ayikla(ham), "tamami"
    return ayikla(model, ham), "model"


def icindekiler_ayikla(ham: str, kirp: bool = False) -> str:
    """Ham OCR metninden içindekiler bölümü.

    "İçindekiler:" (ya da Ingredients / Zutaten / Ingrédients) başlığından sonra başlar; çok dilli
    etikette Türkçe başlık önceliklidir. Başlık bulunamazsa metnin tamamı döner: fotoğraf çoğu
    zaman yalnızca içindekiler kısmını gösterir.

    `kirp=True` ise metin bir sonraki bölümde (besin değerleri, saklama koşulları, üretici) ya da
    başka bir dilin başlığında kesilir. Varsayılan kesmemektir: etiketlerde içindekiler çoğu zaman
    besin tablosuyla yan yana durur ve OCR satırları karıştırır; erken kesmek alerjen ve katkıları
    kaçırır (100 üründe ölçüldü, bkz. reports/ocr/). Alerjen ve katkı kuralları fazladan metne
    dayanıklıdır.
    """
    if not isinstance(ham, str) or not ham.strip():
        return ""
    bas = _baslik_sonu(ham)
    metin = ham[bas:] if bas is not None else ham
    if kirp:
        for bit in (_BITIS.search(metin), _BASLANGIC.search(metin)):
            if bit and bit.start() > 5:
                metin = metin[: bit.start()]
        metin = re.sub(r"\s*\(?\b[A-Z]{2}\)?\s*$", "", metin)
    return metin.strip(" .:;-(")
