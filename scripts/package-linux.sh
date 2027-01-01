#!/usr/bin/env bash
# Makes dist/Crimson-Linux-<arch>.tar.gz from bin/crimson, with everything Crimson brings along.
# scripts/install.sh puts it in its place.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
ARCH="$(uname -m)"
WGPU="${WGPU_LIB:-/usr/local/lib/libwgpu_native.so}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
APP="$STAGE/Crimson"
for file in bridges/ffmpeg/{ffmpeg,ffprobe,COPYING.txt} bridges/speech/{whisper-cli,whisper-LICENSE.txt} \
  bridges/bloodshot/{crimson_studio,NOTICE.txt,lib/COPYING.LGPLv2.1}; do
  test -s "$file" || { echo "Build $file before packaging." >&2; exit 1; }
done
mkdir -p "$APP/bin" "$APP/lib" "$APP/share" dist

cp bin/crimson "$APP/bin/crimson"
patchelf --set-rpath '$ORIGIN/../lib' "$APP/bin/crimson"
cp "$WGPU" "$APP/lib/"
strip --strip-unneeded "$APP/lib/libwgpu_native.so"

cp LICENSE "$APP/share/LICENSE.txt"
cp THIRD-PARTY-NOTICES.txt "$APP/share/"
cp src/bloodsynth/NOTICE.md "$APP/share/Bloodsynth-NOTICE.md"
cp src/blood_sound/NOTICE.md "$APP/share/Blood-Sound-NOTICE.md"
mapfile -t SHARE_INPUTS < <(python3 ci/package_inputs.py --linux-share)
cp -R "${SHARE_INPUTS[@]}" "$APP/share/"
install -Dm644 scripts/crimson-film-code.py "$APP/share/scripts/crimson-film-code.py"
install -Dm644 scripts/portable-bloodshot-pose.blood "$APP/share/scripts/portable-bloodshot-pose.blood"
install -Dm644 scripts/portable-bloodshot-canvas.h "$APP/share/scripts/portable-bloodshot-canvas.h"
install -Dm644 scripts/linux-bloodshot-compat.h "$APP/share/scripts/linux-bloodshot-compat.h"
install -Dm644 scripts/linux-bloodshot-half.wgsl "$APP/share/scripts/linux-bloodshot-half.wgsl"
install -Dm644 examples/custom-film/scene.blood "$APP/share/examples/custom-film/scene.blood"

# Use Crimson's own wgpu and the renderer's private FFmpeg ABI. Do not
# accept an accidental link against the build machine's media libraries.
film="$APP/share/bridges/bloodshot"
patchelf --set-rpath '$ORIGIN/lib:$ORIGIN/../../../lib' "$film/crimson_studio"
env -i ldd "$film/crimson_studio" > "$STAGE/film-linked"
for lib in "$film"/lib/*.so.* "$APP/lib/libwgpu_native.so"; do
  resolved="$(awk -v lib="${lib##*/}" '$1 == lib {sub(/^.*=> /,""); sub(/ \(0x[0-9a-f]+\)$/, ""); print}' "$STAGE/film-linked")"
  [[ "$lib" -ef "$resolved" ]] || { echo "Missing or mislinked $lib ($resolved)" >&2; exit 1; }
done
env -i "$film/crimson_studio" --params --json | python3 -m json.tool >/dev/null

# A minimal desktop can run the editor and still lack the X11 capture or VA-API
# libraries. Prefer the system's driver stack and use these copies as a fallback.
media="$APP/share/bridges/ffmpeg"
mkdir -p "$media/lib"
ldd "$media/ffmpeg" > "$STAGE/linked"
for so in libxcb-shm.so.0 libxcb-xfixes.so.0 libxcb-shape.so.0 libva.so.2 libva-drm.so.2; do
  from="$(awk -v so="$so" '$1 == so {print $3}' "$STAGE/linked")"
  cp -L "$from" "$media/lib/$so"
done
system="/usr/lib/$ARCH-linux-gnu:/usr/lib64:/usr/lib"
for program in ffmpeg ffprobe; do
  patchelf --set-rpath "$system:"'$ORIGIN/lib' "$media/$program"
  env -i "$media/$program" -version >/dev/null
done
cp macos/AppIcon.svg "$APP/share/crimson.svg"
cp scripts/crimson.desktop "$APP/share/"
find "$APP" -name __pycache__ -type d -prune -exec rm -rf {} +
chmod -R u=rwX,go=rX "$APP"
"$APP/bin/crimson" --version | awk '{print $2}' > "$APP/share/VERSION"
"$APP/bin/crimson" --build > "$APP/share/BUILD"

OUT="dist/Crimson-Linux-${ARCH/aarch64/arm64}.tar.gz"
tar -C "$STAGE" --owner=0 --group=0 --numeric-owner --sort=name -czf "$OUT" Crimson
ls -l "$OUT"
