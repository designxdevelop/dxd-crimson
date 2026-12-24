#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d "${TMPDIR:-/tmp}/crimson-motion.XXXXXX")"
trap 'rm -rf "$work"' EXIT
clang -std=c23 -fobjc-arc -mmacosx-version-min=15 -Wall -Wextra -Werror \
    -framework AppKit -framework Foundation -framework CoreGraphics -framework ImageIO \
    -framework CoreImage -framework CoreText -framework CoreMedia -framework CoreVideo \
    -framework AVFoundation -framework VideoToolbox native/crimson_motion.m native/crimson_render.m \
    tests/test_motion.m -o "$work/test_motion"
"$work/test_motion" "$work"

# The editor and the compositor do the same sums. Needs Node.
node tests/test_motion_parity.js > "$work/cases.json"
clang -std=c23 -fobjc-arc -mmacosx-version-min=15 -Wall -Wextra -Werror \
    -framework AppKit -framework Foundation -framework CoreGraphics -framework ImageIO \
    -framework CoreImage -framework CoreText tests/test_motion_parity.m -o "$work/test_motion_parity"
"$work/test_motion_parity" "$work/cases.json"
