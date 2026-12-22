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

echo "==> Built: ${ROOT}/bin/crimson"
./bin/crimson --version
