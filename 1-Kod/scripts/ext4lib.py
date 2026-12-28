"""EXT4 Explorer - cekirdek kutuphane.

Deney diski yonetimi, Linux araclarini guvenli calistirma, cikti cozumleme (parser),
istatistik, CSV/kanit kaydi ve bes deney bu dosyadadir. Hem komut satiri
(scripts/deney.py) hem web uygulamasi (app/app.py) bu fonksiyonlari kullanir.

Guvenlik:
  * Komutlar her zaman liste olarak calistirilir (shell=False): komut enjeksiyonu olmaz.
  * Kullanicidan gelen dosya yollari dogrulanir ve deney diskinin disina cikamaz.
  * Gercek disklere dokunulmaz; butun islemler calisma/ altindaki imaj dosyalarinda yapilir.
Root gerektiren islemler (mount/umount, onbellek bosaltma) KOK_GEREKIR ile isaretlidir.
"""
import csv
import datetime
import errno
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import threading
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent          # 1-Kod
CALISMA = KOK / "calisma"                              # imajlar (teslime girmez)
MNT = CALISMA / "mnt"
IMG = CALISMA / "ext4_test.img"
YEDEK = CALISMA / "yedekler"
RESULTS = KOK / "results"
EVIDENCE = KOK / "evidence"
GRAFIK = EVIDENCE / "grafikler"
GUNLUK = EVIDENCE / "deney_gunlugu.log"
BLOK = 4096

for _d in (CALISMA, MNT, YEDEK, RESULTS, EVIDENCE, GRAFIK):
    _d.mkdir(parents=True, exist_ok=True)

ORTAM = dict(os.environ, PAGER="cat", DEBUGFS_PAGER="cat", LC_ALL="C")
_kayit_kilidi = threading.Lock()
KOMUT_KAYDI = []          # web uygulamasinin "calistirilan komutlar" paneli icin


class DeneyHatasi(Exception):
    """Kullaniciya anlasilir bicimde gosterilecek hata."""


# ------------------------------------------------------------------ yardimcilar
def zaman():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def gunluk(mesaj):
    """Deney gunlugune (evidence/deney_gunlugu.log) satir ekler."""
    with _kayit_kilidi, open(GUNLUK, "a", encoding="utf-8") as f:
        f.write(f"[{zaman()}] {mesaj}\n")


def kok_mu():
    return os.geteuid() == 0


def kok_gerekir(islem):
    if not kok_mu():
        raise DeneyHatasi(f"'{islem}' root yetkisi gerektirir. Komutu sudo ile calistirin.")


def calistir(args, kontrol=True, zaman_asimi=600, kanit=None, sessiz=False):
    """Bir komutu shell kullanmadan calistirir, ciktisini gunluge ve istenirse kanit dosyasina yazar.

    args: ["debugfs", "-R", "stat <12>", "img"] gibi liste.
    Dondurur: (cikis_kodu, cikti_metni)
    """
    if isinstance(args, str):
        raise TypeError("Komut liste olarak verilmelidir (shell kullanilmaz).")
    t0 = time.perf_counter()
    try:
        p = subprocess.run(args, capture_output=True, text=True, env=ORTAM, timeout=zaman_asimi)
        kod, cikti = p.returncode, (p.stdout + p.stderr)
    except FileNotFoundError:
        kod, cikti = 127, f"{args[0]}: komut bulunamadi"
    except subprocess.TimeoutExpired:
        kod, cikti = 124, f"{args[0]}: zaman asimi ({zaman_asimi} sn)"
    sure = (time.perf_counter() - t0) * 1000
    cikti = temizle(cikti)
    cikti = "\n".join(l for l in cikti.splitlines() if not l.startswith("debugfs 1."))
    satir = " ".join(a if re.fullmatch(r"[\w./:=<>,-]+", a) else repr(a) for a in map(str, args))
    if not sessiz:
        gunluk(f"$ {satir}  (kod={kod}, {sure:.0f} ms)")
        with _kayit_kilidi:
            KOMUT_KAYDI.append({"zaman": zaman(), "komut": satir, "kod": kod, "cikti": cikti[:4000]})
            del KOMUT_KAYDI[:-300]
    if kanit:
        with open(EVIDENCE / kanit, "a", encoding="utf-8") as f:
            f.write(f"$ {satir}\n{cikti}\n\n")
    if kontrol and kod != 0:
        raise DeneyHatasi(f"Komut basarisiz ({kod}): {satir}\n{cikti[-800:]}")
    return kod, cikti


def temizle(t):
    """Terminal ilerleme cubuklarindaki geri-silme karakterlerini uygular, kontrol karakterlerini atar."""
    satirlar = []
    for satir in t.split("\n"):
        buf, imlec = [], 0
        for ch in satir:
            if ch == "\b":
                imlec = max(imlec - 1, 0)
            elif ch == "\r":
                imlec = 0
            elif imlec < len(buf):
                buf[imlec] = ch
                imlec += 1
            else:
                buf.append(ch)
                imlec += 1
        satirlar.append("".join(buf).rstrip())
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f]", "", "\n".join(satirlar))


def kanit_yaz(ad, metin):
    (EVIDENCE / ad).parent.mkdir(parents=True, exist_ok=True)
    with open(EVIDENCE / ad, "w", encoding="utf-8") as f:
        f.write(metin)


def csv_yaz(ad, satirlar, alanlar):
    yol = RESULTS / ad
    with open(yol, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=alanlar, extrasaction="ignore")
        w.writeheader()
        w.writerows(satirlar)
    gunluk(f"CSV yazildi: results/{ad} ({len(satirlar)} satir)")
    return yol


def csv_oku(ad, klasor=None):
    yol = (klasor or RESULTS) / ad
    if not yol.exists():
        return []
    with open(yol, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def istatistik(degerler):
    """n, ortalama, orneklem standart sapmasi, minimum, maksimum."""
    v = [float(x) for x in degerler]
    if not v:
        return {"n": 0, "ortalama": None, "std_sapma": None, "min": None, "max": None}
    return {"n": len(v), "ortalama": round(statistics.mean(v), 3),
            "std_sapma": round(statistics.stdev(v), 3) if len(v) > 1 else 0.0,
            "min": round(min(v), 3), "max": round(max(v), 3)}


def arac_var(ad):
    return shutil.which(ad) is not None


# ------------------------------------------------------------------ cozumleyiciler (parser)
def dumpe2fs_coz(metin):
    """dumpe2fs -h ciktisini {anahtar: deger} sozlugune cevirir."""
    d = {}
    for satir in metin.splitlines():
        m = re.match(r"^([A-Za-z][A-Za-z0-9 /#_()-]*?):\s+(.*)$", satir)
        if m:
            d[m.group(1).strip()] = m.group(2).strip()
    return d


def debugfs_stat_coz(metin):
    """debugfs 'stat <inode>' ciktisindan temel alanlari ve extent listesini cikarir."""
    al = lambda d: (re.search(d, metin) or [None, ""])[1]
    extents = []
    m = re.search(r"EXTENTS:\s*\n(.*?)(?:\n\S|\Z)", metin, re.S)
    if m:
        for parca in re.findall(r"\((\d+)(?:-(\d+))?\):(\d+)(?:-(\d+))?", m.group(1)):
            l1, l2, p1, p2 = parca
            l2 = l2 or l1
            p2 = p2 or p1
            extents.append({"mantiksal": int(l1), "fiziksel": int(p1), "uzunluk": int(l2) - int(l1) + 1})
    return {"inode": al(r"Inode:\s*(\d+)"), "tur": al(r"Type:\s*(\S+)"), "mod": al(r"Mode:\s*(\d+)"),
            "flags": al(r"Flags:\s*(0x[0-9a-f]+)"), "uid": al(r"User:\s*(\d+)"), "gid": al(r"Group:\s*(\d+)"),
            "boyut": al(r"Size:\s*(\d+)"), "link": al(r"Links:\s*(\d+)"), "blockcount": al(r"Blockcount:\s*(\d+)"),
            "fast_link": al(r'Fast link dest:\s*"([^"]*)"'), "extents": extents}


def filefrag_coz(metin):
    """filefrag -v ciktisini extent listesine cevirir."""
    ext = []
    for m in re.finditer(r"^\s*(\d+):\s*(\d+)\.\.\s*(\d+):\s*(\d+)\.\.\s*(\d+):\s*(\d+):", metin, re.M):
        no, l1, l2, p1, p2, uz = map(int, m.groups())
        ext.append({"no": no, "mantiksal_baslangic": l1, "mantiksal_bitis": l2,
                    "fiziksel_baslangic": p1, "fiziksel_bitis": p2, "uzunluk_blok": uz})
    toplam = re.search(r"(\d+) extents? found", metin)
    return {"extents": ext, "extent_sayisi": int(toplam.group(1)) if toplam else len(ext)}


def yol_dogrula(goreli):
    """Kullanicinin verdigi yolun deney diskinin icinde kaldigindan emin olur."""
    if not goreli or "\x00" in goreli:
        raise DeneyHatasi("Gecersiz dosya yolu.")
    kok = MNT.resolve()
    tam = Path(os.path.normpath(kok / goreli.lstrip("/")))      # sembolik linki takip etmeden
    if kok not in tam.parents:
        raise DeneyHatasi("Yol deney diskinin disina cikamaz.")
    if tam.parent.resolve() != tam.parent:                     # ara dizinlerde link ile kacis yok
        raise DeneyHatasi("Gecersiz yol.")
    return tam


def ad_dogrula(ad):
    ad = (ad or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", ad):
        raise DeneyHatasi("Dosya adi yalnizca harf, rakam, . _ - icerebilir (en fazla 64 karakter).")
    return ad


# ------------------------------------------------------------------ deney diski
def bagli(mnt=MNT):
    return os.path.ismount(mnt)


def ayir(mnt=MNT):
    """KOK_GEREKIR: deney diskini ayirir (umount)."""
    if bagli(mnt):
        kok_gerekir("umount")
        os.sync()
        calistir(["umount", str(mnt)])


def baglan(img=IMG, mnt=MNT, mod=None):
    """KOK_GEREKIR: imaji dongu aygiti ile baglar. mod: ordered / writeback / journal."""
    kok_gerekir("mount")
    secenek = "loop" + (f",data={mod}" if mod else "")
    Path(mnt).mkdir(parents=True, exist_ok=True)
    calistir(["mount", "-o", secenek, str(img), str(mnt)])
    os.chmod(mnt, 0o777)


def disk_olustur(boyut_mb=200, img=IMG, mnt=MNT, journal=True, mod=None, kanit=None):
    """Bos bir imaj dosyasi olusturur, ext4 ile bicimlendirir ve baglar."""
    ayir(mnt)
    if Path(img).exists():
        Path(img).unlink()
    with open(img, "wb") as f:
        f.truncate(boyut_mb * 1024 * 1024)          # seyrek (sparse) dosya: hizli ve guvenli
    args = ["mkfs.ext4", "-F", "-q"] + ([] if journal else ["-O", "^has_journal"]) + [str(img)]
    calistir(args, kanit=kanit)
    baglan(img, mnt, mod)


def dosya_sistemi_bilgisi(img=IMG):
    """dumpe2fs -h ile dosya sisteminin ozetini dondurur (root gerekmez, imaj okunur)."""
    _, c = calistir(["dumpe2fs", "-h", str(img)], sessiz=True)
    d = dumpe2fs_coz(c)
    sayi = lambda k: int(d.get(k, "0") or 0)
    bilgi = {
        "imaj": str(img.name), "imaj_boyutu_mb": round(Path(img).stat().st_size / 1048576, 1) if Path(img).exists() else 0,
        "blok_boyutu": sayi("Block size"), "blok_sayisi": sayi("Block count"), "bos_blok": sayi("Free blocks"),
        "inode_sayisi": sayi("Inode count"), "bos_inode": sayi("Free inodes"), "inode_boyutu": sayi("Inode size"),
        "grup_basina_blok": sayi("Blocks per group"), "grup_basina_inode": sayi("Inodes per group"),
        "journal_inode": d.get("Journal inode", ""), "journal_boyutu": d.get("Total journal size", d.get("Journal size", "")),
        "journal_ozellikleri": d.get("Journal features", ""), "ozellikler": d.get("Filesystem features", ""),
        "durum": d.get("Filesystem state", ""), "uuid": d.get("Filesystem UUID", ""), "olusturma": d.get("Filesystem created", ""),
    }
    bilgi["kullanilan_inode"] = bilgi["inode_sayisi"] - bilgi["bos_inode"]
    bilgi["kullanilan_blok"] = bilgi["blok_sayisi"] - bilgi["bos_blok"]
    _, g = calistir(["dumpe2fs", str(img)], sessiz=True)
    bilgi["gruplar"] = [{"no": int(a), "baslangic": int(b), "bitis": int(c), "bayraklar": f}
                        for a, b, c, f in re.findall(r"^Group (\d+): \(Blocks (\d+)-(\d+)\)[^\[\n]*\[?([^\]\n]*)", g, re.M)]
    if bagli():
        mo = [l for l in Path("/proc/mounts").read_text().splitlines() if str(MNT) in l]
        bilgi["baglama"] = mo[0] if mo else ""
    return bilgi


def onbellek_bosalt():
    """KOK_GEREKIR: sayfa onbellegini bosaltir (soguk okuma olcumu icin)."""
    kok_gerekir("drop_caches")
    os.sync()
    with open("/proc/sys/vm/drop_caches", "w") as f:
        f.write("3\n")


def yedekle(etiket):
    """Deney oncesi/sonrasi imaj yedegi (seyrek kopya). Teslim paketine girmez."""
    hedef = YEDEK / f"{etiket}.img"
    calistir(["cp", "--sparse=always", str(IMG), str(hedef)])
    return hedef


def dosya_yaz(yol, boyut, parca=1048576, fsync=True, icerik=None):
    with open(yol, "wb") as f:
        if icerik is not None:
            f.write(icerik)
        else:
            kalan = boyut
            blok = b"\0" * min(parca, max(boyut, 1))
            while kalan > 0:
                f.write(blok[:min(parca, kalan)])
                kalan -= parca
        f.flush()
        if fsync:
            os.fsync(f.fileno())


def inode_incele(goreli):
    """Bir dosyanin inode bilgilerini stat ve debugfs ile birlikte dondurur."""
    tam = yol_dogrula(goreli)
    if not tam.exists() and not tam.is_symlink():
        raise DeneyHatasi(f"Dosya bulunamadi: {goreli}")
    os.sync()
    st = os.lstat(tam)
    _, stat_cikti = calistir(["stat", str(tam)])
    _, dbg = calistir(["debugfs", "-R", f"stat <{st.st_ino}>", str(IMG)])
    d = debugfs_stat_coz(dbg)
    zf = lambda t: datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")
    return {"yol": goreli, "inode": st.st_ino, "boyut": st.st_size, "izinler": oct(st.st_mode & 0o7777),
            "tur": "dizin" if os.path.isdir(tam) and not tam.is_symlink() else ("sembolik link" if tam.is_symlink() else "normal dosya"),
            "uid": st.st_uid, "gid": st.st_gid, "link_sayisi": st.st_nlink, "blok_512": st.st_blocks,
            "atime": zf(st.st_atime), "mtime": zf(st.st_mtime), "ctime": zf(st.st_ctime),
            "debugfs": d, "stat_cikti": stat_cikti, "debugfs_cikti": dbg}


def extent_incele(goreli):
    """filefrag -v ile bir dosyanin extent listesini dondurur."""
    tam = yol_dogrula(goreli)
    if not tam.is_file():
        raise DeneyHatasi(f"Normal dosya degil: {goreli}")
    os.sync()
    _, c = calistir(["filefrag", "-v", str(tam)])
    r = filefrag_coz(c)
    r.update({"yol": goreli, "boyut": tam.stat().st_size, "cikti": c})
    return r


def dosya_listesi(sinir=400):
    if not bagli():
        return []
    liste = []
    for kok, dizinler, dosyalar in os.walk(MNT):
        dizinler[:] = [d for d in dizinler if d != "lost+found"]
        for ad in sorted(dosyalar):
            yol = Path(kok) / ad
            try:
                liste.append({"yol": str(yol.relative_to(MNT)), "boyut": os.lstat(yol).st_size, "link": yol.is_symlink()})
            except OSError:
                pass
            if len(liste) >= sinir:
                return liste
    return liste


# ------------------------------------------------------------------ SVG grafikleri (harici kutuphane gerekmez)
RENK = ["#2A9D8F", "#E63946", "#1D70F5", "#F4A261", "#6C7A91", "#8E44AD"]


def _guzel_adim(x):
    """Eksen icin 1-2-2,5-5 x 10^k seklinde okunakli adim."""
    if x <= 0:
        return 1
    us = 10 ** math.floor(math.log10(x))
    for k in (1, 2, 2.5, 5, 10):
        if x <= k * us:
            return k * us
    return 10 * us


def _sayi(v):
    """Grafik etiketi: bilimsel gosterim yok (1417, 33.0, 6.77)."""
    a = abs(v)
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    if a >= 100:
        return f"{v:.0f}"
    if a >= 10:
        return f"{v:.1f}"
    if a >= 1:
        return f"{v:.2f}"
    return f"{v:.3f}".rstrip("0").rstrip(".") if v else "0"


def svg_cubuk(baslik, etiketler, ortalamalar, sapmalar, birim, genislik=560, yukseklik=300, renkler=None, noktalar=None):
    """Ortalama +- standart sapma cubuk grafigi (SVG metni)."""
    renkler = renkler or RENK
    n = len(etiketler)
    ham = max([(m or 0) + (s or 0) for m, s in zip(ortalamalar, sapmalar)] + [max((max(p) for p in noktalar if p), default=0) if noktalar else 0]) * 1.12 or 1
    adim = _guzel_adim(ham / 4)
    ust = adim * 4
    sol, alt, ust_bosluk = 60, 50, 40
    ch = yukseklik - alt - ust_bosluk
    w = (genislik - sol - 20) / max(n, 1)
    y = lambda v: ust_bosluk + ch - (v / ust) * ch
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {genislik} {yukseklik}" width="{genislik}" height="{yukseklik}" font-family="Arial, sans-serif">',
         f'<rect width="100%" height="100%" fill="white"/><text x="{genislik/2}" y="22" text-anchor="middle" font-size="15" font-weight="bold" fill="#1B2333">{baslik}</text>']
    for i in range(5):
        v = ust * i / 4
        p.append(f'<line x1="{sol}" x2="{genislik-15}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#E3E7EE"/>'
                 f'<text x="{sol-6}" y="{y(v)+4:.1f}" text-anchor="end" font-size="10" fill="#6C7A91">{_sayi(v)}</text>')
    p.append(f'<text x="14" y="{ust_bosluk+ch/2}" font-size="11" fill="#6C7A91" transform="rotate(-90 14 {ust_bosluk+ch/2})" text-anchor="middle">{birim}</text>')
    for i, (et, m, s) in enumerate(zip(etiketler, ortalamalar, sapmalar)):
        m, s = m or 0, s or 0
        x = sol + i * w + w * 0.18
        bw = w * 0.64
        p.append(f'<rect x="{x:.1f}" y="{y(m):.1f}" width="{bw:.1f}" height="{max(y(0)-y(m),0.5):.1f}" rx="4" fill="{renkler[i % len(renkler)]}"/>')
        cx = x + bw / 2
        if s:
            p.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y(m+s):.1f}" y2="{y(max(m-s,0)):.1f}" stroke="#1B2333" stroke-width="1.4"/>'
                     f'<line x1="{cx-6:.1f}" x2="{cx+6:.1f}" y1="{y(m+s):.1f}" y2="{y(m+s):.1f}" stroke="#1B2333" stroke-width="1.4"/>')
        if noktalar and noktalar[i]:
            for j, v in enumerate(noktalar[i]):
                p.append(f'<circle cx="{x + bw*(j+1)/(len(noktalar[i])+1):.1f}" cy="{y(v):.1f}" r="2.6" fill="#1B2333" opacity="0.5"/>')
        p.append(f'<text x="{cx:.1f}" y="{y(m+s)-7:.1f}" text-anchor="middle" font-size="11" font-weight="bold" fill="#1B2333">{_sayi(m)}</text>'
                 f'<text x="{cx:.1f}" y="{yukseklik-alt+18}" text-anchor="middle" font-size="11" fill="#1B2333">{et}</text>')
    p.append(f'<line x1="{sol}" x2="{genislik-15}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#9AA5B5"/></svg>')
    return "\n".join(p)


def svg_harita(sahip, toplam_blok, grup_siniri=32768, hucre=16, sutun=80, boy=9, renkler=None):
    """blok -> dosya grubu eslemesinden parcalanma haritasi cizer."""
    renkler = renkler or {}
    hucre_say = (toplam_blok + hucre - 1) // hucre
    satir = (hucre_say + sutun - 1) // sutun
    G, H = sutun * boy, satir * boy
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {G+20} {H+70}" width="{G+20}" height="{H+70}" font-family="Arial, sans-serif" font-size="12">',
         '<rect width="100%" height="100%" fill="white"/>']
    oncelik = {k: i for i, k in enumerate(renkler)}
    for h in range(hucre_say):
        say = {}
        for b in range(h * hucre, min((h + 1) * hucre, toplam_blok)):
            g = sahip.get(b)
            if g:
                say[g] = say.get(g, 0) + 1
        renk = "#FFFFFF"
        if say:
            en = max(say, key=lambda g: (say[g], -oncelik.get(g, 99)))
            renk = renkler.get(en, "#BDBDBD")
        x, y = 10 + (h % sutun) * boy, 10 + (h // sutun) * boy
        p.append(f'<rect x="{x}" y="{y}" width="{boy}" height="{boy}" fill="{renk}" stroke="#EEEEEE" stroke-width="0.5"/>')
    if grup_siniri < toplam_blok:
        h = grup_siniri // hucre
        x, y = 10 + (h % sutun) * boy, 10 + (h // sutun) * boy
        p.append(f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y+boy}" stroke="black" stroke-width="3"/>')
    lx, ly = 10, H + 32
    for ad, renk in list(renkler.items()) + [("bos / sistem alani", "#FFFFFF")]:
        p.append(f'<rect x="{lx}" y="{ly}" width="11" height="11" fill="{renk}" stroke="#999"/><text x="{lx+15}" y="{ly+10}">{ad}</text>')
        lx += 22 + len(ad) * 7
    p.append(f'<text x="10" y="{ly+28}" fill="#6C7A91">Her kare {hucre} blok. Siyah cizgi: blok grubu siniri ({grup_siniri}).</text></svg>')
    return "\n".join(p)


def grafik_kaydet(ad, svg):
    (GRAFIK / ad).write_text(svg, encoding="utf-8")
    return f"evidence/grafikler/{ad}"


# ------------------------------------------------------------------ DENEY 0: ortam
def deney0_ortam():
    """Sistem bilgisi ve arac surumlerini evidence/sistem_bilgisi.txt dosyasina yazar."""
    satirlar = [f"Tarih: {zaman()}"]
    for args in (["uname", "-a"], ["cat", "/etc/os-release"], ["python3", "--version"], ["nproc"], ["free", "-m"],
                 ["mke2fs", "-V"], ["debugfs", "-V"], ["tune2fs"], ["filefrag", "-V"], ["strace", "-V"], ["fio", "--version"]):
        kod, c = calistir(args, kontrol=False, sessiz=True)
        satirlar.append(f"$ {' '.join(args)}\n{c.strip()}\n")
    if Path("/proc/version").exists() and "microsoft" in Path("/proc/version").read_text().lower():
        satirlar.append("Sanallastirma: WSL2 (Windows Subsystem for Linux, Hyper-V tabanli hafif sanal makine)")
    araclar = {a: arac_var(a) for a in ["mkfs.ext4", "dumpe2fs", "debugfs", "tune2fs", "filefrag", "e2fsck", "stat", "strace", "fio"]}
    satirlar.append("Araclar: " + ", ".join(f"{k}={'var' if v else 'YOK'}" for k, v in araclar.items()))
    satirlar.append(f"Root yetkisi: {'evet' if kok_mu() else 'hayir'}")
    kanit_yaz("sistem_bilgisi.txt", "\n".join(satirlar) + "\n")
    gunluk("Deney 0 (ortam) tamamlandi")
    return {"araclar": araclar, "kok": kok_mu()}


# ------------------------------------------------------------------ DENEY 1: inode
def deney1_inode(tekrar=5):
    """Birden fazla dosyanin inode bilgileri, isim->inode->blok yolu, linkler ve silip yeniden olusturma."""
    kanit = "deney1_inode_ciktilari.txt"
    kanit_yaz(kanit, f"# Deney 1: Inode analizi ({zaman()})\n\n")
    disk_olustur(200, kanit=kanit)
    dosyalar = [("bos.txt", 0, None), ("merhaba.txt", None, "Merhaba, ben Rabia. Bu benim ext4 projem.\n".encode()),
                ("kucuk.txt", 100, None), ("orta.bin", 10 * 1024, None), ("buyuk.bin", 1024 * 1024, None)]
    for ad, boyut, icerik in dosyalar:
        dosya_yaz(MNT / ad, boyut or 0, icerik=icerik)
    os.sync()
    calistir(["debugfs", "-R", "ls -l /", str(IMG)], kanit=kanit)
    satirlar = []
    for ad, _, _ in dosyalar:
        b = inode_incele(ad)
        with open(EVIDENCE / kanit, "a", encoding="utf-8") as f:
            f.write(f"$ stat {ad}\n{b['stat_cikti']}\n$ debugfs -R 'stat <{b['inode']}>'\n{b['debugfs_cikti']}\n\n")
        e = b["debugfs"]["extents"]
        satirlar.append({"deney": "dosya_metadata", "tekrar": 1, "dosya": ad, "inode": b["inode"], "tur": b["tur"],
                         "boyut_bayt": b["boyut"], "izinler": b["izinler"], "uid": b["uid"], "gid": b["gid"],
                         "link_sayisi": b["link_sayisi"], "blok_512": b["blok_512"], "mtime": b["mtime"], "ctime": b["ctime"],
                         "extent_sayisi": len(e), "ilk_fiziksel_blok": e[0]["fiziksel"] if e else "", "not": ""})
    # isim -> inode -> blok yolu ve blogun dosya adi kullanilmadan okunmasi
    m = next(s for s in satirlar if s["dosya"] == "merhaba.txt")
    with open(IMG, "rb") as f:
        f.seek(int(m["ilk_fiziksel_blok"]) * BLOK)
        okunan = f.read(int(m["boyut_bayt"])).decode(errors="replace").strip()
    dogru = okunan == "Merhaba, ben Rabia. Bu benim ext4 projem."
    m["not"] = f"blok {m['ilk_fiziksel_blok']} dogrudan okundu: '{okunan}' ({'icerik ayni' if dogru else 'FARKLI'})"
    yol = {"dosya": "merhaba.txt", "inode": m["inode"], "blok": m["ilk_fiziksel_blok"], "okunan": okunan, "dogrulandi": dogru}
    # hard link / soft link
    os.link(MNT / "merhaba.txt", MNT / "sert_link.txt")
    os.symlink("merhaba.txt", MNT / "yumusak_link.txt")
    os.sync()
    calistir(["ls", "-li", str(MNT)], kanit=kanit)
    for ad in ["merhaba.txt", "sert_link.txt", "yumusak_link.txt"]:
        b = inode_incele(ad)
        satirlar.append({"deney": "link", "tekrar": 1, "dosya": ad, "inode": b["inode"], "tur": b["tur"], "boyut_bayt": b["boyut"],
                         "izinler": b["izinler"], "uid": b["uid"], "gid": b["gid"], "link_sayisi": b["link_sayisi"],
                         "blok_512": b["blok_512"], "mtime": b["mtime"], "ctime": b["ctime"],
                         "extent_sayisi": len(b["debugfs"]["extents"]), "ilk_fiziksel_blok": "",
                         "not": f"fast symlink -> {b['debugfs']['fast_link']}" if b["debugfs"]["fast_link"] else ""})
    os.unlink(MNT / "merhaba.txt")
    os.sync()
    sert = (MNT / "sert_link.txt").read_text().strip()
    try:
        (MNT / "yumusak_link.txt").read_text()
        yumusak = "okundu"
    except OSError as e:
        yumusak = f"kirik link: {e.strerror}"
    satirlar.append({"deney": "asil_isim_silindi", "tekrar": 1, "dosya": "sert_link.txt", "inode": os.stat(MNT / "sert_link.txt").st_ino,
                     "link_sayisi": os.stat(MNT / "sert_link.txt").st_nlink, "not": f"hard link okundu: '{sert}'; soft link: {yumusak}"})
    # silip yeniden olusturma: inode numarasi tekrar kullaniliyor mu?
    for r in range(1, tekrar + 1):
        hedef = MNT / f"dongu_{r}.bin"
        dosya_yaz(hedef, 4096)
        eski = os.stat(hedef).st_ino
        os.unlink(hedef)
        os.sync()
        yeni = MNT / f"yeni_{r}.bin"
        dosya_yaz(yeni, 4096)
        os.sync()
        yeni_ino = os.stat(yeni).st_ino
        satirlar.append({"deney": "sil_yeniden_olustur", "tekrar": r, "dosya": f"dongu_{r}.bin -> yeni_{r}.bin", "inode": yeni_ino,
                         "not": f"silinen inode {eski}, yeni dosyanin inode'u {yeni_ino}: {'AYNI numara tekrar kullanildi' if yeni_ino == eski else 'farkli numara'}"})
    calistir(["ls", "-li", str(MNT)], kanit=kanit)
    alanlar = ["deney", "tekrar", "dosya", "inode", "tur", "boyut_bayt", "izinler", "uid", "gid", "link_sayisi",
               "blok_512", "mtime", "ctime", "extent_sayisi", "ilk_fiziksel_blok", "not"]
    csv_yaz("inode_results.csv", satirlar, alanlar)
    tekrar_kullanim = sum(1 for s in satirlar if s["deney"] == "sil_yeniden_olustur" and "AYNI" in s["not"])
    ozet = {"yol": yol, "hard_link_okundu": sert, "soft_link": yumusak, "inode_tekrar_kullanimi": f"{tekrar_kullanim}/{tekrar}"}
    kanit_yaz("deney1_ozet.json", json.dumps(ozet, ensure_ascii=False, indent=2))
    gunluk(f"Deney 1 tamamlandi: {ozet}")
    return ozet


# ------------------------------------------------------------------ DENEY 2: extent ve parcalanma
def _delikli_disk():
    """Diski 64 KB dosyalarla doldurur, tek numaralilari siler: bos alan 64 KB deliklere bolunur."""
    (MNT / "kucuk").mkdir(exist_ok=True)
    i = 0
    blok = b"\0" * 65536
    while True:
        i += 1
        try:
            with open(MNT / "kucuk" / f"d{i}", "wb") as f:
                f.write(blok)
        except OSError as e:
            if e.errno == errno.ENOSPC:
                break
            raise
        if i > 100000:
            break
    os.sync()
    dolu = shutil.disk_usage(MNT)
    for j in range(1, i + 1, 2):
        try:
            (MNT / "kucuk" / f"d{j}").unlink()
        except FileNotFoundError:
            pass
    os.sync()
    bos = shutil.disk_usage(MNT)
    return {"dosya_sayisi": i - 1, "dolu_yuzde": round(100 * dolu.used / dolu.total), "delikli_yuzde": round(100 * bos.used / bos.total)}


def deney2_extent(tekrar=5):
    """Bitisik ve parcali yerlesim, extent listeleri, harita ve okuma suresi karsilastirmasi."""
    kanit = "deney2_extent_ciktilari.txt"
    kanit_yaz(kanit, f"# Deney 2: Extent analizi ({zaman()})\n\n")
    satirlar, ozet_satir = [], []

    def kaydet(senaryo, ad):
        r = extent_incele(ad)
        with open(EVIDENCE / kanit, "a", encoding="utf-8") as f:
            f.write(f"## {senaryo} / {ad}\n$ filefrag -v {ad}\n{r['cikti']}\n\n")
        for e in r["extents"]:
            satirlar.append({"senaryo": senaryo, "dosya": ad, "boyut_bayt": r["boyut"], "extent_sayisi": r["extent_sayisi"], **e})
        ozet_satir.append({"senaryo": senaryo, "dosya": ad, "boyut_bayt": r["boyut"], "extent_sayisi": r["extent_sayisi"],
                           "teorik_64KB": (r["boyut"] + 65535) // 65536 if senaryo == "parcali" else "",
                           "ilk_fiziksel_blok": r["extents"][0]["fiziksel_baslangic"] if r["extents"] else ""})
        return r

    # A) bitisik yerlesim
    disk_olustur(200, kanit=kanit)
    for ad, boyut in [("kucuk_4KB.bin", 4096), ("orta_1MB.bin", 1048576), ("buyuk_30MB.bin", 30 * 1048576)]:
        dosya_yaz(MNT / ad, boyut)
        kaydet("bitisik", ad)
    calistir(["debugfs", "-R", "ex /buyuk_30MB.bin", str(IMG)], kontrol=False, kanit=kanit)
    # B) parcali yerlesim
    disk_olustur(200, kanit=kanit)
    delik = _delikli_disk()
    for ad, boyut in [("buyuk1_30MB.bin", 30 * 1048576), ("buyuk2_20MB.bin", 20 * 1048576), ("orta_5MB.bin", 5 * 1048576)]:
        dosya_yaz(MNT / ad, boyut)
        kaydet("parcali", ad)
    calistir(["debugfs", "-R", "ex /buyuk1_30MB.bin", str(IMG)], kontrol=False, kanit=kanit)
    # harita
    sahip = {}
    for kok, _, dosyalar in os.walk(MNT):
        for ad in dosyalar:
            yol = Path(kok) / ad
            if yol.is_symlink():
                continue
            _, c = calistir(["filefrag", "-v", str(yol)], kontrol=False, sessiz=True)
            grup = ad if ad.endswith("MB.bin") else "kucuk (64 KB)"
            for e in filefrag_coz(c)["extents"]:
                for b in range(e["fiziksel_baslangic"], e["fiziksel_bitis"] + 1):
                    sahip[b] = grup
    bilgi = dosya_sistemi_bilgisi()
    grafik_kaydet("parcalanma_haritasi.svg", svg_harita(sahip, bilgi["blok_sayisi"], bilgi["grup_basina_blok"],
                  renkler={"buyuk1_30MB.bin": "#E63946", "buyuk2_20MB.bin": "#1D70F5", "orta_5MB.bin": "#2A9D8F", "kucuk (64 KB)": "#BDBDBD"}))
    tek_parca = sum(1 for kok, _, ds in os.walk(MNT / "kucuk") for _ in ds)
    # C) okuma suresi: bitisik ve parcali 30 MB dosya, her tekrarda yeni disk
    perf = []
    for r in range(1, tekrar + 1):
        for senaryo in ("bitisik", "parcali"):
            disk_olustur(200)
            if senaryo == "parcali":
                _delikli_disk()
            hedef = MNT / "test_30MB.bin"
            dosya_yaz(hedef, 30 * 1048576)
            ext = extent_incele("test_30MB.bin")["extent_sayisi"]
            onbellek_bosalt()
            t0 = time.perf_counter()
            with open(hedef, "rb") as f:
                while f.read(1048576):
                    pass
            ms = (time.perf_counter() - t0) * 1000
            perf.append({"deney": "deney2_extent", "test": f"okuma_30MB_{senaryo}", "tekrar": r, "deger": round(ms, 3), "birim": "ms",
                         "ek": f"extent_sayisi={ext}"})
            satirlar.append({"senaryo": f"okuma_{senaryo}", "dosya": "test_30MB.bin", "boyut_bayt": 30 * 1048576, "extent_sayisi": ext,
                             "no": r, "uzunluk_blok": "", "mantiksal_baslangic": "", "mantiksal_bitis": "",
                             "fiziksel_baslangic": "", "fiziksel_bitis": ""})
    _perf_kaydet("deney2", perf)
    csv_yaz("extent_results.csv", satirlar, ["senaryo", "dosya", "boyut_bayt", "extent_sayisi", "no", "mantiksal_baslangic",
                                             "mantiksal_bitis", "fiziksel_baslangic", "fiziksel_bitis", "uzunluk_blok"])
    csv_yaz("extent_summary.csv", ozet_satir, ["senaryo", "dosya", "boyut_bayt", "extent_sayisi", "teorik_64KB", "ilk_fiziksel_blok"])
    # grafik: extent sayisi ve okuma suresi
    ok = lambda s, k: [float(p["deger"]) for p in perf if p["test"] == f"okuma_30MB_{s}"]
    ex = lambda s: [int(x["extent_sayisi"]) for x in satirlar if x["senaryo"] == f"okuma_{s}"]
    grafik_kaydet("extent_okuma.svg", svg_cubuk("30 MB dosya: okuma suresi (n=%d)" % tekrar, ["Bitisik", "Parcali"],
                  [statistics.mean(ok("bitisik", 0)), statistics.mean(ok("parcali", 0))],
                  [istatistik(ok("bitisik", 0))["std_sapma"], istatistik(ok("parcali", 0))["std_sapma"]], "ms",
                  noktalar=[ok("bitisik", 0), ok("parcali", 0)]))
    grafik_kaydet("extent_sayisi.svg", svg_cubuk("30 MB dosya: extent sayisi (n=%d)" % tekrar, ["Bitisik", "Parcali"],
                  [statistics.mean(ex("bitisik")), statistics.mean(ex("parcali"))],
                  [istatistik(ex("bitisik"))["std_sapma"], istatistik(ex("parcali"))["std_sapma"]], "adet",
                  noktalar=[ex("bitisik"), ex("parcali")]))
    ozet = {"delikli_disk": delik, "kucuk_dosya_sayisi": tek_parca, "dosyalar": ozet_satir,
            "okuma_bitisik_ms": istatistik(ok("bitisik", 0)), "okuma_parcali_ms": istatistik(ok("parcali", 0)),
            "extent_bitisik": istatistik(ex("bitisik")), "extent_parcali": istatistik(ex("parcali"))}
    kanit_yaz("deney2_ozet.json", json.dumps(ozet, ensure_ascii=False, indent=2))
    gunluk("Deney 2 tamamlandi")
    return ozet


# ------------------------------------------------------------------ DENEY 3: journal
JOURNAL_MODLARI = [("ordered", True, "ordered"), ("writeback", True, "writeback"), ("journal", True, "journal"), ("journal_yok", False, None)]


def deney3_journal(tekrar=5):
    """Journal yapilandirmasi (dumpe2fs, tune2fs, debugfs) ve farkli gunlukleme modlarinin karsilastirmasi."""
    kanit = "deney3_journal_ciktilari.txt"
    kanit_yaz(kanit, f"# Deney 3: Journal analizi ({zaman()})\n\n")
    disk_olustur(200, kanit=kanit)
    for i in range(200):
        dosya_yaz(MNT / f"j{i}.txt", 4096)
    os.sync()
    _, h = calistir(["dumpe2fs", "-h", str(IMG)], kanit=kanit)
    calistir(["tune2fs", "-l", str(IMG)], kanit=kanit)
    calistir(["debugfs", "-R", "stat <8>", str(IMG)], kanit=kanit)
    _, ld = calistir(["debugfs", "-R", "logdump", str(IMG)], kontrol=False)
    kanit_yaz("deney3_logdump.txt", ld)
    d = dumpe2fs_coz(h)
    yapilandirma = {k: d.get(k, "") for k in ["Journal inode", "Journal backup", "Journal features", "Total journal size",
                                               "Total journal blocks", "Max transaction length", "Fast commit length",
                                               "Journal sequence", "Journal start", "Journal checksum type", "Filesystem features"]}
    yapilandirma["logdump_islem_sayisi"] = len(re.findall(r"commit block", ld))
    yapilandirma["logdump_ornek"] = re.findall(r"^Found expected sequence.*$", ld, re.M)[:8]
    kanit_yaz("deney3_journal_yapilandirma.json", json.dumps(yapilandirma, ensure_ascii=False, indent=2))
    ayir()
    satirlar = []
    for ad, journal, mod in JOURNAL_MODLARI:
        for r in range(1, tekrar + 1):
            disk_olustur(200, journal=journal, mod=mod)
            secenek = next((l for l in Path("/proc/mounts").read_text().splitlines() if str(MNT) in l), "")
            t0 = time.perf_counter()
            for i in range(200):
                dosya_yaz(MNT / f"k{i}.bin", 4096, fsync=True)
            kucuk = (time.perf_counter() - t0) * 1000
            t0 = time.perf_counter()
            dosya_yaz(MNT / "buyuk_20MB.bin", 20 * 1048576, fsync=True)
            buyuk = (time.perf_counter() - t0) * 1000
            satirlar.append({"mod": ad, "tekrar": r, "kucuk_200x4KB_fsync_ms": round(kucuk, 3), "buyuk_20MB_fsync_ms": round(buyuk, 3),
                             "baglama_secenekleri": secenek.split()[3] if secenek else ""})
            ayir()
    csv_yaz("journal_results.csv", satirlar, ["mod", "tekrar", "kucuk_200x4KB_fsync_ms", "buyuk_20MB_fsync_ms", "baglama_secenekleri"])
    ozet = {"yapilandirma": yapilandirma, "modlar": {}}
    for ad, _, _ in JOURNAL_MODLARI:
        r = [s for s in satirlar if s["mod"] == ad]
        ozet["modlar"][ad] = {"kucuk": istatistik([s["kucuk_200x4KB_fsync_ms"] for s in r]),
                              "buyuk": istatistik([s["buyuk_20MB_fsync_ms"] for s in r])}
    adlar = [a for a, _, _ in JOURNAL_MODLARI]
    for anahtar, baslik in [("kucuk", "200 x 4 KB yazma + fsync"), ("buyuk", "20 MB yazma + fsync")]:
        grafik_kaydet(f"journal_{anahtar}.svg", svg_cubuk(f"Journal modlari: {baslik} (n={tekrar})", adlar,
                      [ozet["modlar"][a][anahtar]["ortalama"] for a in adlar], [ozet["modlar"][a][anahtar]["std_sapma"] for a in adlar], "ms",
                      noktalar=[[s[f"{anahtar}_200x4KB_fsync_ms" if anahtar == "kucuk" else "buyuk_20MB_fsync_ms"] for s in satirlar if s["mod"] == a] for a in adlar]))
    kanit_yaz("deney3_ozet.json", json.dumps(ozet, ensure_ascii=False, indent=2))
    gunluk("Deney 3 tamamlandi")
    return ozet


# ------------------------------------------------------------------ DENEY 4: performans
PERF_ALANLAR = ["deney", "test", "tekrar", "deger", "birim", "ek"]


def _perf_kaydet(kaynak, satirlar):
    """Her deneyin performans satirlarini ayri tutar, performance_results.csv'yi birlestirir."""
    csv_yaz(f"_perf_{kaynak}.csv", satirlar, PERF_ALANLAR)
    tum = csv_oku("_perf_deney4.csv") + csv_oku("_perf_deney2.csv")
    csv_yaz("performance_results.csv", tum, PERF_ALANLAR)
    ozet = []
    for test in dict.fromkeys(s["test"] for s in tum):
        r = [s for s in tum if s["test"] == test]
        ozet.append({"test": test, **istatistik([s["deger"] for s in r]), "birim": r[0]["birim"]})
    csv_yaz("performance_summary.csv", ozet, ["test", "n", "ortalama", "std_sapma", "min", "max", "birim"])
    return ozet


def deney4_performans(tekrar=5, dosya_sayisi=500):
    """Dosya olusturma, yazma, okuma, fsync ve metadata erisim sureleri (her biri tekrar kez)."""
    satirlar = []
    for r in range(1, tekrar + 1):
        disk_olustur(200)
        d = MNT / "perf"
        d.mkdir()
        t0 = time.perf_counter()
        for i in range(dosya_sayisi):
            os.close(os.open(d / f"f{i}", os.O_CREAT | os.O_WRONLY, 0o644))
        os.sync()
        olus = (time.perf_counter() - t0) * 1000
        onbellek_bosalt()
        t0 = time.perf_counter()
        for i in range(dosya_sayisi):
            os.stat(d / f"f{i}")
        meta = (time.perf_counter() - t0) * 1000
        t0 = time.perf_counter()
        dosya_yaz(MNT / "yaz_30MB.bin", 30 * 1048576, fsync=True)
        yaz = (time.perf_counter() - t0) * 1000
        onbellek_bosalt()
        t0 = time.perf_counter()
        with open(MNT / "yaz_30MB.bin", "rb") as f:
            while f.read(1048576):
                pass
        oku = (time.perf_counter() - t0) * 1000
        gec = []
        fd = os.open(MNT / "fsync.bin", os.O_CREAT | os.O_WRONLY, 0o644)
        for i in range(100):
            os.write(fd, b"x" * 4096)
            t0 = time.perf_counter()
            os.fsync(fd)
            gec.append((time.perf_counter() - t0) * 1000)
        os.close(fd)
        for test, deger, birim, ek in [
                (f"dosya_olusturma_{dosya_sayisi}", olus, "ms", f"dosya_basina={olus/dosya_sayisi*1000:.1f} us"),
                (f"metadata_stat_{dosya_sayisi}_soguk", meta, "ms", f"dosya_basina={meta/dosya_sayisi*1000:.1f} us"),
                ("yazma_30MB_fsync", yaz, "ms", f"hiz={30/(yaz/1000):.1f} MB/s"),
                ("okuma_30MB_soguk", oku, "ms", f"hiz={30/(oku/1000):.1f} MB/s"),
                ("fsync_gecikmesi_4KB", statistics.mean(gec), "ms", f"100 fsync, min={min(gec):.3f} max={max(gec):.3f}")]:
            satirlar.append({"deney": "deney4_performans", "test": test, "tekrar": r, "deger": round(deger, 3), "birim": birim, "ek": ek})
        ayir()
    ozet = _perf_kaydet("deney4", satirlar)
    for t in [o for o in ozet if o["test"] in {s["test"] for s in satirlar}]:
        vals = [float(s["deger"]) for s in satirlar if s["test"] == t["test"]]
        grafik_kaydet(f"perf_{t['test']}.svg", svg_cubuk(f"{t['test']} (n={t['n']})", [f"T{i+1}" for i in range(len(vals))],
                      vals, [0] * len(vals), t["birim"], renkler=["#1D70F5"]))
    # strace / fio kaniti (araclar yoksa durum acikca yazilir)
    _strace_fio()
    gunluk("Deney 4 tamamlandi")
    return {"ozet": ozet}


def _strace_fio():
    disk_olustur(200)
    if arac_var("strace"):
        kod_py = f"import os\nfd=os.open('{MNT}/strace.bin',os.O_CREAT|os.O_WRONLY,0o644)\nos.write(fd,b'x'*4096)\nos.fsync(fd)\nos.close(fd)\nos.stat('{MNT}/strace.bin')\nos.unlink('{MNT}/strace.bin')\n"
        calistir(["strace", "-f", "-e", "trace=openat,write,fsync,close,newfstatat,statx,unlink,unlinkat", "-o",
                  str(EVIDENCE / "strace_dosya_islemleri.txt"), "python3", "-c", kod_py], kontrol=False)
        calistir(["strace", "-c", "-f", "-o", str(EVIDENCE / "strace_ozet.txt"), "python3", "-c", kod_py], kontrol=False)
    else:
        kanit_yaz("strace_YOK.txt", "strace bu sistemde kurulu degil (sudo apt install strace). Sistem cagrisi izi bu yuzden alinamadi.\n")
    if arac_var("fio"):
        calistir(["fio", "--name=fsync4k", f"--filename={MNT}/fio.dat", "--size=16M", "--bs=4k", "--rw=write", "--fsync=1",
                  "--output-format=normal"], kontrol=False, kanit="fio_ciktisi.txt")
    else:
        kanit_yaz("fio_YOK.txt", "fio bu sistemde kurulu degil (sudo apt install fio). Olcumler Python (time.perf_counter) ile yapildi.\n")
    ayir()


# ------------------------------------------------------------------ DENEY 5: hata ve dayaniklilik
def _yazici(dur, hata):
    i = 0
    try:
        while not dur.is_set():
            i += 1
            with open(MNT / f"k{i % 3000}.txt", "w") as f:
                f.write(f"kayit {i}\n")
            if i % 50 == 0:
                os.sync()
    except OSError as e:
        hata.append(str(e))


def deney5_hata(tekrar=5):
    """Elektrik kesintisi (yazma sirasinda imaj kopyasi), surecin oldurulmesi ve dolan disk testleri."""
    kanit = "deney5_hata_ciktilari.txt"
    kanit_yaz(kanit, f"# Deney 5: Hata ve dayaniklilik ({zaman()})\n\n")
    satirlar = []
    kesinti = CALISMA / "kesinti.img"
    for r in range(1, tekrar + 1):
        # (a) elektrik kesintisi: yazma surerken imajin anlik kopyasi
        disk_olustur(100)
        if r == 1:
            yedekle("deney5_oncesi")
        dur, hata = threading.Event(), []
        t = threading.Thread(target=_yazici, args=(dur, hata))
        t.start()
        time.sleep(1.5)
        shutil.copyfile(IMG, kesinti)
        dur.set()
        t.join()
        _, h = calistir(["dumpe2fs", "-h", str(kesinti)], sessiz=True)
        needs = "needs_recovery" in h
        _, ld = calistir(["debugfs", "-R", "logdump", str(kesinti)], kontrol=False, sessiz=True)
        islem = len(re.findall(r"commit block", ld))
        kod1, c1 = calistir(["e2fsck", "-fy", str(kesinti)], kontrol=False, kanit=kanit if r == 1 else None)
        kod2, _ = calistir(["e2fsck", "-fn", str(kesinti)], kontrol=False)
        _, ls = calistir(["debugfs", "-R", "ls /", str(kesinti)], kontrol=False, sessiz=True)
        dosya = len(re.findall(r"\bk\d+\.txt", ls))
        if r == 1:
            kanit_yaz("deney5_kesinti_logdump.txt", ld)
        satirlar.append({"test": "elektrik_kesintisi", "tekrar": r, "needs_recovery": needs, "journal_islem_sayisi": islem,
                         "recovering_journal": "recovering journal" in c1, "e2fsck_1_kod": kod1, "e2fsck_2_kod": kod2,
                         "kurtarilan_dosya": dosya, "sonuc": "tutarli" if kod2 == 0 else "TUTARSIZ"})
        ayir()
        # (b) surecin beklenmedik sonlanmasi: yazan surec kill -9
        disk_olustur(100)
        hedef = MNT / "yarim.bin"
        p = subprocess.Popen(["python3", "-c", f"f=open('{hedef}','wb')\nimport time\nfor i in range(80):\n f.write(b'x'*1048576); f.flush(); time.sleep(0.01)\n"])
        time.sleep(0.35)
        p.kill()
        p.wait()
        os.sync()
        boyut = hedef.stat().st_size if hedef.exists() else 0
        ayir()
        kod, c = calistir(["e2fsck", "-fn", str(IMG)], kontrol=False, kanit=kanit if r == 1 else None)
        satirlar.append({"test": "surec_olduruldu_kill9", "tekrar": r, "kalan_boyut_MB": round(boyut / 1048576, 1),
                         "e2fsck_2_kod": kod, "sonuc": "tutarli" if kod == 0 else "TUTARSIZ"})
        # (c) dolan disk
        baglan()
        enospc, sonra = False, False
        try:
            dosya_yaz(MNT / "dev.bin", 200 * 1048576)
        except OSError as e:
            enospc = e.errno == errno.ENOSPC
        try:
            dosya_yaz(MNT / "yeni.bin", 1048576)
            kucuk_yazildi = True
        except OSError:
            kucuk_yazildi = False
        (MNT / "dev.bin").unlink(missing_ok=True)
        os.sync()
        try:
            dosya_yaz(MNT / "yeni.bin", 1048576)
            sonra = True
        except OSError:
            sonra = False
        if r == 1:
            yedekle("deney5_sonrasi")
        ayir()
        kod, _ = calistir(["e2fsck", "-fn", str(IMG)], kontrol=False)
        satirlar.append({"test": "dolan_disk", "tekrar": r, "enospc_alindi": enospc, "doluyken_1MB_yazildi": kucuk_yazildi,
                         "yer_acilinca_yazildi": sonra, "e2fsck_2_kod": kod, "sonuc": "tutarli" if kod == 0 else "TUTARSIZ"})
    kesinti.unlink(missing_ok=True)
    kod, dm = calistir(["dmesg"], kontrol=False, sessiz=True)
    kanit_yaz("sistem_gunlugu_dmesg.txt", "\n".join(l for l in dm.splitlines() if re.search(r"EXT4|loop|jbd2", l))[-20000:] or
              "dmesg okunamadi ya da ilgili satir yok.\n")
    alanlar = ["test", "tekrar", "needs_recovery", "journal_islem_sayisi", "recovering_journal", "e2fsck_1_kod", "e2fsck_2_kod",
               "kurtarilan_dosya", "kalan_boyut_MB", "enospc_alindi", "doluyken_1MB_yazildi", "yer_acilinca_yazildi", "sonuc"]
    csv_yaz("error_tests.csv", satirlar, alanlar)
    ozet = {}
    for t in ["elektrik_kesintisi", "surec_olduruldu_kill9", "dolan_disk"]:
        r = [s for s in satirlar if s["test"] == t]
        ozet[t] = {"tekrar": len(r), "tutarli": sum(1 for s in r if s["sonuc"] == "tutarli")}
    k = [s for s in satirlar if s["test"] == "elektrik_kesintisi"]
    ozet["elektrik_kesintisi"].update({"needs_recovery": sum(1 for s in k if s["needs_recovery"]),
                                       "recovering_journal": sum(1 for s in k if s["recovering_journal"]),
                                       "kurtarilan_dosya": [s["kurtarilan_dosya"] for s in k]})
    kanit_yaz("deney5_ozet.json", json.dumps(ozet, ensure_ascii=False, indent=2))
    gunluk(f"Deney 5 tamamlandi: {ozet}")
    return ozet


DENEYLER = {"0": deney0_ortam, "1": deney1_inode, "2": deney2_extent, "3": deney3_journal, "4": deney4_performans, "5": deney5_hata}


def disk_bilgisi_kaydet():
    """Dashboard icin son disk bilgisini kanit olarak saklar."""
    if IMG.exists():
        kanit_yaz("dashboard_disk_bilgisi.json", json.dumps(dosya_sistemi_bilgisi(), ensure_ascii=False, indent=2))
