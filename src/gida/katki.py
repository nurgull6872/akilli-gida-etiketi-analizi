"""İçindekiler metninden katkı maddesi (E-kodu) çıkarımı.

İki kaynak birlikte kullanılır:
- E-kodları: "E330", "E 322", "e-471", "E322(i)", "E 500 ii".
- Adlar: Open Food Facts katkı maddesi taksonomisindeki Türkçe, İngilizce, Fransızca ve
  Almanca adlar ve eş anlamlılar (`data/katki_sozlugu.json`, bkz. gida.veri.katki_sozlugu)
  ile bu dosyadaki Türkçe ek sözlük (`TR_EK`). Taksonomide Türkçe ad yalnızca ~200
  katkı maddesinde var ve Türk etiketlerindeki yaygın yazımların çoğu ("ayçiçek
  lesitini", "sodyum hidrojen karbonat") eksik.

Katkı maddeleri ana E-numarasına indirgenir: E322i → E322, E500ii → E500, E450i → E450.
Etiketlerde alt türler çoğu zaman belirtilmez; Open Food Facts ile karşılaştırma da bu
düzeyde yapılır. Harfli kodlar ayrı kalır: E150a ile E150d farklı katkı maddeleridir.

Bilinen sınırlamalar:
- Tek başına "karamel" ve "lesitin kaynağı" gibi belirsiz ifadeler sayılmaz.
- Doğal içerikler ile aynı adı taşıyan katkı maddeleri (pektin, gliserol) metinde
  geçtiğinde katkı maddesi sayılır; Open Food Facts de böyle yapıyor.
"""

import json
import re
from dataclasses import dataclass
from functools import cache

from gida.alerjen import _sadelestir_eslemeli, cekince_araliklari
from gida.ayarlar import PROJE_KOKU

SOZLUK = PROJE_KOKU / "data" / "katki_sozlugu.json"

# Türk etiketlerinde sık geçen yazımlar: ana E-kodu → adlar (ilki gösterilecek Türkçe ad).
# Liste, Türkiye ürünlerindeki içindekiler metinlerinde en sık geçen katkı maddesi
# ifadelerinden derlendi (bkz. 06 not defteri).
TR_EK = {
    "e100": ["kurkumin"],
    "e101": ["riboflavin"],
    "e102": ["tartrazin"],
    "e104": ["kinolin sarısı"],
    "e110": ["gün batımı sarısı", "sunset yellow"],
    "e120": ["karmin", "koşinil"],
    "e122": ["azorubin", "karmoisin"],
    "e124": ["ponso 4r", "kırmızı ponso"],
    "e129": ["allura kırmızısı"],
    "e131": ["patent mavisi"],
    "e132": ["indigotin", "indigo karmin"],
    "e133": ["parlak mavi", "briliant mavi", "brilliant mavi"],
    "e140": ["klorofil", "klorofiller"],
    "e141": ["bakır klorofil", "klorofillerin bakır kompleksleri", "bakırlı klorofil"],
    "e150a": ["sade karamel"],
    "e150b": ["kostik sülfit karamel"],
    "e150c": ["amonyak karamel", "amonyaklı karamel"],
    "e150d": ["amonyum sülfit karamel", "sülfit amonyak karamel", "amonyak sülfit karamel"],
    "e153": ["bitkisel karbon"],
    "e160a": ["beta karoten", "karotenler", "karoten", "bitki karotenleri"],
    "e160b": ["annatto", "biksin", "norbiksin"],
    "e160c": ["paprika ekstraktı", "paprika oleoresin", "kapsantin", "kapsorubin"],
    "e160d": ["likopen"],
    "e161b": ["lutein"],
    "e162": ["pancar kökü kırmızısı", "pancar kırmızısı", "betanin"],
    "e163": ["antosiyaninler", "antosiyanin"],
    "e170": ["kalsiyum karbonat"],
    "e171": ["titanyum dioksit"],
    "e172": ["demir oksitler", "demir oksit"],
    "e200": ["sorbik asit"],
    "e202": ["potasyum sorbat"],
    "e210": ["benzoik asit"],
    "e211": ["sodyum benzoat"],
    "e220": ["kükürt dioksit", "kükürtdioksit"],
    "e223": ["sodyum metabisülfit", "sodyum metabisulfit"],
    "e224": ["potasyum metabisülfit"],
    "e250": ["sodyum nitrit"],
    "e251": ["sodyum nitrat"],
    "e252": ["potasyum nitrat"],
    "e260": ["asetik asit"],
    "e262": ["sodyum asetat", "sodyum diasetat"],
    "e270": ["laktik asit", "süt asidi"],
    "e281": ["sodyum propiyonat"],
    "e282": ["kalsiyum propiyonat"],
    "e290": ["karbondioksit", "karbon dioksit"],
    "e296": ["malik asit"],
    "e300": ["askorbik asit"],
    "e301": ["sodyum askorbat"],
    "e304": ["askorbil palmitat"],
    "e306": ["tokoferolce zengin ekstrakt", "tokoferol", "tokoferoller"],
    "e307": ["alfa tokoferol", "alfa-tokoferol"],
    "e316": ["sodyum eritorbat"],
    "e320": ["bütillenmiş hidroksianisol", "bha"],
    "e321": ["bütillenmiş hidroksitoluen", "bht"],
    "e322": [
        "lesitin", "lesitinler", "ayçiçek lesitini", "ayçiçeği lesitini", "soya lesitini",
        "kolza lesitini", "kanola lesitini", "ayçiçek lesitin", "soya lesitin",
    ],
    "e325": ["sodyum laktat"],
    "e326": ["potasyum laktat"],
    "e327": ["kalsiyum laktat"],
    "e330": ["sitrik asit", "limon tuzu", "limon asidi"],
    "e331": ["sodyum sitrat", "sodyum sitratlar", "trisodyum sitrat"],
    "e332": ["potasyum sitrat", "potasyum sitratlar", "tripotasyum sitrat"],
    "e333": ["kalsiyum sitrat", "kalsiyum sitratlar", "trikalsiyum sitrat"],
    "e334": ["tartarik asit"],
    "e336": ["potasyum tartarat", "potasyum bitartarat", "krem tartar"],
    "e338": ["fosforik asit"],
    "e339": ["sodyum fosfat", "sodyum fosfatlar", "disodyum fosfat", "trisodyum fosfat"],
    "e340": ["potasyum fosfat", "potasyum fosfatlar", "dipotasyum fosfat", "tripotasyum fosfat"],
    "e341": ["kalsiyum fosfat", "kalsiyum fosfatlar", "trikalsiyum fosfat", "monokalsiyum fosfat"],
    "e385": ["kalsiyum disodyum edta"],
    "e392": ["biberiye ekstraktı", "biberiye ekstrakti"],
    "e400": ["aljinik asit"],
    "e401": ["sodyum aljinat"],
    "e406": ["agar", "agar agar"],
    "e407": ["karragenan", "karagenan", "karreganan"],
    "e410": ["keçiboynuzu gamı", "keçi boynuzu gamı", "keçiboynuzu zamkı", "keçiboynuzu gam"],
    "e412": ["guar gam", "guar gamı", "guar gum", "guar zamkı"],
    "e414": ["gam arabik", "arap zamkı", "akasya gamı", "akasya zamkı", "arabik gam"],
    "e415": ["ksantan gam", "ksantan gamı", "ksantan gum", "zantan gam"],
    "e417": ["tara gam", "tara gamı"],
    "e418": ["gellan gam", "jellan gam", "jellan gamı", "jellan zamkı", "gellan zamkı"],
    "e420": ["sorbitol", "sorbitol şurubu", "sorbitoller"],
    "e421": ["mannitol"],
    "e422": ["gliserol", "gliserin"],
    "e440": ["pektin", "pektinler", "amide pektin", "amidlenmiş pektin"],
    "e445": ["ağaç reçinesinin gliserol esterleri"],
    "e450": [
        "difosfatlar", "difosfat", "disodyum difosfat", "sodyum asit pirofosfat",
        "disodyum pirofosfat", "tetrasodyum difosfat", "tetrasodyum pirofosfat",
    ],
    "e451": ["trifosfatlar", "trifosfat", "pentasodyum trifosfat", "sodyum tripolifosfat"],
    "e452": ["polifosfatlar", "polifosfat", "sodyum polifosfat", "sodyum hekzametafosfat"],
    "e460": ["selüloz", "mikrokristal selüloz"],
    "e461": ["metil selüloz", "metilselüloz"],
    "e464": ["hidroksipropil metil selüloz"],
    "e466": ["selüloz gam", "karboksimetil selüloz", "sodyum karboksimetil selüloz"],
    "e471": [
        "yağ asitlerinin mono ve digliseritleri", "yağ asitlerinin mono ve digliseridleri",
        "yağ asitlerinin mono ve digliseridi", "mono ve digliseritler", "mono ve digliseridler",
        "mono ve digliseritleri", "mono ve digliseridleri", "mono digliseritler",
        "monogliserit", "gliseril monostearat",
        "glyceryl monostearate",
    ],
    "e472e": [
        "mono ve diasetil tartarik asit esterleri", "diasetil tartarik asit esterleri",
        "yağ asitlerinin mono ve digliseritlerinin mono ve diasetil tartarik asit esterleri",
        "yağ asitlerinin mono ve digliseridlerinin mono ve diasetil tartarik asit esterleri",
    ],
    "e475": ["yağ asitlerinin poligliserol esterleri", "poligliserol esterleri"],
    "e476": ["poligliserol polirisinoleat", "poligliserol polirisinolat", "pgpr"],
    "e481": ["sodyum stearoil laktilat", "sodyum stearoil 2 laktilat"],
    "e482": ["kalsiyum stearoil laktilat"],
    "e491": ["sorbitan monostearat"],
    "e492": ["sorbitan tristearat"],
    "e500": [
        "sodyum karbonat", "sodyum karbonatlar", "sodyum bikarbonat", "sodyum hidrojen karbonat",
        "sodyum hidrojenkarbonat", "kabartma tozu sodası", "karbonat",
    ],
    "e501": ["potasyum karbonat", "potasyum karbonatlar"],
    "e503": [
        "amonyum karbonat", "amonyum karbonatlar", "amonyum bikarbonat",
        "amonyum hidrojen karbonat", "amonyum hidrojenkarbonat",
    ],
    "e504": ["magnezyum karbonat"],
    "e508": ["potasyum klorür"],
    "e509": ["kalsiyum klorür"],
    "e516": ["kalsiyum sülfat"],
    "e524": ["sodyum hidroksit"],
    "e551": ["silikon dioksit", "silisyum dioksit", "silika"],
    "e570": ["stearik asit"],
    "e575": ["glukono delta lakton", "glukono-delta-lakton"],
    "e621": ["monosodyum glutamat"],
    "e627": ["disodyum guanilat"],
    "e631": ["disodyum inosinat"],
    "e635": [
        "disodyum 5' ribonükleotitler",
        "disodyum ribonükleotitler",
        "disodyum 5 ribonükleotitler",
        "disodyum 5'-ribonükleotit",
        "disodyum ribonükleotit",
    ],
    "e901": ["balmumu", "bal mumu"],
    "e903": ["karnauba mumu"],
    "e904": ["şellak"],
    "e941": ["azot", "nitrojen"],
    "e950": ["asesülfam k", "asesülfam potasyum", "asesulfam k"],
    "e951": ["aspartam"],
    "e952": ["sodyum siklamat", "siklamat", "siklamik asit"],
    "e954": ["sakkarin", "sodyum sakkarin"],
    "e955": ["sukraloz"],
    "e960": ["steviol glikozitler", "steviol glikozitleri", "steviol glikozit", "stevya", "stevia"],
    "e965": ["maltitol", "maltitol şurubu", "maltitoller"],
    "e967": ["ksilitol"],
    "e968": ["eritritol"],
    "e1404": ["okside nişasta"],
    "e1412": ["di-nişasta fosfat", "dinişasta fosfat"],
    "e1414": ["asetillenmiş di-nişasta fosfat", "asetillenmiş dinişasta fosfat"],
    "e1420": ["asetillenmiş nişasta"],
    "e511": ["magnezyum klorür"],
    "e343": ["dibazik magnezyum fosfat", "magnezyum fosfat"],
    "e442": ["amonyum fosfatitler", "amonyum fosfatit"],
    "e1422": ["asetillenmiş di-nişasta adipat", "asetillenmiş dinişasta adipat"],
    "e1442": ["hidroksipropil di-nişasta fosfat", "hidroksipropil dinişasta fosfat"],
    "e1520": ["propilen glikol", "1,2-propandiol"],
    # Taksonomide E-numarası olmayan ortak kayıt: modifiye nişastalar (E14XX)
    "e14xx": ["modifiye nişasta", "modifiye mısır nişastası", "modifiye patates nişastası",
              "modifiye tapyoka nişastası", "modified starch", "amidon modifié",
              "modifizierte stärke"],
}  # fmt: skip

# Sınıfların Türkçe adları (Open Food Facts sınıf adlarından)
SINIF_TR = {
    "stabiliser": "stabilizör", "emulsifier": "emülgatör", "thickener": "kıvam arttırıcı",
    "sequestrant": "sekestran", "humectant": "nem verici", "colour": "renklendirici",
    "preservative": "koruyucu", "antioxidant": "antioksidan", "carrier": "taşıyıcı",
    "sweetener": "tatlandırıcı", "propellent-gas": "itici gaz", "coagulant": "pıhtılaştırıcı",
    "flavour-enhancer": "aroma arttırıcı",
}  # fmt: skip

# Belirsiz ya da çok genel olduğu için ad olarak eşleştirilmeyenler (E-kodu yazılıysa sayılır)
_BELIRSIZ = {
    # Jelatin AB'de katkı maddesi değil, gıda bileşenidir (E428 numarası yalnızca bazı ülkelerde)
    "gelatine",
    "gelatin",
    "jelatin",
    "gélatine",
    "speisegelatine",
    "gelatinpulver",
    "gelatinieren",
    "gélatine alimentaire",
    # "hydrogène" (E949, hidrojen gazı) aksansız yazımda "hydrogéné" (hidrojenize yağ) ile aynı
    "hydrogène",
    "caramel",
    "karamel",
    "citrate",
    "citrat",
    "zitrat",
    "phosphate",
    "phosphat",
    "carbonate",
    "carbonat",
    "salt",
    "sel",
    "salz",
    "tuz",
    "gum",
    "gam",
    "starch",
    "stärke",
    "amidon",
    "colour",
    "colouring",
    "farbstoff",
    "colorant",
    "aroma",
    "flavour",
    "vitamin c",
    "vitamin e",
    "acid",
    "nitrogen",
    "azote",
    "stickstoff",
    "water",
    # Tek başına yağ asitleri bir besin öğesidir (stearik asit, E570, değil); "Lactate" ise
    # hangi laktat olduğunu söylemez
    "fettsäuren",
    "speisefettsäuren",
    "fatty acids",
    "acides gras",
    "yağ asitleri",
    "lactate",
    "lactates",
    "laktat",
}

# Vitamin ve mineral listesindeki adlar ("vitaminler (riboflavin, niasin)", "vitamin B2
# (riboflavin)") besin takviyesidir, katkı maddesi değil
_VITAMIN_LISTESI = re.compile(
    r"\bvitamin\w*(?: [a-z]\d{0,2})?(?: (?:ve|and|et|und) mineral\w*)?\s*[(:]\s*$"
)

# "E330", "E 322", "e-471", "E150d", "E322(i)", "E 500 ii". Parantez yalnızca açılıp
# kapanıyorsa alınır: "(E150d)" içindeki kapanış parantezi ifadeye girmez.
_ROMA = r"(?:iii|ii|iv|vi|v|i)"
_E_KODU = re.compile(
    r"\be ?-?(\d{3,4}) ?(?:\(([a-h])\)|([a-h])(?![a-z]))?"
    r"(?: ?(?:\(" + _ROMA + r"\)|" + _ROMA + r"(?!\w)))?(?![\w(])"
)
_ANA_KOD = re.compile(r"^(e\d{3,4}(?:[a-h]|xx)?)")


def ana_kod(kod: str) -> str:
    """`e322i` → `e322`, `e150d` → `e150d`, `E500(ii)` → `e500`."""
    kod = kod.lower().replace("(", "").replace(")", "").replace(" ", "")
    m = _ANA_KOD.match(kod)
    return m.group(1) if m else kod


@dataclass(frozen=True)
class Katki:
    kod: str  # gösterim için: "E330"
    ad: str  # Türkçe ad (yoksa İngilizce): "sitrik asit"
    siniflar: tuple[str, ...]  # Türkçe sınıf adları: ("antioksidan", "sekestran")
    ifade: str  # metinde eşleşen özgün ifade: "Sitrik Asit (E330)" içinden "Sitrik Asit"


@cache
def _sozluk() -> dict[str, dict]:
    """Ana kod → {kod, ad, siniflar}, ve eşleştirme için ad → ana kod."""
    ham = json.loads(SOZLUK.read_text(encoding="utf-8"))["katkilar"]
    ana: dict[str, dict] = {}
    for kod, kayit in sorted(ham.items()):
        a = ana_kod(kod)
        hedef = ana.setdefault(a, {"kod": "E" + a[1:].upper() if a.endswith("xx") else "E" + a[1:],
                                   "ad": None, "siniflar": set(), "adlar": set()})  # fmt: skip
        hedef["siniflar"].update(kayit["siniflar"])
        for dil, adlar in kayit["adlar"].items():
            hedef["adlar"].update(
                adlar[1:] if adlar and adlar[0].lower().startswith("e") else adlar
            )
            if a == kod and dil == "tr" and len(adlar) > 1 and not hedef["ad"]:
                hedef["ad"] = adlar[1]
        en = kayit["adlar"].get("en", [])
        if a == kod and len(en) > 1:
            hedef["ingilizce"] = en[1]
    for a, adlar in TR_EK.items():
        hedef = ana.setdefault(a, {"kod": "E" + (a[1:].upper() if a.endswith("xx") else a[1:]),
                                   "ad": None, "siniflar": set(), "adlar": set()})  # fmt: skip
        hedef["adlar"].update(adlar)
        hedef["ad"] = adlar[0]  # Türkçe ek sözlükteki ad önceliklidir
    for hedef in ana.values():
        hedef["ad"] = hedef["ad"] or hedef.get("ingilizce") or hedef["kod"]
    return ana


# 4 harften kısa olup yine de güvenle aranabilen kısaltmalar
_KISA_ADLAR = {"bht", "bha"}

# "Renklendirici (karamel)": tek başına belirsiz olan "karamel" bu bağlamda E150'dir
_KARAMEL_RENK = re.compile(
    r"\b(?:renklendirici\w*|renk verici\w*|colou?r\w*|farbstoff\w*|colorant\w*)\W{1,3}(karamel|caramel)\b"
)


@cache
def _ad_kalibi() -> tuple[re.Pattern, dict[str, str]]:
    """Bütün adlar için tek bir düzenli ifade (uzun adlar önce) ve ad → ana kod."""
    belirsiz = {_sadele(b) for b in _BELIRSIZ}
    ad_kod: dict[str, set[str]] = {}
    for a, hedef in _sozluk().items():
        for ad in hedef["adlar"]:
            s = _sadele(ad)
            if (
                (len(s) < 4 and s not in _KISA_ADLAR)
                or s in belirsiz
                or re.fullmatch(r"e ?\d+.*", s)
            ):
                continue
            ad_kod.setdefault(s, set()).add(a)
    # Birden fazla katkı maddesine karşılık gelen adlar belirsizdir, kullanılmaz
    tekil = {ad: next(iter(k)) for ad, k in ad_kod.items() if len(k) == 1}
    sirali = sorted(tekil, key=len, reverse=True)
    kalip = re.compile(r"\b(?:" + "|".join(re.escape(a) for a in sirali) + r")(?![\w])")
    return kalip, tekil


def _sadele(metin: str) -> str:
    return _sadelestir_eslemeli(metin)[0].strip()


def _vitamin_listesinde(sade: str, konum: int) -> bool:
    """Konum, kapanmamış bir "vitamin(ler) (" parantezinin ya da "vitaminler:" listesinin içinde mi?"""
    once = sade[max(0, konum - 200) : konum]
    derinlik, acilis = 0, None
    for i in range(len(once) - 1, -1, -1):
        c = once[i]
        if c == ")":
            derinlik += 1
        elif c == "(":
            if derinlik == 0:
                acilis = i
                break
            derinlik -= 1
        elif c in ".;" and derinlik == 0:
            break
    if acilis is not None:
        return bool(_VITAMIN_LISTESI.search(once[: acilis + 1]))
    # "Vitaminler: riboflavin, niasin" (parantezsiz liste, cümle sonuna kadar)
    return bool(re.search(r"\bvitamin\w*\s*:[^.;:]*$", once))


def katkilari_bul(metin) -> tuple[Katki, ...]:
    """İçindekiler metnindeki katkı maddeleri, metindeki ilk geçiş sırasıyla."""
    if not isinstance(metin, str) or not metin.strip():
        return ()
    sade, konum = _sadelestir_eslemeli(metin)
    sozluk = _sozluk()
    bulunan: dict[str, tuple[int, int, int]] = {}  # ana kod → (başlangıç, bitiş, sıra)

    for m in _E_KODU.finditer(sade):
        a = ana_kod("e" + m.group(1) + (m.group(2) or m.group(3) or ""))
        if a not in sozluk and ("e" + m.group(1)) in sozluk:
            a = "e" + m.group(1)  # "E471a" gibi bilinmeyen harf: ana numaraya düş
        if a in sozluk:
            bulunan.setdefault(a, (m.start(), m.end(), m.start()))

    kalip, ad_kod = _ad_kalibi()
    for m in kalip.finditer(sade):
        a = ad_kod[m.group(0)]
        if _vitamin_listesinde(sade, m.start()):
            continue
        # Aynı katkı hem ad hem kodla yazılmışsa ("sitrik asit (E330)") ad gerekçe olur
        onceki = bulunan.get(a)
        if onceki is None or sade[onceki[0]] == "e":
            bulunan[a] = (m.start(), m.end(), min(m.start(), onceki[2]) if onceki else m.start())

    if not any(a.startswith("e150") for a in bulunan):
        for m in _KARAMEL_RENK.finditer(sade):
            bulunan.setdefault("e150", (m.start(1), m.end(1), m.start(1)))

    # Çapraz bulaşma uyarısındaki ad ("kükürt dioksit içerebilir") katkı maddesi değildir
    cekince = cekince_araliklari(sade)
    bulunan = {a: v for a, v in bulunan.items() if not any(b <= v[0] < s for b, s in cekince)}

    sonuc = []
    for a, (bas, son, _) in sorted(bulunan.items(), key=lambda x: x[1][2]):
        hedef = sozluk[a]
        siniflar = tuple(SINIF_TR.get(s, s) for s in sorted(hedef["siniflar"]))
        ifade = metin[konum[bas] : konum[son - 1] + 1]
        sonuc.append(Katki(hedef["kod"], hedef["ad"], siniflar, ifade))
    return tuple(sonuc)
