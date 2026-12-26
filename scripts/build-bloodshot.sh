#!/usr/bin/env bash
# Compile a single trusted film using Bloodshot's own compiler and package snapshot.
# No project code, compiler, example library or sample assets ship in the app.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$root/bridges/bloodshot"
version=0.1.0
revision=fcfc2446f558688f4ff8ae17f29515c391dec8b8
source_dir="${CRIMSON_BLOODSHOT_SOURCE:-$HOME/.local/share/bloodshot/$version}"
if [[ "$(uname -sm)" != "Darwin arm64" ]]; then
  echo "The packaged Bloodshot renderer currently targets Apple silicon." >&2
  exit 1
fi
stage="$(mktemp -d "${TMPDIR:-/tmp}/crimson-bloodshot.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT
case "${1:-}" in
  --fetch)
    archive="$stage/bloodshot.tar.gz"
    curl --fail --location --retry 3 --proto '=https' --tlsv1.2 \
      "https://codeload.github.com/anomalyco/bloodshot/tar.gz/$revision" -o "$archive"
    echo "4f8adfb0a812363095827aa370fa84502c67a2bbb4292c6f8f3637ec5dc55af1  $archive" | shasum -a 256 -c -
    source_dir="$stage/source"
    mkdir "$source_dir"
    tar -xzf "$archive" -C "$source_dir" --strip-components 1
    (cd "$source_dir" && unset BLOOD_BIN BLOOD_STD_STORE BLOOD_DB && ./scripts/bloodshot setup)
    ;;
  "") ;;
  *) echo "Usage: scripts/build-bloodshot.sh [--fetch]" >&2; exit 2 ;;
esac
compiler=blood-0.0.23-f3fc22cb0
if [[ ! -x "$source_dir/.toolchain/$compiler/bin/blood" || ! -d "$source_dir/pkg/ui" ]]; then
  echo "Set CRIMSON_BLOODSHOT_SOURCE to a prepared Bloodshot v$version checkout or pass --fetch." >&2
  exit 1
fi
mkdir -p "$stage/film/.toolchain" "$stage/film/target"
cp -R "$source_dir"/{src,pkg,scripts,tools,workspace.blood} "$stage/film/"
cp -R "$source_dir/.toolchain/$compiler" "$stage/film/.toolchain/"
cp "$out/crimson_studio.blood" "$stage/film/src/examples/flagship/"
(
  cd "$stage/film"
  unset BLOOD_BIN BLOOD_STD_STORE BLOOD_DB
  export BLOOD_CACHE_DIR="$stage/cache"
  ./scripts/bloodshot build crimson_studio
)
cat "$source_dir/LICENSE" "$source_dir/THIRD-PARTY-NOTICES.md" > "$out/NOTICE.txt"
install -m 755 "$stage/film/target/crimson_studio" "$out/crimson_studio"
echo "Built $out/crimson_studio"
