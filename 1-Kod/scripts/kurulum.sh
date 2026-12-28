#!/bin/bash
# Gerekli araclari kontrol eder, eksikleri kurmayi dener (root gerekir).
# Calistirma: sudo bash scripts/kurulum.sh
GEREKLI="e2fsprogs python3"
ISTEGE_BAGLI="strace fio"
echo "== Arac kontrolu =="
for a in mkfs.ext4 dumpe2fs debugfs tune2fs filefrag e2fsck stat python3 strace fio; do
  if command -v $a >/dev/null; then echo "[var]  $a"; else echo "[YOK]  $a"; fi
done
if [ "$(id -u)" -ne 0 ]; then echo "Kurulum icin: sudo bash scripts/kurulum.sh"; exit 0; fi
echo "== Eksikler kuruluyor (internet gerekir; basarisiz olursa proje yine calisir) =="
timeout 120 apt-get update -o Acquire::ForceIPv4=true >/dev/null 2>&1 || echo "apt-get update basarisiz/zaman asimi"
for p in $GEREKLI $ISTEGE_BAGLI; do
  dpkg -s $p >/dev/null 2>&1 && continue
  timeout 180 apt-get install -y $p >/dev/null 2>&1 && echo "kuruldu: $p" || echo "kurulamadi: $p (istege bagliysa sorun degil)"
done
