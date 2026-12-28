#!/bin/bash
# Butun deneyleri (0-5) 5 tekrarla calistirir. Root gerekir (mount, drop_caches).
# Calistirma: 1-Kod klasorunde  sudo bash scripts/hepsini_calistir.sh
set -e
cd "$(dirname "$0")/.."
python3 scripts/deney.py hepsi --tekrar "${TEKRAR:-5}"
