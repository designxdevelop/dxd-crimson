#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d "${TMPDIR:-/tmp}/crimson-voice.XXXXXX")"
trap 'rm -rf "$work"' EXIT
clang -std=c23 -fobjc-arc -mmacosx-version-min=15 -Wall -Wextra -Werror -Wno-unused-parameter \
    -framework Foundation tests/test_voice.m -o "$work/voice"
"$work/voice" "$work/take.wav"
ffprobe -v error -select_streams a -of csv=p=0 -show_entries stream=codec_name,sample_rate,channels "$work/take.wav" | grep -F 'pcm_s16le,24000,1'
