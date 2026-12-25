#!/bin/bash
# Needs clang, but neither ffmpeg nor a graphics card. Takes about ten seconds.
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d "${TMPDIR:-/tmp}/crimson-decoding.XXXXXX")"
trap 'rm -rf "$work"' EXIT
clang -std=c23 -O1 -Wall tests/test_decoding.c native/port/sys.c native/port/json.c -o "$work/ffmpeg" -lm -lpthread
ln -s ffmpeg "$work/ffprobe"
ln -s ffmpeg "$work/test"
cd "$work"
touch film cut light turned
FFMPEG_BIN="$work/ffmpeg" STARTS="$work/starts" ./test
