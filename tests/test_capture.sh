#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
temporary="$(mktemp -d)"
trap 'rm -f "$temporary/test_capture"; rmdir "$temporary"' EXIT
xcrun clang -std=c23 -fobjc-arc -mmacosx-version-min=15.0 -Wall -Wextra -Werror \
    -framework Foundation -framework AppKit -framework CoreGraphics -framework AVFoundation \
    -framework CoreVideo -framework CoreMedia -framework ScreenCaptureKit \
    tests/test_capture.m -o "$temporary/test_capture"
"$temporary/test_capture" "$@"
