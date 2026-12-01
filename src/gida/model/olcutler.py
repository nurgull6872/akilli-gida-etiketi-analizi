"""Nutri-Score sınıflandırma ölçütleri.

Nutri-Score sıralı bir ölçek (a en iyi, e en kötü). Bu yüzden doğruluğun yanında
sıralamayı dikkate alan iki ölçüt de raporlanır:
    makro_f1      Birincil ölçüt. Her sınıfın F1'inin ortalaması; az örnekli sınıflar
                  da eşit ağırlıkta (sınıflar dengesiz).
    pm1_dogruluk  Tahmin gerçek sınıfa en fazla bir basamak uzaksa doğru sayılır
                  (b yerine c demek, b yerine e demekten daha az yanlış).
    qwk           Karesel ağırlıklı kappa: uzak hatalar karesiyle cezalandırılır.
"""

import numpy as np
from sklearn.metrics import accuracy_score, cohen_kappa_score, f1_score

from gida.ayarlar import SEED

SINIFLAR = ["a", "b", "c", "d", "e"]
_SIRA = {s: i for i, s in enumerate(SINIFLAR)}
_ETIKETLER = list(range(len(SINIFLAR)))


def _sayisal(y) -> np.ndarray:
    return np.array([_SIRA[s] for s in y])


def _makro_f1(yt: np.ndarray, yp: np.ndarray) -> float:
    return f1_score(yt, yp, average="macro", labels=_ETIKETLER, zero_division=0)


def olc(y_gercek, y_tahmin) -> dict:
    yt, yp = _sayisal(y_gercek), _sayisal(y_tahmin)
    return {
        "n": len(yt),
        "dogruluk": accuracy_score(yt, yp),
        "makro_f1": _makro_f1(yt, yp),
        "pm1_dogruluk": float(np.mean(np.abs(yt - yp) <= 1)),
        "qwk": cohen_kappa_score(yt, yp, weights="quadratic", labels=_ETIKETLER),
    }


def makro_f1_guven_araligi(
    y_gercek, y_tahmin, tekrar: int = 1000, seed: int = SEED
) -> tuple[float, float]:
    """Bootstrap ile %95 güven aralığı. Küçük kümelerde (Türkiye ~430 ürün) skorun
    ne kadar oynak olduğunu gösterir: iki modelin aralıkları çakışıyorsa farka güvenme."""
    yt, yp = _sayisal(y_gercek), _sayisal(y_tahmin)
    rng = np.random.default_rng(seed)
    skorlar = []
    for _ in range(tekrar):
        i = rng.integers(0, len(yt), len(yt))
        skorlar.append(_makro_f1(yt[i], yp[i]))
    alt, ust = np.quantile(skorlar, [0.025, 0.975])
    return float(alt), float(ust)
