#!/usr/bin/env bash
# Builds the FFmpeg that goes into Crimson.app: ffmpeg and ffprobe with x264, and nothing else from this Mac.
# It is a program of its own under the GPL (bridges/ffmpeg/README.md), so its sources go up with every release:
# build-ffmpeg.sh prints the folder that has them. Takes a few minutes once, then comes from the cache.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FFMPEG=9.1
FFMPEG_SHA=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
X264=b35605ace3ddf7c1a5d67a2eb553f034aef41d55
CACHE="${HOME}/Library/Caches/com.designxdevelop.crimson-build/ffmpeg-${FFMPEG}-x264-${X264:0:7}"
export MACOSX_DEPLOYMENT_TARGET=15.0

if [[ ! -x "${CACHE}/ffprobe" ]]; then
  WORK="$(mktemp -d)"
  trap 'rm -rf "${WORK}"' EXIT
  mkdir -p "${CACHE}/source"
  # Nothing from Homebrew gets in.
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  export PKG_CONFIG=/usr/bin/false

  curl -fsSL --proto =https -o "${WORK}/ffmpeg.tar.xz" "https://ffmpeg.org/releases/ffmpeg-${FFMPEG}.tar.xz"
  echo "${FFMPEG_SHA}  ${WORK}/ffmpeg.tar.xz" | shasum -a 256 -c - >/dev/null
  git init -q "${WORK}/x264"
  git -C "${WORK}/x264" fetch -q --depth 1 https://code.videolan.org/videolan/x264.git "${X264}"
  git -C "${WORK}/x264" checkout -q FETCH_HEAD

  (cd "${WORK}/x264" && ./configure --prefix="${WORK}/out" --enable-static --disable-cli --disable-opencl --extra-cflags="-mmacosx-version-min=15.0" --extra-ldflags="-mmacosx-version-min=15.0" && nice make -j6 install) > "${WORK}/x264.log" 2>&1 || { tail -20 "${WORK}/x264.log"; exit 1; }
  mkdir "${WORK}/ffmpeg"
  tar -xJf "${WORK}/ffmpeg.tar.xz" -C "${WORK}/ffmpeg" --strip-components 1
  # Every format FFmpeg reads by itself stays in: people bring all kinds of files.
  (cd "${WORK}/ffmpeg" && sed -i '' 's/require_pkg_config libx264 x264 \("[^"]*" x264_encoder_encode\)/require libx264 \1 -lx264/' configure &&
    ./configure --prefix="${WORK}/out" --disable-autodetect --enable-gpl --enable-libx264 --enable-zlib --enable-videotoolbox --enable-audiotoolbox \
      --disable-ffplay --disable-doc --disable-debug --extra-cflags="-I${WORK}/out/include" --extra-ldflags="-L${WORK}/out/lib" && nice make -j6) > "${WORK}/ffmpeg.log" 2>&1 || { tail -30 "${WORK}/ffmpeg.log"; exit 1; }

  for tool in ffmpeg ffprobe; do
    if otool -L "${WORK}/ffmpeg/${tool}" | tail -n +2 | grep -vE '^\s+(/usr/lib/|/System/)'; then echo "${tool} needs something this Mac has and others do not" >&2; exit 1; fi
  done
  cp "${WORK}/ffmpeg.tar.xz" "${CACHE}/source/ffmpeg-${FFMPEG}.tar.xz"
  git -C "${WORK}/x264" archive --format=tar.gz --prefix=x264/ -o "${CACHE}/source/x264-${X264:0:7}.tar.gz" HEAD
  cp "${WORK}/ffmpeg/COPYING.GPLv2" "${CACHE}/COPYING.txt"
  cp "${WORK}/ffmpeg/ffmpeg" "${CACHE}/ffmpeg"
  # Last, because it says that the rest is there.
  cp "${WORK}/ffmpeg/ffprobe" "${CACHE}/ffprobe"
fi

cp "${CACHE}/ffmpeg" "${CACHE}/ffprobe" "${CACHE}/COPYING.txt" "${ROOT}/bridges/ffmpeg/"
echo "FFmpeg ${FFMPEG} -> bridges/ffmpeg (sources: ${CACHE}/source)"
