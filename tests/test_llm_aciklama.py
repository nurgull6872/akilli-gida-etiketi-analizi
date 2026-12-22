import json
from types import SimpleNamespace

import gida.llm_aciklama as llm
from gida.llm_aciklama import _ornekler, aciklama_uret, bilgiler, denetle

METIN = "Buğday unu, şeker, yağsız süt tozu, koruyucu (potasyum sorbat). Fındık içerebilir."


class SahteIstemci:
    """Gemini yerine: verilen cevabı döndürür, gelen isteği saklar."""

    def __init__(self, cevap):
        self.cevap = cevap
        self.istek = None
        self.models = self

    def generate_content(self, model, contents, config):
        self.istek = {"model": model, "contents": contents, "config": config}
        if isinstance(self.cevap, Exception):
            raise self.cevap
        metin = self.cevap if isinstance(self.cevap, str) else json.dumps(self.cevap)
        return SimpleNamespace(text=metin)


def _iyi_cevap():
    return {
        "ozet": "Gluten ve süt içeriyor; 1 katkı maddesi var.",
        "alerjenler": "İçerir: gluten (buğday) ve süt. Sert kabuklu meyveler içerebilir.",
        "dikkat": ["Glutensiz beslenenlere uygun değil.", "Süt içerdiği için vegan değil."],
        "besin": "",
    }


def test_ornekler_denetimden_gecer():
    for o in _ornekler():
        assert denetle(o["cikti"], o["girdi"]) == ""


def test_bilgiler_yalnizca_kurallardan():
    b = bilgiler(METIN, nutriscore="c")
    assert [a["alerjen"] for a in b["alerjenler"]["icerir"]] == ["gluten", "süt"]
    assert b["alerjenler"]["icerebilir"] == ["sert kabuklu meyveler"]
    assert b["katki_sayisi"] == 1
    assert "katkilar" not in b  # katkıları Gemini değil şablon yazar
    assert (b["nutriscore"], b["nutriscore_anlami"]) == ("C", "besin kalitesi orta")


def test_gemini_cevabi_kullanilir():
    istemci = SahteIstemci(_iyi_cevap())
    s = aciklama_uret(METIN, client=istemci, model="deneme-model")
    assert (s.kaynak, s.sebep) == ("gemini", "")
    assert s.aciklama.ozet == "Gluten ve süt içeriyor; 1 katkı maddesi var."
    # Katkı bölümü şablondan: bilgi tabanındaki açıklama ve EFSA uyarısı aynen
    katki = s.aciklama.bolumler["Katkı maddeleri (1)"]
    assert katki[0].startswith("Potasyum sorbat (E202): Küf ve maya")
    assert katki[1].startswith("EFSA'ya göre potasyum sorbat (E202)")
    # İstek: few-shot örnekleri + asıl bilgi, JSON şeması ve sistem talimatı
    assert len(istemci.istek["contents"]) == 2 * len(_ornekler()) + 1
    assert istemci.istek["config"]["response_mime_type"] == "application/json"
    assert "Yalnızca verilen bilgileri kullan" in istemci.istek["config"]["system_instruction"]


def test_uydurma_reddedilir():
    for degisiklik, sebep in [
        ({"ozet": "Gluten ve süt içeriyor; koruyucu olarak E202 var."}, "E202"),
        ({"besin": "Yağ oranı riskli düzeyde."}, "riskli"),
        ({"ozet": "Gluten, süt ve yumurta içeriyor."}, "yumurta"),
        ({"ozet": "Gluten ve süt içeren sağlıklı bir ürün."}, "sağlıklı"),
        (
            {
                "ozet": "Gluten içeriyor.",
                "alerjenler": "İçerir: gluten. Sert kabuklu meyveler içerebilir.",
                "dikkat": ["Glutensiz beslenenlere uygun değil.", "Vegan değil."],
            },
            "atlanan alerjen: süt",
        ),
        ({"alerjenler": "İçerir: gluten ve süt."}, "atlanan alerjen (içerebilir)"),
        ({"dikkat": "Vegan değil."}, "dikkat listesi bozuk"),
        ({"dikkat": []}, "dikkat"),
    ]:
        s = aciklama_uret(METIN, client=SahteIstemci(_iyi_cevap() | degisiklik))
        assert s.kaynak == "sablon"
        assert sebep in s.sebep, (degisiklik, s.sebep)
        assert s.aciklama.ozet.startswith("Gluten ve süt içeriyor")  # şablonun özeti


def test_hata_ve_anahtar_yoksa_sablon():
    s = aciklama_uret(METIN, client=SahteIstemci(RuntimeError("kota doldu")))
    assert (s.kaynak, s.sebep) == ("sablon", "hata: RuntimeError: kota doldu")
    s = aciklama_uret(METIN, client=SahteIstemci("bu JSON değil"))
    assert s.kaynak == "sablon" and s.sebep.startswith("hata: JSONDecodeError")
    s = aciklama_uret(METIN, client=None)
    assert (s.kaynak, s.sebep) == ("sablon", "GEMINI_API_KEY yok")
    s = aciklama_uret(None, client=SahteIstemci(_iyi_cevap()))
    assert (s.kaynak, s.sebep) == ("sablon", "içindekiler metni yok")


def test_bilgideki_e_kodu_yazilabilir():
    metin = "Şeker, renklendirici (karmin)."
    cevap = {
        "ozet": "Alerjen yok; 1 katkı maddesi var.",
        "alerjenler": "Bildirimi zorunlu alerjen bulunmadı.",
        "dikkat": ["Karmin (E120) içerdiği için vegan değil."],
        "besin": "",
    }
    assert aciklama_uret(metin, client=SahteIstemci(cevap)).kaynak == "gemini"


class YogunlukHatasi(Exception):
    code = 503


def test_yogunlukta_bir_kez_tekrar(monkeypatch):
    monkeypatch.setattr(llm, "TEKRAR_BEKLE", 0)
    istemci = SahteIstemci(_iyi_cevap())
    cagri = {"n": 0}
    asil = istemci.generate_content

    def ilki_hatali(**kw):
        cagri["n"] += 1
        if cagri["n"] == 1:
            raise YogunlukHatasi("503 UNAVAILABLE")
        return asil(**kw)

    istemci.generate_content = ilki_hatali
    assert aciklama_uret(METIN, client=istemci).kaynak == "gemini"
    assert cagri["n"] == 2


def test_yabanci_etikette_ceviri_uydurma_sayilmaz():
    bilgi = bilgiler("Water, wheat flour, sugar, peanut")
    cikti = {
        "ozet": "Gluten ve yer fıstığı içeriyor.",
        "alerjenler": "İçerir: gluten (buğday) ve yer fıstığı (fıstık).",
        "dikkat": ["Gluten içerdiği için glutensiz beslenenlere uygun değil."],
        "besin": "",
    }
    assert denetle(cikti, bilgi) == ""
    cikti["alerjenler"] += " Badem de var."
    assert denetle(cikti, bilgi) == "bilgide olmayan ifade: badem"
