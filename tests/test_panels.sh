#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d "${TMPDIR:-/tmp}/crimson-panels.XXXXXX")"
trap 'rm -rf "$work"' EXIT
clang -std=c23 -fobjc-arc -mmacosx-version-min=15 -Wall -Wextra -Wno-unused-parameter \
    -framework AppKit -framework WebKit -framework UniformTypeIdentifiers -framework Foundation \
    -framework CoreGraphics -framework ImageIO -framework CoreImage -framework CoreText -framework CoreMedia \
    -framework CoreVideo -framework AVFoundation -framework VideoToolbox \
    native/crimson_motion.m native/crimson_render.m tests/test_panels.m -o "$work/test_panels"
"$work/test_panels" "$@"
