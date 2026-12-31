#!/bin/bash
# Needs clang, but neither ffmpeg nor a graphics card. Takes about ten seconds.
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d "${TMPDIR:-/tmp}/crimson-decoding.XXXXXX")"
trap 'rm -rf "$work"' EXIT
root="$PWD"
if command -v blood >/dev/null 2>&1; then
    ext=so
    if [ "$(uname -s)" = "Darwin" ]; then ext=dylib; fi
    blood build --emit cdylib -o "$work/libcrimson_blood.$ext" >/dev/null
    blood_link=(-L"$work" -lcrimson_blood -Wl,-rpath,"$work")
else
    blood_link=("$root/tests/blood_harness_stub.c")
fi
clang -std=c23 -O1 -Wall tests/test_decoding.c native/port/sys.c native/port/json.c "${blood_link[@]}" -o "$work/ffmpeg" -lm -lpthread
ln -s ffmpeg "$work/ffprobe"
ln -s ffmpeg "$work/test"
cd "$work"
touch film cut light turned
FFMPEG_BIN="$work/ffmpeg" STARTS="$work/starts" ./test
