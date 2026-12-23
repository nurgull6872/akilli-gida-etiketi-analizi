"""İçindekiler metninden alerjen çıkarımı (sözlük ve kural tabanlı).

Neden kural tabanlı? Open Food Facts'te alerjen etiketi, içindekiler metni olan Türkiye
ürünlerinin yalnızca %2-3'ünde dolu (bkz. 04 not defteri). Bir modeli eğitecek kadar
etiket yok. Yasal olarak bildirilmesi zorunlu 14 alerjen (Türk Gıda Kodeksi Etiketleme
Yönetmeliği Ek-1, AB 1169/2011 Ek-II ile aynı) sınırlı bir sözlükle ifade edilebiliyor.

İki tür sonuç döner:
    icerir       Ürünün içinde var ("süt tozu", "Alerjen uyarısı: gluten içerir").
    icerebilir   Çapraz bulaşma uyarısı ("eser miktarda fındık içerebilir",
                 "aynı tesiste üretilmiştir", "may contain traces of nuts").

Desteklenen diller: Türkçe, İngilizce, Fransızca, Almanca (Türkiye ürünlerinin ve
ihracat etiketlerinin büyük kısmı). Alerjen adları Open Food Facts ile aynı
(`milk`, `gluten`, ...); karşılaştırma ve değerlendirme bu sayede doğrudan yapılır.

Bilinen sınırlamalar:
- Tek başına "fıstık" belirsiz (yer fıstığı mı, antep fıstığı mı?); sayılmaz.
- Tek başına "un", "krema", "makarna" sayılmaz: buğday unu da olabilir, pirinç unu da.
- Yazım hataları ve OCR bozulmaları yakalanmaz.
- Bu dört dil dışındaki metinler (ör. Hırvatça, Bulgarca) yakalanmaz.
"""

import re
import unicodedata
from dataclasses import dataclass

ALERJENLER = {
    "gluten": "Gluten içeren tahıllar",
    "crustaceans": "Kabuklular",
    "eggs": "Yumurta",
    "fish": "Balık",
    "peanuts": "Yer fıstığı",
    "soybeans": "Soya",
    "milk": "Süt",
    "nuts": "Sert kabuklu meyveler",
    "celery": "Kereviz",
    "mustard": "Hardal",
    "sesame-seeds": "Susam",
    "sulphur-dioxide-and-sulphites": "Kükürt dioksit ve sülfitler",
    "lupin": "Acı bakla (lupin)",
    "molluscs": "Yumuşakçalar",
}

# Kalıplar sadeleştirilmiş metne uygulanır: küçük harf, Türkçe karakterler ve aksanlar
# ASCII'ye çevrilmiş (fındık → findik, céleri → celeri, glüten → gluten).
# Her kalıp bir kelime başında aranır ve kelimenin geri kalanını (ekleri) da kapsar.
# Almanca birleşik kelimeler için bazı kalıplar `\w*` ile başlar (Vollmilchpulver, Haselnuss).
_SOZLUK = {
    "gluten": [
        r"gluten",
        r"bugday",
        r"arpa(?!cik)",
        r"cavdar",
        r"yulaf",
        r"siyez",
        r"irmik",
        r"bulgur",
        r"kuskus",
        r"galeta",
        r"malt(?!o?dek|odex|ito|ose|oz)",
        r"wheat",
        r"barley",
        r"rye\b",
        r"oats?\b",
        r"oatmeal",
        r"spelt",
        r"kamut",
        r"semolina",
        r"ble\b",
        r"orge",
        r"seigle",
        r"avoine",
        r"epeautre",
        r"semoule",
        r"\w*weizen",
        r"\w*gerste",
        r"\w*roggen",
        r"\w*hafer",
        r"\w*dinkel",
        r"gries",
    ],
    "crustaceans": [
        r"karides",
        r"yengec",
        r"istakoz",
        r"kerevit",
        r"crustace",
        r"shrimp",
        r"prawn",
        r"crab",
        r"lobster",
        r"crevette",
        r"homard",
        r"langouste",
        r"krebs",
        r"garnele",
        r"hummer",
    ],
    "eggs": [
        r"yumurta",
        r"eggs?\b",
        r"egg yolk",
        r"oeufs?\b",
        r"ei\b",
        r"eier",
        r"eigelb",
        r"eiweiss",
        r"vollei",
        r"huhnerei",
    ],
    "fish": [
        r"balik",
        r"alabalik",
        r"hamsi",
        r"somon",
        r"sardalya",
        r"uskumru",
        r"levrek",
        r"cipura",
        r"orkinos",
        r"palamut",
        r"lakerda",
        r"torik",
        r"lufer",
        r"mezgit",
        r"istavrit",
        r"kefal",
        r"fish",
        r"anchov",
        r"tuna",
        r"salmon",
        r"sardine",
        r"mackerel",
        r"\bcod\b",
        r"poisson",
        r"thon\b",
        r"saumon",
        r"anchois",
        r"maquereau",
        r"fisch",
        r"lachs",
        r"thunfisch",
        r"sardelle",
        r"makrele",
    ],
    "peanuts": [
        r"yer ?fistig",
        r"yer ?fistik",
        r"fistik ezmesi",
        r"peanut",
        r"groundnut",
        r"arachide",
        r"cacahuete",
        r"erdnuss",
    ],
    "soybeans": [
        r"soya",
        r"soy\b",
        r"soybean",
        r"soja",
        r"edamame",
        r"tofu",
    ],
    "milk": [
        r"sut",
        r"inek sutu",
        r"laktoz",
        r"peynir",
        r"peyniralti",
        r"yogurt",
        r"tereyag",
        r"kaymak",
        r"kefir",
        r"ayran",
        r"lor\b",
        r"labne",
        r"kazein",
        r"kasein",
        r"milk",
        r"whey",
        r"lactose",
        r"casein",
        r"cheese",
        r"yogh?urt",
        r"lait",
        r"lactoserum",
        r"fromage",
        r"beurre",
        r"creme fraiche",
        r"\w*milch",
        r"\w*molke",
        r"\w*kase\b",
        r"\w*sahne",
        r"\w*rahm",
        r"\w*butter",
        r"joghurt",
        r"quark",
    ],
    "nuts": [
        r"badem",
        r"findik",
        r"ceviz",
        r"kaju",
        r"antep ?fistig",
        r"antep ?fistik",
        r"sam fistig",
        r"pikan",
        r"pekan",
        r"makademya",
        r"sert kabuklu",
        r"almond",
        r"hazelnut",
        r"walnut",
        r"cashew",
        r"pecan",
        r"pistachio",
        r"brazil nut",
        r"macadamia",
        r"tree nut",
        r"nuts?\b",
        r"fruits? a coque",
        r"amande",
        r"noisette",
        r"noix",
        r"pistache",
        r"cajou",
        r"\w*mandel",
        r"\w*(?<!erd)nuss",
        r"pistazie",
        r"schalenfr",
    ],
    "celery": [r"kereviz", r"celery", r"celeri", r"sellerie"],
    "mustard": [r"hardal", r"mustard", r"moutarde", r"senf"],
    "sesame-seeds": [r"susam", r"tahin", r"sesame", r"sesam"],
    "sulphur-dioxide-and-sulphites": [
        r"\w*sul(?:ph|f)it",
        r"kukurt ?dioksit",
        r"sul(?:ph|f)ur dioxide",
        r"anhydride sulfureux",
        r"schwefeldioxid",
        r"e ?22[0-8]\b",
    ],
    "lupin": [r"aci bakla", r"lupin"],
    "molluscs": [
        r"midye",
        r"istiridye",
        r"kalamar",
        r"ahtapot",
        r"salyangoz",
        r"mollus",
        r"mussel",
        r"oyster",
        r"squid",
        r"octopus",
        r"\bclams?\b",
        r"calamar",
        r"moules?\b",
        r"huitre",
        r"weichtier",
        r"muschel",
        r"tintenfisch",
    ],
}

# Eşleşmeden ÖNCE metinden çıkarılan ifadeler: alerjen gibi görünen ama olmayanlar.
_DISLANAN = [
    r"hindistan ?cevizi\w*",
    r"muskat ?cevizi\w*",
    r"cam fistig\w*",
    r"coconut\w*",
    r"nutmeg",
    r"noix de (?:coco|muscade)",
    r"kokos\w*",
    r"muskatnuss",
    r"kakao ?yag\w*",
    r"cocoa butter",
    r"cacao butter",
    r"beurre de (?:cacao|karite)",
    r"kakaobutter",
    r"shea butter",
    r"bitkisel krema\w*",
    r"sut asidi",
    r"laktik asit",
    r"lactic acid",
    r"acide lactique",
    r"milchsaure",
    r"soya(?:rak|cak)\w*",  # "soymak" fiili: "kılıfını soyarak tüketiniz"
    r"un islem maddesi",  # "un işlem maddesi" katkı maddesi sınıfıdır, unla ilgisi yok
    # Adresler: üretici bilgisindeki yer adları ("Balıkesir", "Maltepe", "Cevizli Mahallesi")
    r"balikesir\w*",
    r"maltepe\w*",
    r"\w+ (?:mahallesi|mah|caddesi|cad|sokak|sokagi|sok|bulvari|osb)\b",
    # Olumsuzlar: "glutensiz", "gluten free", "sans gluten", "X içermez"
    r"\w+[ -]?(?:free|frei)\b",
    r"sans \w+",
    r"\w+(?: ve \w+)? icermez\w*",
]

# Bitki "sütleri" ve "yağları": süt değil, ama bitkinin kendisi alerjen olabilir
# ("badem sütü" → badem, "peanut butter" → peanut)
_BITKI_SUTU = re.compile(
    r"\b(hindistan ?cevizi|badem|soya|yulaf|pirinc|coconut|almond|oat|rice|soy"
    r"|peanut|hazelnut|cashew|pistachio|nut|sesame|seed)"
    r" ?(?:sutu|sut|milk|drink|icecegi|butter)\b"
)

# Çapraz bulaşma (iz miktar) ifadeleri
_IZ_BASLANGIC = re.compile(
    r"eser miktar|iz miktar|may contain|traces?\b|peut contenir|kann \w*\s*\w*\s*spuren|spuren"
)
# Bu ifadeler geçen cümlenin tamamı çapraz bulaşma uyarısıdır; alerjenler ifadeden ÖNCE de
# yazılabilir ("Süt ürünü içeren ürünlerle aynı hatta üretilmektedir")
_IZ_TUM_CUMLE = re.compile(
    r"ayni (?:hat|tesis|fabrika|uretim|ortam)|tesis\w*[dt]e\b|uretim hatt|hattinda|hatlarinda"
    r"|fabrikada|same (?:line|facility|factory|premises)|meme (?:atelier|usine|ligne)"
    r"|im selben betrieb|in einem betrieb"
)
_IZ_SON = re.compile(r"icerebilir|bulunabilir|bulundurabilir|olabilir")
_IZ_EN_FAZLA = 100
_ICERIR = re.compile(r"icerir|contains?\b|contient|enthalt")
_CUMLE = re.compile(r"(?<!\d)\.(?!\d)|[;\n!]|(?<=\w)\.(?=\s)")

_KELIME_SONU = re.compile(r"\w*")
_OLUMSUZ_EK = re.compile(r"(?:siz|suz)(?:dir|dur|lik|luk)?$")

_DERLENMIS = {
    alerjen: re.compile(r"\b(?:" + "|".join(kaliplar) + r")")
    for alerjen, kaliplar in _SOZLUK.items()
}
_DISLANAN_RE = re.compile(r"\b(?:" + "|".join(_DISLANAN) + r")")

_ASCII = str.maketrans({"ı": "i", "œ": "oe", "æ": "ae", "ß": "ss", "ø": "o", "_": " ", "-": " "})


def _karakter_sadelestir(c: str) -> str:
    c = unicodedata.normalize("NFKC", c)
    c = "i" if c == "İ" else c.lower().translate(_ASCII)
    return "".join(k for k in unicodedata.normalize("NFKD", c) if not unicodedata.combining(k))


def _sadelestir_eslemeli(metin: str) -> tuple[str, list[int]]:
    """Sadeleştirilmiş metin ve her karakterinin özgün metindeki konumu.

    Eşleşmeler sadeleştirilmiş metinde bulunur, ama kullanıcıya gerekçe olarak özgün
    yazım gösterilir ("bugday" değil "Buğday"); konum eşlemesi bunun için.
    """
    cikti: list[str] = []
    konum: list[int] = []
    for i, c in enumerate(metin):
        for k in _karakter_sadelestir(c):
            if k.isspace():
                if cikti and cikti[-1] == " ":  # art arda boşluklar teke iner
                    continue
                k = " "
            cikti.append(k)
            konum.append(i)
    return "".join(cikti), konum


def sadelestir(metin: str) -> str:
    """Küçük harf, Türkçe karakterler ve aksanlar ASCII'ye: 'FINDIK' → 'findik'.

    Alt çizgi ve tire boşluğa çevrilir: Open Food Facts alerjenleri _süt_ diye işaretliyor,
    etiketlerde "yer-fıstığı" gibi yazımlar da var.
    """
    return _sadelestir_eslemeli(metin)[0]


@dataclass(frozen=True)
class Bulgu:
    alerjen: str  # Open Food Facts adı (milk, gluten, ...)
    tur: str  # "icerir" ya da "icerebilir"
    ifade: str  # metinde eşleşen kelime: kullanıcıya gerekçe olarak gösterilebilir


@dataclass(frozen=True)
class Sonuc:
    icerir: tuple[str, ...]
    icerebilir: tuple[str, ...]
    bulgular: tuple[Bulgu, ...]


def _iz_araliklari(cumle: str) -> list[tuple[int, int]]:
    """Cümlenin çapraz bulaşma uyarısı olan kısımları (başlangıç, bitiş)."""
    if _IZ_TUM_CUMLE.search(cumle):
        return [(0, len(cumle))]
    araliklar = []
    bas = _IZ_BASLANGIC.search(cumle)
    if bas:
        araliklar.append((bas.start(), len(cumle)))
    for son in _IZ_SON.finditer(cumle):
        # "... içerir, fındık ve susam içerebilir": aralık son "içerir" ya da ":" sonrasından
        # başlar. Nokta konmamış uzun metinlerde içindekiler listesinin tamamı "içerebilir"
        # sayılmasın diye en fazla _IZ_EN_FAZLA karakter geriye gidilir.
        once = cumle[: son.start()]
        sinirlar = [m.end() for m in _ICERIR.finditer(once)] + [once.rfind(":") + 1, 0]
        bas = max(*sinirlar, son.start() - _IZ_EN_FAZLA)
        araliklar.append((bas, son.end()))
    return araliklar


def _eslesmeler(metin: str):
    for alerjen, kalip in _DERLENMIS.items():
        for m in kalip.finditer(metin):
            kelime = m.group(0) + _KELIME_SONU.match(metin, m.end()).group(0)
            if _OLUMSUZ_EK.search(kelime):  # glutensiz, sütsüz, yumurtasız
                continue
            yield alerjen, m.start(), m.start() + len(kelime.rstrip())


def iz_uyarisi_var(metin) -> bool:
    """Metinde çapraz bulaşma uyarısı ("içerebilir", "may contain", ...) geçiyor mu?"""
    if not isinstance(metin, str):
        return False
    metin = sadelestir(metin)
    return any(k.search(metin) for k in (_IZ_BASLANGIC, _IZ_SON, _IZ_TUM_CUMLE))


def alerjenleri_bul(metin) -> Sonuc:
    """İçindekiler metnindeki alerjenleri bulur. Boş metin için boş sonuç."""
    if not isinstance(metin, str) or not metin.strip():
        return Sonuc((), (), ())
    ozgun = metin
    metin, konum = _sadelestir_eslemeli(metin)
    # İki değiştirme de metnin uzunluğunu korur: konum eşlemesi bozulmasın
    metin = _BITKI_SUTU.sub(lambda m: m.group(1).ljust(len(m.group(0))), metin)
    metin = _DISLANAN_RE.sub(lambda m: " " * len(m.group(0)), metin)

    bulgular: dict[tuple[str, str], Bulgu] = {}
    bas = 0
    for cumle_sonu in [m.start() for m in _CUMLE.finditer(metin)] + [len(metin)]:
        cumle = metin[bas:cumle_sonu]
        iz = _iz_araliklari(cumle)
        for alerjen, e_bas, e_son in _eslesmeler(cumle):
            tur = "icerebilir" if any(a <= e_bas < b for a, b in iz) else "icerir"
            ifade = ozgun[konum[bas + e_bas] : konum[bas + e_son - 1] + 1]
            bulgular.setdefault((alerjen, tur), Bulgu(alerjen, tur, ifade))
        bas = cumle_sonu + 1

    icerir = sorted({a for a, t in bulgular if t == "icerir"})
    # Aynı alerjen hem içerikte hem uyarıda geçebilir ("Antep fıstığı içerir; eser miktarda
    # fındık içerebilir": ikisi de sert kabuklu meyve). İkisi de gösterilir.
    icerebilir = sorted({a for a, t in bulgular if t == "icerebilir"})
    sirali = tuple(sorted(bulgular.values(), key=lambda b: (b.tur != "icerir", b.alerjen)))
    return Sonuc(tuple(icerir), tuple(icerebilir), sirali)
