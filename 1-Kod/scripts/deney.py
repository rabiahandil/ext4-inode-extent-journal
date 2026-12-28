"""EXT4 Explorer - deneyleri komut satirindan calistirir.

Kullanim (1-Kod klasorunde):
  sudo python3 scripts/deney.py hepsi        # Deney 0-5, tekrar=5
  sudo python3 scripts/deney.py 3            # yalnizca Deney 3 (journal)
  sudo python3 scripts/deney.py 4 --tekrar 7 # tekrar sayisi degistirilebilir
Sonuclar results/, kanitlar evidence/ klasorune yazilir.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ext4lib as L  # noqa: E402

ADLAR = {"0": "Ortam ve araclar", "1": "Inode analizi", "2": "Extent analizi", "3": "Journal analizi",
         "4": "Performans olcumu", "5": "Hata ve dayaniklilik"}


def main():
    ap = argparse.ArgumentParser(description="EXT4 Explorer deneyleri")
    ap.add_argument("deney", choices=list(ADLAR) + ["hepsi"])
    ap.add_argument("--tekrar", type=int, default=5)
    a = ap.parse_args()
    if a.tekrar < 5:
        print("Uyari: proje kurali en az 5 tekrar ister.")
    if not L.kok_mu():
        print("Bu deneyler disk bagladigi icin root yetkisi ister:  sudo python3 scripts/deney.py", a.deney)
        return 1
    secim = list(ADLAR) if a.deney == "hepsi" else [a.deney]
    L.gunluk(f"=== Calistirma basladi: {secim}, tekrar={a.tekrar} ===")
    for no in secim:
        t0 = time.time()
        print(f"\n### Deney {no}: {ADLAR[no]} ...", flush=True)
        try:
            sonuc = L.DENEYLER[no]() if no == "0" else L.DENEYLER[no](tekrar=a.tekrar)
            print(json.dumps(sonuc, ensure_ascii=False, indent=1, default=str)[:1500])
            print(f"### Deney {no} bitti ({time.time()-t0:.0f} sn)")
        except L.DeneyHatasi as e:
            L.gunluk(f"HATA Deney {no}: {e}")
            print(f"HATA: {e}")
            return 2
        finally:
            try:
                L.ayir()
            except L.DeneyHatasi:
                pass
    L.disk_olustur(200)
    L.disk_bilgisi_kaydet()
    L.ayir()
    print("\nBitti. Sonuclar: results/   Kanitlar: evidence/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
