#!/usr/bin/env bash
set -euo pipefail
export PATH="$PWD/bridges/ffmpeg:$PATH"
python3 tests/test_films.py
python3 tests/test_zen_video.py
