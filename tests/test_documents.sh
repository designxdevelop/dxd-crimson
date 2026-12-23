#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
temporary="$(mktemp -d "${TMPDIR:-/tmp}/crimson-documents.XXXXXX")"
trap 'rm -rf "$temporary"' EXIT
plutil -lint macos/Info.plist
clang -std=c23 -fobjc-arc -mmacosx-version-min=15 -Wall -Wextra -Werror \
    -framework Foundation -framework AppKit -framework UniformTypeIdentifiers \
    tests/test_documents.m -o "$temporary/test_documents"
HOME="$temporary" CFFIXED_USER_HOME="$temporary" CRIMSON_HOME="$temporary" \
    "$temporary/test_documents" "$temporary"
