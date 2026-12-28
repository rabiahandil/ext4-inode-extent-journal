# EXT4 Explorer – Inode, Extent & Journal Analyzer

Linux'un **ext4** dosya sisteminin iç yapısını (inode, extent, jbd2 journal) gerçek araç çıktılarıyla inceleyen yerel bir web uygulaması ve beş deney.

**BMU1301 İşletim Sistemleri · Dönem Projesi No 001 · Bitlis Eren Üniversitesi · 2026–2027 Güz**
Rabia HANDİL

![Dashboard](1-Kod/screenshots/01_dashboard.png)

## Ne yapıyor?

Uygulama 200 MB'lık bir disk görüntüsünü `mkfs.ext4` ile biçimlendirip döngü aygıtıyla bağlar. Böylece bilgisayarın asıl diskine dokunulmaz. Ardından `debugfs`, `dumpe2fs`, `tune2fs`, `filefrag`, `stat` ve `e2fsck` gibi araçları çalıştırır ve sonuçları altı sekmede gösterir. Sağdaki panelde arka planda çalıştırılan her komut ve çıktısı görünür.

| Sekme | İçerik |
|---|---|
| **Dashboard** | Blok ve inode sayıları, journal yapılandırması, dosya sistemi özellikleri, blok grupları |
| **Inode Analyzer** | Dosya oluşturma ve inceleme; isim → inode → extent → blok zinciri; hard/soft link |
| **Extent Visualizer** | `filefrag -v` extent tablosu, bitişik/parçalı yerleşim, parçalanma haritası |
| **Journal Analyzer** | Journal yapısı, `logdump`, journal kiplerinin karşılaştırması, hata testleri |
| **Performance Tests** | 5 tekrarlı ölçümler (ortalama, std. sapma, min, maks) |
| **Reports** | CSV sonuçları, kanıt dosyaları, grafikler, HTML rapor |

<p>
<img src="1-Kod/screenshots/03_inode_analyzer.png" width="49%" alt="Inode Analyzer">
<img src="1-Kod/screenshots/05_extent_grafik_harita.png" width="49%" alt="Extent Visualizer">
</p>

## Deneyler ve sonuçlar

Deneyler Windows 11 üzerindeki WSL2'de, Ubuntu 26.04.1 (Linux 6.6.87.2, e2fsprogs 1.47.2) ile yapıldı. Her ölçüm 5 kez tekrarlandı.

| Deney | Bulgu |
|---|---|
| **1 · Inode** | `merhaba.txt` → inode 14 → extent `(0):7364` → blok 7364. Blok, dosya adı kullanılmadan görüntüden okundu ve içerik aynı çıktı. Hard link aynı inode'u paylaşıyor (link sayısı 2); soft link ayrı inode (18), 11 B, fast symlink. Silinen inode numarası 5/5 yeniden kullanıldı. |
| **2 · Extent** | 30 MB'lık dosya: boş diskte **1 extent**, 64 KB delikli diskte **464,4 ± 9,1 extent**. Soğuk okuma 44,6 ± 22,1 ms'den 268,7 ± 85,2 ms'ye çıktı (yaklaşık 6 kat). |
| **3 · Journal** | Journal: inode 8, 16 MB, crc32c. 20 MB yazma + fsync: ordered 33,0 ms, writeback 30,6 ms, **data=journal 854,6 ms**, journal'sız 25,0 ms. |
| **4 · Performans** | 500 dosya oluşturma 18,0 ms; 500 dosyada soğuk `stat` 3,9 ms; 30 MB yazma + fsync 37,5 ms; 4 KB fsync 6,8 ms. fio ile 4 KB yazma + fsync: 225 IOPS, fsync başına 4,4 ms. |
| **5 · Dayanıklılık** | Yazma sırasında alınan 5 kesinti kopyasının 5'inde `needs_recovery`; `e2fsck` journal'ı kurtardı, ikinci denetim temiz. `kill -9` ve dolan disk (ENOSPC) testleri 5/5 tutarlı. |

Ayrıntılı sonuçlar `1-Kod/results/` (CSV) ve `1-Kod/evidence/` (komut çıktıları, grafikler, günlük) klasörlerindedir.

## Çalıştırma

Ubuntu'da (WSL2 ya da sanal makine), Linux'un kendi dosya sisteminde çalıştırın (örn. `~/1-Kod`):

```bash
cd 1-Kod
sudo bash scripts/kurulum.sh             # araç kontrolü (e2fsprogs, python3; isteğe bağlı strace, fio)
sudo bash scripts/hepsini_calistir.sh    # Deney 0–5, her biri 5 tekrar -> results/, evidence/
sudo python3 app/app.py                  # http://localhost:8080
python3 -m unittest discover -s tests    # birim testleri (root gerekmez)
```

Yalnızca Python 3 standart kütüphanesi kullanılır; `pip` ile kurulacak paket yoktur. Disk bağlama ve önbellek boşaltma root gerektirir. Sunucu yalnızca `127.0.0.1` adresini dinler; komutlar kabuk kullanılmadan çalıştırılır. Ayrıntılar: [1-Kod/BENIOKU.md](1-Kod/BENIOKU.md).

## Depo yapısı

```
1-Kod/
  app/          web uygulaması (app.py + static/)
  scripts/      ext4lib.py (deneyler, çözümleyiciler), deney.py, grafik_yeniden.py, kurulum ve çalıştırma betikleri
  tests/        birim testleri
  results/      ölçüm sonuçları (CSV)
  evidence/     komut çıktıları, sistem bilgisi, logdump, e2fsck, strace, fio, grafikler
  screenshots/  uygulamanın ekran görüntüleri
2-Rapor/        proje raporu (PDF)
3-Sunum/        sunum (PPTX, PDF)
```

## Kaynaklar

- The Linux Kernel Documentation, [ext4 Data Structures and Algorithms](https://docs.kernel.org/filesystems/ext4/)
- The Linux Kernel Documentation, [Fiemap Ioctl](https://docs.kernel.org/filesystems/fiemap.html)
- e2fsprogs kılavuz sayfaları: debugfs(8), dumpe2fs(8), tune2fs(8), e2fsck(8), filefrag(8), mke2fs(8)
- A. Mathur vd., "The new ext4 filesystem: current status and future plans", Linux Symposium, 2007
