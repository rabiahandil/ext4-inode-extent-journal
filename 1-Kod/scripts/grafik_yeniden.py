"""results/ klasorundeki CSV'lerden grafikleri yeniden cizer (deney tekrar CALISTIRILMAZ, root gerekmez).
Kullanim:  python3 scripts/grafik_yeniden.py
Parcalanma haritasi diskin o anki durumundan cizildigi icin burada yeniden uretilmez.
"""
import statistics
import ext4lib as L


def sayilar(satirlar, test):
    return [float(s["deger"]) for s in satirlar if s["test"] == test]


def main():
    d2 = L.csv_oku("_perf_deney2.csv")
    if d2:
        ok = {k: sayilar(d2, f"okuma_30MB_{k}") for k in ("bitisik", "parcali")}
        ex = {k: [int(s["ek"].split("=")[1]) for s in d2 if s["test"] == f"okuma_30MB_{k}"] for k in ("bitisik", "parcali")}
        n = len(ok["bitisik"])
        L.grafik_kaydet("extent_okuma.svg", L.svg_cubuk(f"30 MB dosya: okuma suresi (n={n})", ["Bitisik", "Parcali"],
                        [statistics.mean(ok[k]) for k in ok], [L.istatistik(ok[k])["std_sapma"] for k in ok], "ms",
                        noktalar=[ok["bitisik"], ok["parcali"]]))
        L.grafik_kaydet("extent_sayisi.svg", L.svg_cubuk(f"30 MB dosya: extent sayisi (n={n})", ["Bitisik", "Parcali"],
                        [statistics.mean(ex[k]) for k in ex], [L.istatistik(ex[k])["std_sapma"] for k in ex], "adet",
                        noktalar=[ex["bitisik"], ex["parcali"]]))
    j = L.csv_oku("journal_results.csv")
    if j:
        modlar = list(dict.fromkeys(s["mod"] for s in j))
        for anahtar, sutun, baslik in [("kucuk", "kucuk_200x4KB_fsync_ms", "200 x 4 KB yazma + fsync"),
                                       ("buyuk", "buyuk_20MB_fsync_ms", "20 MB yazma + fsync")]:
            v = {m: [float(s[sutun]) for s in j if s["mod"] == m] for m in modlar}
            L.grafik_kaydet(f"journal_{anahtar}.svg", L.svg_cubuk(f"Journal modlari: {baslik} (n={len(v[modlar[0]])})", modlar,
                            [statistics.mean(v[m]) for m in modlar], [L.istatistik(v[m])["std_sapma"] for m in modlar], "ms",
                            noktalar=[v[m] for m in modlar]))
    d4 = L.csv_oku("_perf_deney4.csv")
    for test in dict.fromkeys(s["test"] for s in d4):
        vals = sayilar(d4, test)
        birim = next(s["birim"] for s in d4 if s["test"] == test)
        L.grafik_kaydet(f"perf_{test}.svg", L.svg_cubuk(f"{test} (n={len(vals)})", [f"T{i+1}" for i in range(len(vals))],
                        vals, [0] * len(vals), birim, renkler=["#1D70F5"]))
    print("Grafikler yeniden cizildi:", L.GRAFIK)


if __name__ == "__main__":
    main()
