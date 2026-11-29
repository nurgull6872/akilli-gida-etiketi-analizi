import argparse

from gida.veri.hazirla import hepsini_calistir

ayristirici = argparse.ArgumentParser(
    prog="python -m gida.veri",
    description="Veri hazırlama hattını baştan sona çalıştırır. Hazır olan adımlar atlanır.",
)
ayristirici.add_argument("--zorla", action="store_true", help="hazır adımları da yeniden hesapla")
ayristirici.add_argument(
    "--doluluk", action="store_true", help="211 sütunun doluluk raporunu da hesapla (yavaş)"
)
argumanlar = ayristirici.parse_args()
hepsini_calistir(zorla=argumanlar.zorla, doluluk=argumanlar.doluluk)
