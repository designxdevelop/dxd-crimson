#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d "${TMPDIR:-/tmp}/crimson-motion.XXXXXX")"
trap 'rm -rf "$work"' EXIT
blood build --emit cdylib -o "$work/libcrimson_blood.dylib" >/dev/null
clang -std=c23 -fobjc-arc -mmacosx-version-min=15 -Wall -Wextra -Werror \
    -framework AppKit -framework Foundation -framework CoreGraphics -framework ImageIO \
    -framework CoreImage -framework CoreText -framework CoreMedia -framework CoreVideo \
    -framework AVFoundation -framework VideoToolbox native/crimson_motion.m native/crimson_render.m \
    tests/test_motion.m -L"$work" -lcrimson_blood -Wl,-rpath,"$work" -o "$work/test_motion"
"$work/test_motion" "$work"
