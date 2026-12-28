"""EXT4 Explorer - Inode, Extent & Journal Analyzer (web uygulamasi)

Calistirma (1-Kod klasorunde):
    sudo python3 app/app.py            -> http://localhost:8080
    sudo python3 app/app.py --port 9000
Yalnizca Python 3 standart kutuphanesi kullanir (Flask gerekmez). Sunucu sadece
127.0.0.1 adresini dinler; disaridan erisilemez.
Root yetkisi neden gerekir: deney diskini baglamak (mount) ve olcum oncesi onbellegi
bosaltmak icin. Root olmadan acilirsa uygulama kayitli sonuclari gosterir, deney baslatamaz.
"""
import argparse
import html
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "scripts"))
import ext4lib as L  # noqa: E402

STATIK = Path(__file__).resolve().parent / "static"
DENEY_KILIDI = threading.Lock()
CALISAN = {"deney": None, "baslangic": None}
DENEY_ADLARI = {"0": "Ortam ve araclar", "1": "Inode analizi", "2": "Extent analizi", "3": "Journal analizi",
                "4": "Performans olcumu", "5": "Hata ve dayaniklilik"}


def json_oku(ad):
    yol = L.EVIDENCE / ad
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def sonuclar():
    """results/ ve evidence/ altindaki gercek olcum sonuclarini toplar."""
    return {
        "inode": L.csv_oku("inode_results.csv"),
        "extent": L.csv_oku("extent_results.csv"),
        "extent_ozet": L.csv_oku("extent_summary.csv"),
        "journal": L.csv_oku("journal_results.csv"),
        "performans": L.csv_oku("performance_results.csv"),
        "performans_ozet": L.csv_oku("performance_summary.csv"),
        "hata_testleri": L.csv_oku("error_tests.csv"),
        "ozet": {n: json_oku(f"deney{n}_ozet.json") for n in "12345"},
        "journal_yapilandirma": json_oku("deney3_journal_yapilandirma.json"),
        "grafikler": sorted(p.name for p in L.GRAFIK.glob("*.svg")),
        "kanitlar": sorted(str(p.relative_to(L.EVIDENCE)) for p in L.EVIDENCE.rglob("*") if p.is_file()),
        "csvler": sorted(p.name for p in L.RESULTS.glob("*.csv") if not p.name.startswith("_")),
        "sistem": (L.EVIDENCE / "sistem_bilgisi.txt").read_text(encoding="utf-8") if (L.EVIDENCE / "sistem_bilgisi.txt").exists() else "",
        "guncelleme": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(max([p.stat().st_mtime for p in L.RESULTS.glob("*.csv")] or [0]))),
    }


def dashboard():
    if L.IMG.exists():
        try:
            b = L.dosya_sistemi_bilgisi()
            b.update({"kaynak": "canli", "bagli": L.bagli()})
            return b
        except L.DeneyHatasi:
            pass
    b = json_oku("dashboard_disk_bilgisi.json")
    if b:
        b.update({"kaynak": "kayitli", "bagli": False})
        return b
    raise L.DeneyHatasi("Henuz deney diski yok. 'Yeni deney diski olustur' dugmesine basin (root gerekir).")


def deney_calistir(no, tekrar):
    if no not in L.DENEYLER:
        raise L.DeneyHatasi("Gecersiz deney numarasi.")
    if not (5 <= tekrar <= 20):
        raise L.DeneyHatasi("Tekrar sayisi 5 ile 20 arasinda olmali.")
    L.kok_gerekir(f"Deney {no}")
    if not DENEY_KILIDI.acquire(blocking=False):
        raise L.DeneyHatasi(f"Su anda baska bir deney calisiyor: {CALISAN['deney']}")
    try:
        CALISAN.update(deney=f"Deney {no}: {DENEY_ADLARI[no]}", baslangic=time.time())
        L.gunluk(f"=== Web uygulamasindan Deney {no} baslatildi (tekrar={tekrar}) ===")
        t0 = time.time()
        sonuc = L.DENEYLER[no]() if no == "0" else L.DENEYLER[no](tekrar=tekrar)
        if no != "0":
            L.disk_olustur(200)
            L.disk_bilgisi_kaydet()
        return {"deney": no, "sure_sn": round(time.time() - t0, 1), "sonuc": sonuc}
    finally:
        CALISAN.update(deney=None, baslangic=None)
        DENEY_KILIDI.release()


def rapor_html():
    """Sonuclardan tek dosyalik, yazdirilabilir bir HTML raporu uretir."""
    s = sonuclar()
    e = html.escape

    def tablo(satirlar, alanlar=None):
        if not satirlar:
            return "<p><i>Bu deney henuz calistirilmadi; gercek veri yok.</i></p>"
        alanlar = alanlar or list(satirlar[0].keys())
        return ("<table><tr>" + "".join(f"<th>{e(a)}</th>" for a in alanlar) + "</tr>" +
                "".join("<tr>" + "".join(f"<td>{e(str(r.get(a, '')))}</td>" for a in alanlar) + "</tr>" for r in satirlar) + "</table>")

    def svg(ad):
        p = L.GRAFIK / ad
        return f'<div class="g">{p.read_text(encoding="utf-8")}</div>' if p.exists() else ""

    d = json_oku("dashboard_disk_bilgisi.json") or {}
    jy = s["journal_yapilandirma"] or {}
    govde = f"""
<h1>EXT4 Explorer – Deney Raporu</h1>
<p>BMU1301 İşletim Sistemleri · Rabia HANDİL · Oluşturma: {time.strftime('%Y-%m-%d %H:%M')} · Son ölçüm: {e(s['guncelleme'])}</p>
<p class="n">Bu rapordaki bütün sayılar <code>results/</code> klasöründeki CSV dosyalarından okunmuştur; elle girilmiş değer yoktur.</p>
<h2>Dosya sistemi</h2>{tablo([{k: d.get(k, '') for k in ['imaj_boyutu_mb','blok_boyutu','blok_sayisi','bos_blok','inode_sayisi','bos_inode','journal_boyutu','journal_inode']}])}
<h2>Deney 1 · Inode</h2>{tablo(s['inode'], ['deney','tekrar','dosya','inode','tur','boyut_bayt','izinler','link_sayisi','extent_sayisi','ilk_fiziksel_blok','not'])}
<h2>Deney 2 · Extent</h2>{tablo(s['extent_ozet'])}{svg('extent_sayisi.svg')}{svg('extent_okuma.svg')}{svg('parcalanma_haritasi.svg')}
<h2>Deney 3 · Journal</h2>{tablo([{k: v for k, v in jy.items() if k != 'logdump_ornek'}]) if jy else ''}{tablo(s['journal'])}{svg('journal_kucuk.svg')}{svg('journal_buyuk.svg')}
<h2>Deney 4 · Performans (özet)</h2>{tablo(s['performans_ozet'])}
<h2>Deney 5 · Hata ve dayanıklılık</h2>{tablo(s['hata_testleri'])}
<h2>Sistem bilgisi</h2><pre>{e(s['sistem'])}</pre>"""
    return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>EXT4 Explorer Raporu</title>
<style>body{{font-family:Arial,sans-serif;max-width:1100px;margin:30px auto;color:#1B2333}}h1{{font-family:Cambria,Georgia,serif}}
h2{{border-bottom:2px solid #E3E7EE;padding-bottom:4px;margin-top:30px}}table{{border-collapse:collapse;font-size:12px;margin:8px 0}}
td,th{{border:1px solid #ccd;padding:4px 7px}}th{{background:#F1F4F8}}pre{{background:#f6f7f9;padding:10px;font-size:11px;white-space:pre-wrap}}
.g svg{{max-width:100%;height:auto}}.n{{color:#6C7A91}}@media print{{h2{{page-break-after:avoid}}}}</style></head><body>{govde}</body></html>"""


class Isleyici(BaseHTTPRequestHandler):
    server_version = "EXT4Explorer/1.0"

    def log_message(self, *a):
        pass

    def gonder(self, kod, govde, tur="application/json; charset=utf-8", ek=None):
        b = govde if isinstance(govde, bytes) else govde.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (ek or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def json(self, veri, kod=200):
        self.gonder(kod, json.dumps(veri, ensure_ascii=False, default=str))

    def hata(self, mesaj, kod=400):
        self.json({"hata": str(mesaj)}, kod)

    def dosya(self, klasor, goreli, indir=False):
        """Yalnizca izin verilen klasordeki dosyalari verir (dizin disina cikma engellenir)."""
        hedef = (klasor / unquote(goreli)).resolve()
        if klasor.resolve() not in hedef.parents or not hedef.is_file():
            return self.hata("Dosya bulunamadi.", 404)
        tur = mimetypes.guess_type(hedef.name)[0] or "text/plain"
        if tur.startswith("text/") or tur in ("image/svg+xml", "application/json", "text/csv"):
            tur += "; charset=utf-8"
        ek = {"Content-Disposition": f'attachment; filename="{hedef.name}"'} if indir else None
        self.gonder(200, hedef.read_bytes(), tur, ek)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self.dosya(STATIK, "index.html")
            if u.path.startswith("/static/"):
                return self.dosya(STATIK, u.path[len("/static/"):])
            if u.path.startswith("/dosya/results/"):
                return self.dosya(L.RESULTS, u.path[len("/dosya/results/"):], indir="indir" in q)
            if u.path.startswith("/dosya/evidence/"):
                return self.dosya(L.EVIDENCE, u.path[len("/dosya/evidence/"):], indir="indir" in q)
            if u.path == "/api/durum":
                return self.json({"kok": L.kok_mu(), "bagli": L.bagli(), "imaj_var": L.IMG.exists(),
                                  "araclar": {a: L.arac_var(a) for a in ["debugfs", "dumpe2fs", "tune2fs", "filefrag", "e2fsck", "strace", "fio"]},
                                  "calisan": CALISAN["deney"],
                                  "sure": round(time.time() - CALISAN["baslangic"]) if CALISAN["baslangic"] else 0})
            if u.path == "/api/dashboard":
                return self.json(dashboard())
            if u.path == "/api/dosyalar":
                return self.json({"bagli": L.bagli(), "dosyalar": L.dosya_listesi()})
            if u.path == "/api/inode":
                return self.json(L.inode_incele(q.get("yol", "")))
            if u.path == "/api/extent":
                r = L.extent_incele(q.get("yol", ""))
                r["toplam_blok"] = L.dosya_sistemi_bilgisi()["blok_sayisi"]
                return self.json(r)
            if u.path == "/api/sonuclar":
                return self.json(sonuclar())
            if u.path == "/api/komutlar":
                n = max(0, int(q.get("son", "0") or 0))
                with L._kayit_kilidi:
                    return self.json({"toplam": len(L.KOMUT_KAYDI), "komutlar": L.KOMUT_KAYDI[n:] if n <= len(L.KOMUT_KAYDI) else L.KOMUT_KAYDI[-50:]})
            if u.path == "/api/rapor":
                return self.gonder(200, rapor_html(), "text/html; charset=utf-8",
                                   {"Content-Disposition": 'attachment; filename="EXT4_Explorer_Raporu.html"'} if "indir" in q else None)
            return self.hata("Bulunamadi.", 404)
        except L.DeneyHatasi as e:
            return self.hata(e)
        except Exception as e:  # beklenmeyen hata: ayrintisi gunluge, kisa hali kullaniciya
            L.gunluk("Beklenmeyen hata: " + traceback.format_exc())
            return self.hata(f"Beklenmeyen hata: {e}", 500)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length", 0) or 0)
            if n > 100000:
                return self.hata("Istek cok buyuk.", 413)
            veri = json.loads(self.rfile.read(n) or b"{}")
            if u.path == "/api/deney":
                return self.json(deney_calistir(str(veri.get("no", "")), int(veri.get("tekrar", 5))))
            if u.path == "/api/disk":
                L.kok_gerekir("Deney diski olusturma")
                if DENEY_KILIDI.locked():
                    raise L.DeneyHatasi("Bir deney calisirken disk yeniden olusturulamaz.")
                L.disk_olustur(200)
                L.disk_bilgisi_kaydet()
                return self.json(dashboard())
            if u.path == "/api/dosya":
                if not L.bagli():
                    raise L.DeneyHatasi("Deney diski bagli degil. Once Dashboard'dan yeni deney diski olusturun.")
                ad = L.ad_dogrula(veri.get("ad", ""))
                icerik = str(veri.get("icerik", ""))[:100000]
                boyut_kb = int(veri.get("boyut_kb", 0) or 0)
                if not 0 <= boyut_kb <= 51200:
                    raise L.DeneyHatasi("Boyut 0 ile 51200 KB arasinda olmali.")
                yol = L.MNT / ad
                if boyut_kb:
                    L.dosya_yaz(yol, boyut_kb * 1024)
                else:
                    L.dosya_yaz(yol, 0, icerik=(icerik + "\n").encode("utf-8"))
                L.gunluk(f"Web: dosya olusturuldu {ad} ({boyut_kb} KB)")
                return self.json(L.inode_incele(ad))
            return self.hata("Bulunamadi.", 404)
        except L.DeneyHatasi as e:
            return self.hata(e)
        except (ValueError, json.JSONDecodeError):
            return self.hata("Gecersiz istek.")
        except Exception as e:
            L.gunluk("Beklenmeyen hata: " + traceback.format_exc())
            return self.hata(f"Beklenmeyen hata: {e}", 500)


def main():
    ap = argparse.ArgumentParser(description="EXT4 Explorer web uygulamasi")
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args()
    adres = f"http://localhost:{a.port}"
    print(f"EXT4 Explorer calisiyor: {adres}")
    print("Root:", "evet (deneyler calistirilabilir)" if L.kok_mu() else "hayir (yalnizca kayitli sonuclar gosterilir; deney icin sudo ile acin)")
    print("Kapatmak icin Ctrl+C.")
    try:
        import subprocess
        subprocess.Popen(["explorer.exe", adres], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Isleyici)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if L.kok_mu():
                L.ayir()
        except L.DeneyHatasi:
            pass
        print("\nKapatildi.")


if __name__ == "__main__":
    main()
