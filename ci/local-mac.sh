#!/usr/bin/env bash
# Run in a disposable export of the exact release commit. Never sign with a personal identity here.
set -euo pipefail
version=$(sed -n 's/^ *toolchain: "\(.*\)".*/\1/p' package.blood)
[[ -n "$version" && "$(blood --version 2>&1)" == "blood $version "* ]] || exit 75
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
export CRIMSON_NOTARY_PROFILE=''
export CRIMSON_TEST_TMP="$temp"
npm install --prefix "$temp/jsdom" --ignore-scripts --silent jsdom@31
blood pkg fetch
scripts/build-macos-app.sh --sign -
ditto -c -k --keepParent dist/Crimson.app "$temp/Crimson.zip"
ditto -x -k "$temp/Crimson.zip" "$temp/Applications"
app="$temp/Applications/Crimson.app"
codesign --verify --deep --strict "$app"
"$app/Contents/MacOS/Crimson" --version
test -x "$app/Contents/Resources/bridges/bloodshot/crimson_studio"
CRIMSON_BIN="$app/Contents/MacOS/Crimson" python3 tests/test_film_gpu.py --hardware
CRIMSON_BIN="$app/Contents/MacOS/Crimson" python3 tests/test_film_gpu.py --dci
CRIMSON_BIN="$app/Contents/MacOS/Crimson" python3 tests/test_story_length.py --with-mock
python3 ci/mac.py
python3 ci/editor.py bin/crimson out
