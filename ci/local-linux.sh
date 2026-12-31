#!/usr/bin/env bash
# In the disposable AlmaLinux container, stdout carries only the transfer archive.
set -euo pipefail
exec 3>&1 1>&2
case "$1:$(uname -m)" in
  x86_64:x86_64|arm64:aarch64) ;;
  *) echo "Wrong Linux worker architecture for $1"; exit 75 ;;
esac

export BLOOD_CC="$PWD/scripts/blood-cc"
blood --version
timeout 180 blood pkg fetch || exit 75
blood check
mkdir -p bin dist
blood build --release dxd_crimson.main -o bin/crimson
bin/crimson --version
blood test
python3 tests/test_audition.py
python3 tests/test_bloodsynth.py
python3 tests/test_bloodsynth_music.py
python3 tests/test_beats.py --render
python3 tests/test_24_creative.py --render
python3 tests/test_25_finishing.py --render
python3 tests/test_update.py
scripts/build-linux-bloodshot.sh
bash ci/check-linux-film.sh
scripts/package-linux.sh

files=("dist/Crimson-Linux-$1.tar.gz")
if [[ $1 == x86_64 ]]; then
  # Match the hosted x64 fixture job. Keep concurrent 4K encoders out of the VM.
  CRIMSON_SERIAL_FILMS=1 PYTHONUNBUFFERED=1 ci/linux-fixtures.sh
  files+=(dist/Crimson-FFmpeg-sources.tar.gz bin/jfk.wav)
fi
tar cf - "${files[@]}" >&3
