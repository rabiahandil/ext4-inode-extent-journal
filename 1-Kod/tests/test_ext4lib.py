"""ext4lib cozumleyici ve yardimci fonksiyonlarinin birim testleri.
Root ya da disk gerektirmez:  python3 -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import ext4lib as L  # noqa: E402

DEBUGFS_STAT = """Inode: 13   Type: regular    Mode:  0644   Flags: 0x80000
Generation: 2030962988    Version: 0x00000000:00000001
User:  1000   Group:  1000   Project:     0   Size: 42
File ACL: 0
Links: 2   Blockcount: 8
Fragment:  Address: 0    Number: 0    Size: 0
EXTENTS:
(0):33280
"""
DEBUGFS_STAT_COK = """Inode: 15   Type: regular    Mode:  0644   Flags: 0x80000
User:     0   Group:     0   Project:     0   Size: 5242880
Links: 1   Blockcount: 10240
EXTENTS:
(0-15):17728-17743, (16-31):17760-17775, (32-47):17792-17807
"""
SYMLINK = """Inode: 14   Type: symlink    Mode:  0777   Flags: 0x0
User:  1000   Group:  1000   Project:     0   Size: 11
Links: 1   Blockcount: 0
Fast link dest: "merhaba.txt"
"""
FILEFRAG = """Filesystem type is: ef53
File size of mnt/orta.bin is 5242880 (1280 blocks of 4096 bytes)
 ext:     logical_offset:        physical_offset: length:   expected: flags:
   0:        0..      15:      17728..     17743:     16:
   1:       16..      31:      17760..     17775:     16:      17744:
   2:       32..      47:      17792..     17807:     16:      17776: last,eof
mnt/orta.bin: 3 extents found
"""
DUMPE2FS = """Filesystem features:      has_journal ext_attr extent 64bit flex_bg
Inode count:              51200
Block count:              51200
Free blocks:              43842
Block size:               4096
Journal inode:            8
Total journal size:       16M
"""


class Cozumleyiciler(unittest.TestCase):
    def test_debugfs_stat_tek_extent(self):
        d = L.debugfs_stat_coz(DEBUGFS_STAT)
        self.assertEqual(d["inode"], "13")
        self.assertEqual(d["link"], "2")
        self.assertEqual(d["boyut"], "42")
        self.assertEqual(d["extents"], [{"mantiksal": 0, "fiziksel": 33280, "uzunluk": 1}])

    def test_debugfs_stat_cok_extent(self):
        d = L.debugfs_stat_coz(DEBUGFS_STAT_COK)
        self.assertEqual(len(d["extents"]), 3)
        self.assertEqual(d["extents"][1], {"mantiksal": 16, "fiziksel": 17760, "uzunluk": 16})

    def test_fast_symlink(self):
        d = L.debugfs_stat_coz(SYMLINK)
        self.assertEqual(d["tur"], "symlink")
        self.assertEqual(d["fast_link"], "merhaba.txt")
        self.assertEqual(d["extents"], [])

    def test_filefrag(self):
        r = L.filefrag_coz(FILEFRAG)
        self.assertEqual(r["extent_sayisi"], 3)
        self.assertEqual(r["extents"][2]["fiziksel_baslangic"], 17792)
        self.assertEqual(r["extents"][0]["uzunluk_blok"], 16)

    def test_dumpe2fs(self):
        d = L.dumpe2fs_coz(DUMPE2FS)
        self.assertEqual(d["Block count"], "51200")
        self.assertEqual(d["Total journal size"], "16M")
        self.assertIn("has_journal", d["Filesystem features"])


class Yardimcilar(unittest.TestCase):
    def test_istatistik(self):
        s = L.istatistik([36, 56, 70, 65, 38])
        self.assertEqual(s["n"], 5)
        self.assertAlmostEqual(s["ortalama"], 53.0)
        self.assertAlmostEqual(s["std_sapma"], 15.46, places=2)
        self.assertEqual((s["min"], s["max"]), (36, 70))

    def test_istatistik_bos(self):
        self.assertEqual(L.istatistik([])["n"], 0)

    def test_temizle_geri_silme(self):
        self.assertEqual(L.temizle("Discarding: 0/51200\b\b\b\b\b\b\b       \b\b\b\b\b\b\bdone"), "Discarding: done")

    def test_ad_dogrulama(self):
        self.assertEqual(L.ad_dogrula("notum.txt"), "notum.txt")
        for kotu in ["../etc/passwd", "a b", "", "x;rm -rf /", ".gizli", "a" * 70]:
            with self.assertRaises(L.DeneyHatasi):
                L.ad_dogrula(kotu)

    def test_yol_disari_cikamaz(self):
        for kotu in ["../../etc/passwd", "/../../root", "a/../../.."]:
            with self.assertRaises(L.DeneyHatasi):
                L.yol_dogrula(kotu)

    def test_komut_liste_olmali(self):
        with self.assertRaises(TypeError):
            L.calistir("ls; rm -rf /")

    def test_svg_grafik(self):
        svg = L.svg_cubuk("Deneme", ["A", "B"], [10, 20], [1, 2], "ms")
        self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))


if __name__ == "__main__":
    unittest.main()
