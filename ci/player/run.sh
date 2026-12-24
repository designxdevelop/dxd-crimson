#!/bin/bash
# run.sh SOURCE NAME RULE: builds the player of a native/port folder with a small editor around it, and plays the edits.
set -e; R=$(realpath "$1"); cd "$(dirname "$0")"; T=$(mktemp -d)
F="-std=c23 -O3 -march=x86-64-v3 -Wno-unused-parameter -I$R $(pkg-config --cflags freetype2 harfbuzz fontconfig)"
for f in render strip media motion type color json sys; do clang $F -c "$R/$f.c" -o $T/$f.o; done
clang $F -Dscreen_picture=drawn -c "$R/player.c" -o $T/player.o
clang $F -Dplay_into=heard -c "$R/sound.c" -o $T/sound.o
clang $F -c play.c -o $T/play.o
clang $T/*.o -o "play-$2" $(pkg-config --libs freetype2 harfbuzz fontconfig) -lm -lpthread -ldl; rm -r $T
export RULE=$3 DRAW=4
for e in one cuts; do
  echo "== $2, $e"
  "./play-$2" $e.json rest scrub end jump 0:100:6 0:200:3 200:-100:5 0:400:1.5 200:-200:2.5 2>/dev/null || true
  "./play-$2" $e.json first:rest:100:6 first:again:100:4 first:seek:100:4 first:end:100:3 first:rest:200:4 first:rest:-100:4 $([ $e = cuts ] && echo first:cut:100:6 first:cut:-100:6) pause:30 2>/dev/null || true
done
