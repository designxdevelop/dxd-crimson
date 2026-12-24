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

if [[ "$(uname)" == Darwin && ! bridges/speech/listen -nt bridges/speech/listen.swift ]]; then
  echo "==> Building the listener -> bridges/speech/listen..."
  swiftc -O -parse-as-library -target arm64-apple-macos15.0 bridges/speech/listen.swift -o bridges/speech/listen
fi

if [[ "$(uname)" == Darwin && ! -x bridges/ffmpeg/ffprobe ]]; then
  echo "==> Building FFmpeg -> bridges/ffmpeg (a few minutes, once)..."
  ./scripts/build-ffmpeg.sh
fi

echo "==> Built: ${ROOT}/bin/crimson"
./bin/crimson --version
