#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="${HOME}/.blood/bin:/opt/homebrew/bin:${PATH}"

cd "${ROOT}"
mkdir -p bin

echo "==> Checking Blood sources..."
blood check

echo "==> Running Blood unit tests..."
blood test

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
