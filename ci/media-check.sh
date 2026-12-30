#!/usr/bin/env bash
# Run one suite in a fresh source export on a hosted worker or in a local container.
set -euo pipefail
require_movies() {
  for movie in "$@"; do
    test -s "out/$movie.mp4" || { echo "Missing recording out/$movie.mp4" >&2; exit 1; }
  done
}

case "${1:-}" in
  player)
    export PATH="/usr/lib/llvm-19/bin:$PATH"
    clang -std=c23 -O3 -march=x86-64-v3 -Wall -Wextra -Werror tests/test_curves.c -lm -o curves
    ./curves
    tests/test_decoding.sh
    ci/player/run.sh
    ;;
  recorder-linux)
    # System ffplay animates the window. Record and inspect with the packaged tools.
    tar xzf Crimson-Linux-x86_64.tar.gz Crimson/share/bridges/ffmpeg
    tools="$PWD/Crimson/share/bridges/ffmpeg"
    test -x "$tools/ffmpeg"
    test -x "$tools/ffprobe"
    export PATH="$tools:$PATH" FFMPEG_BIN="$tools/ffmpeg"
    mkdir out
    python3 tests/test_capture.py out
    # The standalone test permits a missing window manager. CI requires all three takes.
    require_movies display small window
    ;;
  recorder-wayland)
    mkdir out
    python tests/test_capture.py --wayland out
    require_movies wayland
    ;;
  *)
    echo "Usage: bash ci/media-check.sh player|recorder-linux|recorder-wayland" >&2
    exit 2
    ;;
esac
