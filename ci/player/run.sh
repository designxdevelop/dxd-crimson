#!/bin/bash
# Drive the player with clips that identify every frame. Use a private working directory.
set -euo pipefail
R="$(cd "$(dirname "$0")/../../native/port" && pwd)"
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$R/../.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
if command -v blood >/dev/null 2>&1; then
    ext=so
    if [ "$(uname -s)" = "Darwin" ]; then ext=dylib; fi
    (cd "$root" && blood build --emit cdylib -o "$T/libcrimson_blood.$ext" >/dev/null)
    blood_link=(-L"$T" -lcrimson_blood -Wl,-rpath,"$T")
else
    blood_link=("$root/tests/blood_harness_stub.c")
fi
cd "$T"
python3 "$here/make.py"
F="-std=c23 -O3 -march=x86-64-v3 -Wno-unused-parameter -I$R $(pkg-config --cflags freetype2 harfbuzz fontconfig)"
for f in render strip media motion type color json sys; do clang $F -c "$R/$f.c" -o $T/$f.o; done
clang $F -Dscreen_picture=drawn -c "$R/player.c" -o $T/player.o
clang $F -Dplay_into=heard -c "$R/sound.c" -o $T/sound.o
clang $F -c "$root/tests/midi_harness_stub.c" -o $T/midi_harness_stub.o
clang $F -c "$here/play.c" -o $T/play.o
clang $T/*.o "${blood_link[@]}" -o play $(pkg-config --libs freetype2 harfbuzz fontconfig) -lm -lpthread -ldl
export DRAW=4
for e in one cuts; do
  echo "== $e"
  ./play "$e.json" rest scrub end jump 0:100:4 0:200:2 200:-100:3 first:rest:100:3 first:seek:100:2 pause:12
done
echo "== 1080p PQ"
./play hdr.json seek 0:100:4 220:-200:4 first:rest:100:3 first:seek:100:2 pause:16
