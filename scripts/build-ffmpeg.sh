#!/usr/bin/env bash
# Build the separate FFmpeg programs for macOS. The release path always checks
# the exact tool, recipe and source set before copying it into the unsigned app.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FFMPEG=9.1
FFMPEG_SHA=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
X264=b35605ace3ddf7c1a5d67a2eb553f034aef41d55
# SHA-256 of the Git archive before gzip, independent of the compressor.
X264_TAR_SHA=97011e241beb7322b21643d3c029b15d7d81018ae0332a44d1578ee11df00475
CACHE="${HOME}/Library/Caches/com.designxdevelop.crimson-build/ffmpeg-${FFMPEG}-x264-${X264:0:7}"
DEST="$ROOT/bridges/ffmpeg"
MODE="${1:-build}"
case "$MODE:$#" in
  build:0|--release:1|--offline:1) ;;
  --release:2) DEST="$2" ;;
  *) echo "usage: scripts/build-ffmpeg.sh [--release [app-bridge] | --offline]" >&2; exit 2 ;;
esac

export PATH=/usr/bin:/bin:/usr/sbin:/sbin
export MACOSX_DEPLOYMENT_TARGET=15.0
export PKG_CONFIG=/usr/bin/false
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
SOURCES="$CACHE/source"
if [[ "$MODE" == --offline ]]; then
  # Run directly inside the published source archive. No existing build,
  # cache, remote, or Crimson checkout is needed.
  CACHE="$WORK/cache"
  SOURCES="$ROOT/source"
fi
FF_SRC="ffmpeg-${FFMPEG}.tar.xz"
X_SRC="x264-${X264:0:7}.tar.gz"

# A receipt only comes from a completed build. A previous recipe, architecture,
# replacement binary or pre-receipt cache needs one rebuild for a release.
receipt() {
  uname -m
  (cd "$ROOT" && shasum -a 256 scripts/build-ffmpeg.sh)
  (cd "${1:-$CACHE}" && shasum -a 256 ffmpeg ffprobe COPYING.txt)
}
build=0
if [[ ! -x "$CACHE/ffprobe" || ! -x "$CACHE/ffmpeg" || ! -s "$CACHE/COPYING.txt" ]]; then
  build=1
elif [[ "$MODE" == --release ]] && ! receipt | cmp -s - "$CACHE/build-receipt"; then
  build=1
fi

if [[ "$build" == 1 || "$MODE" == --release ]]; then
  for file in "$FF_SRC" "$X_SRC"; do
    if [[ -f "$SOURCES/$file" ]]; then
      cp "$SOURCES/$file" "$WORK/$file"
    elif [[ "$MODE" == --offline ]]; then
      echo "Missing source/$file in the offline source package." >&2; exit 1
    elif [[ "$file" == "$FF_SRC" ]]; then
      curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 -o "$WORK/$file" "https://ffmpeg.org/releases/$FF_SRC"
    else
      git init -q "$WORK/upstream"
      git -C "$WORK/upstream" fetch -q --depth 1 https://code.videolan.org/videolan/x264.git "$X264"
      [[ "$(git -C "$WORK/upstream" rev-parse FETCH_HEAD)" == "$X264" ]]
      git -C "$WORK/upstream" -c tar.umask=0002 archive --format=tar --prefix=x264/ FETCH_HEAD | gzip -n > "$WORK/$file"
    fi
  done
  (cd "$WORK" && echo "$FFMPEG_SHA  $FF_SRC" | shasum -a 256 -c -)
  if [[ "$(gzip -dc "$WORK/$X_SRC" | shasum -a 256 | cut -d' ' -f1)" != "$X264_TAR_SHA" ]]; then
    echo "$X_SRC does not match x264 $X264. Check the source archive." >&2; exit 1
  fi
fi

if [[ "$build" == 1 ]]; then
  mkdir -p "$CACHE" "$WORK/ffmpeg"
  tar -xzf "$WORK/$X_SRC" -C "$WORK"
  (cd "$WORK/x264" && ./configure --prefix="$WORK/out" --enable-static --disable-cli --disable-opencl --extra-cflags="-mmacosx-version-min=15.0" --extra-ldflags="-mmacosx-version-min=15.0" && nice make -j6 install) > "$WORK/x264.log" 2>&1 || { tail -20 "$WORK/x264.log"; exit 1; }
  tar -xJf "$WORK/$FF_SRC" -C "$WORK/ffmpeg" --strip-components 1
  # Every format FFmpeg reads by itself stays in: people bring all kinds of files.
  (cd "$WORK/ffmpeg" && sed -i '' 's/require_pkg_config libx264 x264 \("[^"]*" x264_encoder_encode\)/require libx264 \1 -lx264/' configure &&
    ./configure --prefix="$WORK/out" --disable-autodetect --enable-gpl --enable-libx264 --enable-zlib --enable-videotoolbox --enable-audiotoolbox \
      --disable-ffplay --disable-doc --disable-debug --extra-cflags="-I$WORK/out/include" --extra-ldflags="-L$WORK/out/lib" && nice make -j6) > "$WORK/ffmpeg.log" 2>&1 || { tail -30 "$WORK/ffmpeg.log"; exit 1; }

  for tool in ffmpeg ffprobe; do
    otool -L "$WORK/ffmpeg/$tool" > "$WORK/linked"
    if tail -n +2 "$WORK/linked" | grep -vE '^[[:space:]]+(/usr/lib/|/System/)'; then echo "$tool needs something this Mac has and others do not" >&2; exit 1; fi
  done
  cp "$WORK/ffmpeg/COPYING.GPLv2" "$CACHE/COPYING.txt"
  cp "$WORK/ffmpeg/ffmpeg" "$WORK/ffmpeg/ffprobe" "$CACHE/"
  receipt > "$CACHE/build-receipt"
fi

if [[ "$MODE" != --offline && ( "$build" == 1 || "$MODE" == --release ) ]]; then
  mkdir -p "$SOURCES"
  for file in "$FF_SRC" "$X_SRC"; do
    if [[ ! -f "$SOURCES/$file" ]]; then cp "$WORK/$file" "$SOURCES/$file"; fi
  done
fi
if [[ "$MODE" == --release ]]; then
  python3 "$ROOT/scripts/package-mac-ffmpeg.py" "$WORK/$FF_SRC" "$FFMPEG_SHA" "$WORK/$X_SRC" "$X264_TAR_SHA" "$CACHE/COPYING.txt"
fi
mkdir -p "$DEST"
cp "$CACHE/ffmpeg" "$CACHE/ffprobe" "$CACHE/COPYING.txt" "$DEST/"
if [[ "$MODE" == --release ]] && ! receipt "$DEST" | cmp -s - "$CACHE/build-receipt"; then
  echo "The staged Mac media tools changed during packaging. Build again before signing." >&2; exit 1
fi
echo "FFmpeg ${FFMPEG} -> $DEST"
