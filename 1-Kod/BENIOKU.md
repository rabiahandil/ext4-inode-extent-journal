# EXT4 Explorer – Inode, Extent & Journal Analyzer

**BMU1301 İşletim Sistemleri · Dönem Projesi No 001 · ext4'ün İçi: Inode, Extent ve Journal**
Öğrenci: Rabia HANDİL (24080410008) · Ders sorumlusu: Dr. Öğr. Üyesi Davut ARI · 2026–2027 Güz

Bu proje, Linux'un ext4 dosya sisteminin iç yapısını **gerçek bir ext4 disk görüntüsü** üzerinde inceleyen bir web uygulaması ve beş deneyden oluşur. Bütün sonuçlar gerçekten çalıştırılan komutlardan üretilir ve `results/` ile `evidence/` klasörlerine kaydedilir. Bilgisayarın gerçek diskine dokunulmaz.

## 1. Klasör yapısı

```
1-Kod/
├── app/                 web uygulaması (app.py + static/index.html, app.js, style.css)
├── scripts/
│   ├── ext4lib.py       çekirdek kütüphane: disk yönetimi, araçları güvenli çalıştırma, çözümleyiciler, 5 deney
│   ├── deney.py         deneyleri komut satırından çalıştırır
│   ├── grafik_yeniden.py grafikleri results/ CSV'lerinden yeniden çizer
│   ├── hepsini_calistir.sh
│   └── kurulum.sh       araç kontrolü ve isteğe bağlı kurulum
├── tests/               birim testleri (root gerekmez)
├── results/             ölçüm sonuçları (CSV)
├── evidence/            komut çıktıları, sistem bilgisi, logdump, e2fsck çıktıları, grafikler, deney günlüğü
├── screenshots/         uygulamanın gerçek ekran görüntüleri
├── requirements.txt     (ek Python paketi yok)
├── README.md            kısa İngilizce açıklama
└── BENIOKU.md           bu dosya
```
`calisma/` klasörü (disk görüntüleri ve yedekleri) çalışma sırasında oluşur ve **teslim paketine konmaz.**

## 2. Ortam ve kurulum

| | |
|---|---|
| İşletim sistemi | Ubuntu 26.04.1 LTS, WSL2 (Windows 11 üzerinde Hyper-V tabanlı hafif sanal makine) |
| Araçlar | e2fsprogs 1.47.2: `mkfs.ext4`, `dumpe2fs`, `debugfs`, `tune2fs`, `e2fsck`, `filefrag`; coreutils `stat` |
| Dil | Python 3 (yalnızca standart kütüphane), Bash, HTML/CSS/JavaScript |
| İsteğe bağlı | `strace` 6.x, `fio` 3.41: kuruluysa Deney 4 sistem çağrısı izini ve fio ölçümünü de alır; kurulu değilse bunu `evidence/strace_YOK.txt`, `fio_YOK.txt` dosyalarına yazar |

```bash
sudo bash scripts/kurulum.sh        # araçları kontrol eder, eksikleri kurmayı dener (internet gerekir)
```
Proje Linux'un kendi dosya sisteminde çalıştırılmalıdır (örn. `~/1-Kod`), Windows klasöründe (`/mnt/c/...`) değil.

**Flask hakkında:** Ödev metni "Flask veya uygun bir hafif Python web arayüzü" diyor. Kullandığımız ortamda paket kurulumu (`apt`) ağ sorunu nedeniyle güvenilir değildi; bu yüzden ek paket gerektirmeyen standart kütüphane `http.server` (ThreadingHTTPServer) kullanıldı.

## 3. Çalıştırma

```bash
cd ~/1-Kod
sudo bash scripts/hepsini_calistir.sh      # Deney 0–5, her biri 5 tekrar (~2–5 dk)
sudo python3 app/app.py                    # tarayıcıda: http://localhost:8080
python3 -m unittest discover -s tests -v   # birim testleri
```
Tek bir deney: `sudo python3 scripts/deney.py 3` · Tekrar sayısı: `sudo python3 scripts/deney.py 4 --tekrar 10`

### Root yetkisi gereken ve gerekmeyen işlemler

| İşlem | Root? | Neden |
|---|---|---|
| Disk görüntüsü oluşturma, `mkfs.ext4` (dosya üzerinde) | Hayır | Normal bir dosyaya yazılır |
| `dumpe2fs`, `debugfs`, `tune2fs -l`, `e2fsck -n` (görüntü dosyası üzerinde) | Hayır | Görüntü dosyası okunur |
| `mount -o loop` / `umount` | **Evet** | Döngü aygıtı bağlamak çekirdek işlemidir |
| `/proc/sys/vm/drop_caches` | **Evet** | Soğuk okuma ölçümü için sayfa önbelleğini boşaltmak |
| Uygulamayı açmak | Kayıtlı sonuçları görmek için hayır; deney başlatmak için **evet** | Deneyler disk bağlar |

## 4. Uygulama (EXT4 Explorer)

Sunucu yalnızca `127.0.0.1` adresini dinler. Altı sekme:

1. **Dashboard:** görüntü boyutu, blok boyutu, toplam/boş/kullanılan blok ve inode, journal yapılandırması, dosya sistemi özellikleri, blok grupları, deneylerin özet sonuçları.
2. **Inode Analyzer:** diskteki bir dosyayı seçme ya da yeni dosya oluşturma; `stat` ve `debugfs stat` ile inode numarası, tür, izinler, sahip, boyut, link sayısı, zaman damgaları ve extent'ler; isim → inode → extent → blok zinciri; Deney 1 sonuçları.
3. **Extent Visualizer:** `filefrag -v` ile her extent'in mantıksal başlangıcı, fiziksel başlangıcı ve uzunluğu; dosyanın diskteki yerleşim çubuğu; bitişik/parçalı karşılaştırması, parçalanma haritası (Deney 2).
4. **Journal Analyzer:** `dumpe2fs`/`tune2fs`/`debugfs` ile journal yapılandırması ve logdump; ordered/writeback/journal/journal'sız karşılaştırması (Deney 3); kesinti, süreç öldürme ve dolan disk testleri (Deney 5).
5. **Performance Tests:** dosya oluşturma, metadata erişimi, yazma, okuma ve fsync ölçümleri; ortalama, standart sapma, min, maks, birim (Deney 4).
6. **Reports:** CSV'leri indirme, kanıt dosyaları, grafikler, tek dosyalık HTML rapor (tarayıcıda Yazdır → PDF).

Sağdaki **"Çalıştırılan komutlar"** paneli uygulamanın arka planda çalıştırdığı gerçek komutları ve çıktılarını gösterir. Gerçek veri yoksa ("Bu deney henüz çalıştırılmadı") bu açıkça yazılır; uygulama hazır ya da uydurma sonuç göstermez.

## 5. Deneyler ve çıktılar

| Deney | Ne yapılır | Sonuç dosyaları |
|---|---|---|
| 0 · Ortam | Sistem bilgisi, araç sürümleri, root durumu | `evidence/sistem_bilgisi.txt` |
| 1 · Inode | 5 farklı boyutta dosya; `stat` + `debugfs stat`; isim→inode→blok yolu ve bloğun dosya adı kullanılmadan okunması; hard/soft link; asıl ad silinince davranış; 5 kez sil-yeniden oluştur ile inode numarasının yeniden kullanımı | `results/inode_results.csv`, `evidence/deney1_*` |
| 2 · Extent | Bitişik yerleşim (4 KB, 1 MB, 30 MB); 64 KB deliklerle parçalı yerleşim (30, 20, 5 MB); `filefrag -v`, `debugfs ex`; parçalanma haritası; 30 MB dosyanın bitişik/parçalı soğuk okuma süresi (5 tekrar) | `results/extent_results.csv`, `extent_summary.csv`, `evidence/grafikler/` |
| 3 · Journal | `dumpe2fs -h`, `tune2fs -l`, `debugfs stat <8>`, `logdump`; data=ordered / writeback / journal ve journal'sız diskte 200×4 KB+fsync ile 20 MB+fsync süreleri (her mod 5 tekrar, her tekrarda yeni disk) | `results/journal_results.csv`, `evidence/deney3_*` |
| 4 · Performans | 500 dosya oluşturma, 500 dosyada soğuk `stat`, 30 MB yazma+fsync, 30 MB soğuk okuma, 4 KB fsync gecikmesi (5 tekrar); strace ile sistem çağrısı izi, fio ile 4 KB yazma + fsync ölçümü | `results/performance_results.csv`, `performance_summary.csv`, `evidence/strace_*.txt`, `fio_ciktisi.txt` |
| 5 · Hata ve dayanıklılık | (a) yazma sürerken görüntünün anlık kopyası (elektrik kesintisi) → `needs_recovery`, logdump, `e2fsck` ile journal kurtarma, ikinci denetim; (b) yazan sürecin `kill -9` ile öldürülmesi → `e2fsck`; (c) dolan disk → ENOSPC ve tutarlılık; deney öncesi/sonrası görüntü yedekleri; `dmesg` | `results/error_tests.csv`, `evidence/deney5_*`, `sistem_gunlugu_dmesg.txt` |

Grafikler `python3 scripts/grafik_yeniden.py` ile `results/` CSV'lerinden yeniden çizilebilir (deney tekrar çalışmaz). Teslimdeki grafikler, sayı biçimi (1.23e+03 yerine 1230) düzeltildikten sonra aynı CSV'lerden bu betikle yeniden çizilmiştir; veriler değişmemiştir.

`evidence/deney_gunlugu.log` her çalıştırılan komutu, çıkış kodunu ve süresini tutar. strace ve fio ilk çalıştırmada kurulu değildi; kurulduktan sonra yalnız bu ölçüm `ext4lib._strace_fio()` ile ayrıca çalıştırıldı (diğer sonuçlar değişmedi).

`evidence/ilk_deneyler_6_aralik/` klasöründe projenin ilk aşamasında (6 Aralık 2026) elle ve ilk betiklerle yapılan deneylerin çıktıları vardır.

**Ölçüm yöntemi:** süreler `time.perf_counter()` ile ölçülür; okuma ve metadata ölçümlerinden önce sayfa önbelleği boşaltılır. Her deney en az 5 kez tekrarlanır; ortalama, örneklem standart sapması, min ve maks `results/*summary.csv` dosyalarındadır. Ölçümler WSL2'nin sanal diskinde yapıldığı için mutlak değerler Windows tarafındaki önbellekten etkilenebilir.

## 6. Güvenlik ve kod kalitesi

- Komutlar `subprocess.run(liste)` ile, **kabuk (shell) kullanılmadan** çalıştırılır; komut enjeksiyonu yapılamaz (`tests/` içinde test edilir).
- Kullanıcının verdiği dosya adı `[A-Za-z0-9._-]` ile sınırlıdır; dosya yolları deney diskinin dışına çıkamaz; indirme uçları yalnızca `results/` ve `evidence/` klasörlerini sunar.
- Bütün disk işlemleri `calisma/` altındaki görüntü dosyalarında yapılır; aynı anda yalnızca bir deney çalışabilir.
- Hatalar kullanıcıya anlaşılır mesajla gösterilir, ayrıntısı `evidence/deney_gunlugu.log` dosyasına yazılır.

## 7. Kaynaklar ve kullanılan hazır kodlar

Hazır kod kullanılmadı; bütün kodlar bu proje için yazıldı.
1. The Linux Kernel Documentation, "ext4 Data Structures and Algorithms", https://docs.kernel.org/filesystems/ext4/
2. The Linux Kernel Documentation, "Fiemap Ioctl", https://docs.kernel.org/filesystems/fiemap.html
3. e2fsprogs kılavuz sayfaları: debugfs(8), dumpe2fs(8), tune2fs(8), e2fsck(8), filefrag(8), mke2fs(8)
4. A. Mathur vd., "The new ext4 filesystem: current status and future plans", Linux Symposium, 2007
5. A. Silberschatz, P. B. Galvin, G. Gagne, *Operating System Concepts*, 10. baskı, Wiley, 2018
