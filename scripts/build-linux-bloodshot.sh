#!/usr/bin/env bash
# Compile the trusted Film renderer for the Linux package. No compiler or
# Bloodshot checkout is needed on the user's machine.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
case "$(uname -sm)" in
  'Linux x86_64'|'Linux aarch64') ;;
  *) echo 'Build the Linux Film renderer on Linux x86-64 or arm64.' >&2; exit 1 ;;
esac
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
sdk="$PWD/dist/film-sdk"
wgpu="${WGPU_LIB:-/usr/local/lib/libwgpu_native.so}"
test -s "$wgpu" || { echo 'Run scripts/linux-build-deps.sh first.' >&2; exit 1; }
test -s "$sdk/COPYING.LGPLv2.1" || { echo 'Run scripts/build-port-ffmpeg.sh first.' >&2; exit 1; }

python3 scripts/prepare-bloodshot.py "$stage/film" "$@"

# The pinned compiler clears CPATH. Bloodshot's wgpu wrapper passes this
# private header and library prefix directly to clang for both C and linking.
export WGPU_HOME="$stage/deps"
mkdir -p "$WGPU_HOME/lib"
ln -s "$sdk/include" "$WGPU_HOME/include"
ln -s "$wgpu" "$WGPU_HOME/lib/libwgpu_native.so"
libs=(avformat avcodec avutil swscale)
for name in "${libs[@]}"; do
  ln -s "$sdk/lib/lib$name.so" "$WGPU_HOME/lib/lib$name.so"
done
(
  cd "$stage/film"
  unset BLOOD_DB BLOOD_BIN BLOOD_STD_STORE BLOODSHOT_NATIVE_ROOT
  export BLOOD_CACHE_DIR="$stage/cache"
  ./scripts/bloodshot setup
  # setup populates pkg/ui. Use the same compatibility edits as film-code
  # and only ever modify this isolated, digest-checked source tree.
  python3 -I - "$OLDPWD/scripts/crimson-film-code.py" <<'PY'
from pathlib import Path
import runpy, sys
helper = runpy.run_path(sys.argv[1])
helper["prepare_linux"](Path.cwd())
helper["prepare_canvas"](Path.cwd(), "Linux")
PY
  ./scripts/bloodshot build crimson_studio
)

# Copy the four replaceable FFmpeg libraries under their actual SONAMEs.
# Keep all temporary build paths out of the resulting package.
mkdir "$stage/lib"
cp "$sdk/COPYING.LGPLv2.1" "$stage/lib/"
for name in "${libs[@]}"; do
  src="$sdk/lib/lib$name.so"
  soname="$(patchelf --print-soname "$src")"
  [[ $soname =~ ^lib$name\.so\.[0-9]+$ ]] || { echo "Unexpected SONAME in $src" >&2; exit 1; }
  install -m 755 "$src" "$stage/lib/$soname"
  strip --strip-unneeded "$stage/lib/$soname"
  patchelf --set-rpath '$ORIGIN' "$stage/lib/$soname"
done
film="$stage/film/target/crimson_studio"
strip --strip-unneeded "$film"
patchelf --set-rpath '$ORIGIN/lib:'"$(dirname "$wgpu")" "$film"
out=bridges/bloodshot
rm -rf "${out:?}/lib"
mv "$stage/lib" "$out/lib"
install -m 644 "$stage/film/NOTICE.txt" "$out/NOTICE.txt"
install -m 755 "$film" "$out/crimson_studio"
env -i "$out/crimson_studio" --params --json > "$stage/params.json"
python3 -m json.tool "$stage/params.json" >/dev/null
