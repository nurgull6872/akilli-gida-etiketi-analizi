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
        r"seitan",
        r"ekmek kirinti",
        r"breadcrumb",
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
        r"\w*eiklar",
        r"huhnereiweiss",  # tek başına "Eiweiß" protein demek (besin tablosu), yumurta değil
        r"vollei",
        r"huhnerei",
        r"mayonez",
        r"mayonnaise",
        r"(?<!sut )(?<!milk )(?<!whey )albumin",
        r"lizozim",
        r"lysozym",
    ],
    "fish": [
        r"balik",
        r"balig",  # "ton balığı": ğ sadeleşince "balig" olur
        r"alabalik",
        r"alabalig",
        r"morina",
        r"ancuez",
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
        r"makadamya",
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
        r"sulfur ?dioksit",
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
# Glutensiz olarak belirtilmiş tahıllar (AB 828/2014: glutensiz yulaf ve glutensiz buğday
# nişastası çölyak hastalarının çoğu için uygundur): gluten sayılmaz, açıklamada ayrıca söylenir
_GLUTENSIZ_TAHIL_KALIPLARI = [
    r"(?:glutensiz|gluten ?free|glutenfrei|sans gluten) (?:\w+ )?(?:yulaf|oats?|hafer|avoine|bugday nisasta|wheat starch|weizenstarke)\w*",
    r"(?:yulaf|oats?|hafer|bugday nisasta|wheat starch|weizenstarke)\w* \(?(?:glutensiz|gluten ?free|glutenfrei)\)?",
]
_GLUTENSIZ_TAHIL = re.compile(r"\b(?:" + "|".join(_GLUTENSIZ_TAHIL_KALIPLARI) + r")")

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
    r"soya(?:rak|cak)\w*",
    # Sülfitli karamel renklendiricisi (E150b, E150d): kalıntı sülfit sınırın altında, alerjen
    # bildirimi gerektirmez
    r"(?:amonyum |ammonia |caustic )?sul(?:ph|f)it\w* karamel\w*",
    r"sul(?:ph|f)ite? (?:ammonia )?caramel\w*",
    r"caramel\w* (?:au )?sulfite\w*",
    r"(?:ammonium)?sulfit ?zuckerkul\w*",  # "soymak" fiili: "kılıfını soyarak tüketiniz"
    r"un islem maddesi",  # "un işlem maddesi" katkı maddesi sınıfıdır, unla ilgisi yok
    # Adresler: üretici bilgisindeki yer adları ("Balıkesir", "Maltepe", "Cevizli Mahallesi")
    r"balikesir\w*",
    r"maltepe\w*",
    r"\w+ (?:mahallesi|mah|caddesi|cad|sokak|sokagi|sok|bulvari|osb)\b",
    *_GLUTENSIZ_TAHIL_KALIPLARI,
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
    r"|\bkann\b(?=.*\benthalt)"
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
# "fındık aroması", "almond flavour": aroma vericinin kaynağı alerjen olabilir ama alerjenin
# kendisi olmayabilir; "içerebilir" sayılır
_AROMA = re.compile(r"\s*(?:aroma|flavou?r|arome|aroma\w*)")
# Cinsi belirtilmemiş un: Türkiye'de çoğu zaman buğday unudur ama kesin değildir
_BELIRSIZ_UN = re.compile(r"(?:^|[,;:(\[]\s*)(?:un|flour|farine|mehl)\b(?! \()")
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


# Yalnızca alerjen adlarından oluşan bir öğede alerjen adı dışında geçebilecek bağlaçlar ve
# dolgu kelimeleri ("fındık ve yer fıstığı", "süt ürünleri", "bu ürün fındık")
_DOLGU = frozenset(
    [
        "ve",
        "veya",
        "ile",
        "ya",
        "da",
        "and",
        "or",
        "et",
        "ou",
        "und",
        "oder",
        "bu",
        "urun",
        "urunu",
        "urunleri",
        "urunlerini",
        "products",
        "product",
        "this",
        "of",
        "de",
        "des",
        "du",
        "la",
        "le",
        "les",
        "eser",
        "miktarda",
        "iz",
        "traces",
    ]
)


def _yalniz_alerjen(oge: str) -> bool:
    """Virgüller arasındaki öğe yalnızca alerjen adlarından mı oluşuyor? ("fındık ve susam")"""
    bos = list(oge)
    bulundu = False
    for _, bas, son in _eslesmeler(oge):
        bulundu = True
        bos[bas:son] = " " * (son - bas)
    kalan = re.findall(r"[a-z]+", "".join(bos))
    return bulundu and all(k in _DOLGU for k in kalan)


def _oge_sinirlari(metin: str) -> list[int]:
    """Öğe sınırları: virgüller ile açılıp kapanmamış "(" ve "[" ("... [Fındık, badem içerebilir")."""
    sinirlar, acik = [], []
    for i, c in enumerate(metin):
        if c == ",":
            sinirlar.append(i)
        elif c in "([":
            acik.append(i)
        elif c in ")]" and acik:
            acik.pop()
    return sorted(sinirlar + acik)


def _geri_uzat(cumle: str, konum: int) -> int:
    """Çapraz bulaşma ifadesinin geriye doğru başladığı yer.

    İfadenin bulunduğu öğenin (virgüller arası) başından başlar ve öncesindeki öğeler yalnızca
    alerjen adlarından oluştuğu sürece geriye uzar: "Şeker, buğday unu, süt tozu, fındık ve yer
    fıstığı içerebilir" cümlesinde yalnızca "fındık ve yer fıstığı" çapraz bulaşmadır; "süt
    tozu" bir içerik öğesi olduğu için orada durulur. "Fındık, badem ve susam içerebilir"
    cümlesinin ise tamamı uyarıdır. Etiketlerde ve OCR metinlerinde nokta sık eksik olduğu için
    cümlenin tamamını uyarı saymak içindekiler listesini de "içerebilir"e düşürüyordu.

    OCR'ın bozduğu tek bir öğe ("susam, balık, yer istakla, sülfit içerebilir"), öncesinde yine
    alerjen öğesi varsa atlanır.
    """
    sinirlar = _oge_sinirlari(cumle[:konum])
    bas = sinirlar[-1] + 1 if sinirlar else 0
    # Öğenin kendi başlangıç sözcüğü varsa ("..., yumurta, bu ürün eser miktarda susam
    # içerebilir") uyarı orada başlar: öncesindeki öğeler içeriktir
    if isaret := _IZ_BASLANGIC.search(cumle, bas, konum):
        return isaret.start()
    onceki = [-1, *sinirlar][:-1]
    ogeler = [cumle[o + 1 : s] for o, s in zip(onceki, sinirlar, strict=True)]
    alerjen = [_yalniz_alerjen(o) for o in ogeler]
    i = len(ogeler) - 1
    while i >= 0:
        if alerjen[i]:
            bas = onceki[i] + 1
            i -= 1
            continue
        # OCR'ın bozduğu en çok iki kısa öğe ("yer istakla, sültif"), ancak öncesinde en az üç
        # alerjen öğesi art arda geliyorsa atlanır: tek tek alerjen adlarından oluşan uzun bir
        # liste içindekiler değil uyarıdır. "Buğday unu, şeker, tuz, fındık içerebilir"de
        # öncesinde tek alerjen öğesi olduğu için atlanmaz.
        atla = 0
        while (
            atla < 2
            and i - atla >= 0
            and not alerjen[i - atla]
            and len(ogeler[i - atla].split()) <= 2
        ):
            atla += 1
        j = i - atla
        if atla and j >= 2 and all(alerjen[j - 2 : j + 1]):
            i = j
            continue
        break
    return bas


def _iz_araliklari(cumle: str) -> list[tuple[int, int]]:
    """Cümlenin çapraz bulaşma uyarısı olan kısımları (başlangıç, bitiş)."""
    araliklar = []
    tum = _IZ_TUM_CUMLE.search(cumle)
    if tum:
        # "aynı hatta üretilmiştir": alerjenler ifadeden ÖNCE yazılır; sonrası da uyarıdır
        araliklar.append((_geri_uzat(cumle, tum.start()), len(cumle)))
    bas = _IZ_BASLANGIC.search(cumle)
    if bas:
        araliklar.append((bas.start(), len(cumle)))
    for son in _IZ_SON.finditer(cumle):
        # "... içerir, fındık ve susam içerebilir": aralık son "içerir" ya da ":" sonrasından
        # başlar; virgüllü öğeler boyunca ancak yalnızca alerjen adlarından oluşuyorsa geriye
        # uzar (bkz. _geri_uzat) ve en fazla _IZ_EN_FAZLA karakter geriye gider.
        once = cumle[: son.start()]
        sinirlar = [m.end() for m in _ICERIR.finditer(once)] + [once.rfind(":") + 1, 0]
        bas = max(*sinirlar, son.start() - _IZ_EN_FAZLA, _geri_uzat(cumle, son.start()))
        araliklar.append((bas, son.end()))
    return araliklar


def _eslesmeler(metin: str):
    for alerjen, kalip in _DERLENMIS.items():
        for m in kalip.finditer(metin):
            kelime = m.group(0) + _KELIME_SONU.match(metin, m.end()).group(0)
            if _OLUMSUZ_EK.search(kelime):  # glutensiz, sütsüz, yumurtasız
                continue
            yield alerjen, m.start(), m.start() + len(kelime.rstrip())


def glutensiz_tahil(metin) -> bool:
    """ "Glutensiz yulaf", "buğday nişastası (glutensiz)" gibi glutensiz belirtilmiş tahıl var mı?"""
    return isinstance(metin, str) and bool(_GLUTENSIZ_TAHIL.search(sadelestir(metin)))


def belirsiz_un(metin) -> bool:
    """Metinde cinsi yazılmamış "un" geçiyor mu? ("un, su, maya"; "buğday unu" değil)

    Gluten olarak sayılmaz (pirinç ya da mısır unu da olabilir) ama kullanıcıya söylenmelidir.
    """
    if not isinstance(metin, str):
        return False
    return bool(_BELIRSIZ_UN.search(sadelestir(metin)))


def iz_uyarisi_var(metin) -> bool:
    """Metinde çapraz bulaşma uyarısı ("içerebilir", "may contain", ...) geçiyor mu?"""
    if not isinstance(metin, str):
        return False
    metin = sadelestir(metin)
    return any(k.search(metin) for k in (_IZ_BASLANGIC, _IZ_SON, _IZ_TUM_CUMLE))


def cekince_araliklari(sade: str) -> list[tuple[int, int]]:
    """Sadeleştirilmiş metinde çapraz bulaşma uyarısı olan kısımlar (başlangıç, bitiş).

    Katkı çıkarımı da kullanır: "kükürt dioksit içerebilir" katkı maddesi değil uyarıdır.
    """
    araliklar, bas = [], 0
    for cumle_sonu in [m.start() for m in _CUMLE.finditer(sade)] + [len(sade)]:
        araliklar += [(bas + a, bas + b) for a, b in _iz_araliklari(sade[bas:cumle_sonu])]
        bas = cumle_sonu
    return araliklar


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
            if _AROMA.match(cumle, e_son):
                tur = "icerebilir"
            ifade = ozgun[konum[bas + e_bas] : konum[bas + e_son - 1] + 1]
            bulgular.setdefault((alerjen, tur), Bulgu(alerjen, tur, ifade))
        bas = cumle_sonu + 1

    icerir = sorted({a for a, t in bulgular if t == "icerir"})
    # Aynı alerjen hem içerikte hem uyarıda geçebilir ("Antep fıstığı içerir; eser miktarda
    # fındık içerebilir": ikisi de sert kabuklu meyve). İkisi de gösterilir.
    icerebilir = sorted({a for a, t in bulgular if t == "icerebilir"})
    sirali = tuple(sorted(bulgular.values(), key=lambda b: (b.tur != "icerir", b.alerjen)))
    return Sonuc(tuple(icerir), tuple(icerebilir), sirali)
