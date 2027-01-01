#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="${HOME}/.blood/bin:/opt/homebrew/bin:${PATH}"

FAST=0
for arg in "$@"; do
  case "$arg" in
    --fast) FAST=1 ;;
    -h|--help)
      echo "usage: ./scripts/build.sh [--fast]"
      echo "  --fast  skip @tag(\"slow\") Blood unit tests for a faster inner loop"
      exit 0
      ;;
    *)
      echo "unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

cd "${ROOT}"
mkdir -p bin

echo "==> Checking Blood sources..."
blood check

if [[ "$FAST" -eq 1 ]]; then
  echo "==> Running fast Blood unit tests (--skip-tag slow)..."
  blood test --skip-tag slow --slowest 15
else
  echo "==> Running Blood unit tests..."
  blood test --slowest 15
fi

echo "==> Running Blood lint..."
blood lint src/

echo "==> Building native binary -> bin/crimson..."
blood build --release dxd_crimson.main -o bin/crimson

if [[ "$(uname)" == Darwin && ( ! bridges/speech/listen -nt bridges/speech/listen.swift || ! bridges/speech/listen -nt macos/Listener.plist ) ]]; then
  echo "==> Building the listener -> bridges/speech/listen..."
  # The speech service associates language reservations with the requesting program.
  swiftc -O -parse-as-library -target arm64-apple-macos15.0 bridges/speech/listen.swift \
    -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker macos/Listener.plist -o bridges/speech/listen
fi

if [[ "$(uname)" == Darwin ]]; then
  for bridge in director/director local-sound/score; do
    output="bridges/${bridge}"
    sources=("bridges/${bridge%/*}"/*.swift)
    for source in "${sources[@]}"; do
      if [[ ! -x "$output" || "$source" -nt "$output" ]]; then
        echo "==> Building $output..."
        swiftc -O -whole-module-optimization -parse-as-library -target arm64-apple-macos15.0 "${sources[@]}" -o "$output"
        break
      fi
    done
  done
  if [[ ! -x bridges/matte/matte || bridges/matte/matte.swift -nt bridges/matte/matte ]]; then
    echo "==> Building bridges/matte/matte..."
    swiftc -O -target arm64-apple-macos15.0 bridges/matte/matte.swift -o bridges/matte/matte
  fi
fi

if [[ "$(uname)" == Darwin && ! bridges/speech/whisper-cli -nt scripts/build-speech.py ]]; then
  echo "==> Building the offline fallback for Words..."
  python3 scripts/build-speech.py
fi

if [[ "$(uname)" == Darwin && ! -x bridges/ffmpeg/ffprobe ]]; then
  echo "==> Building FFmpeg -> bridges/ffmpeg (a few minutes, once)..."
  ./scripts/build-ffmpeg.sh
fi

echo "==> Built: ${ROOT}/bin/crimson"
./bin/crimson --version
