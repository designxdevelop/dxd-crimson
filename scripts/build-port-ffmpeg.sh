#!/usr/bin/env bash
# Build the media tools for Linux or MSYS2 UCRT64. Keep the exact sources and recipe alongside the package.
# To rebuild from the source bundle, unpack it in dist/ in a Crimson checkout and run this script.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
prefix="$work/install"
sources="$root/dist/ffmpeg-source"
mkdir -p "$prefix" "$sources" "$root/bridges/ffmpeg"
jobs="${JOBS:-4}"
x264=b35605ace3ddf7c1a5d67a2eb553f034aef41d55
fetch() {
  local name="$1" url="$2" sum="$3" file="$sources/${2##*/}"
  if [[ ! -f "$file" ]]; then curl --proto '=https' --proto-redir '=https' -fLsS --retry 4 -o "$file.part" "$url" && mv "$file.part" "$file"; fi
  echo "$sum  $file" | sha256sum -c -
  mkdir "$work/$name"
  tar xf "$file" -C "$work/$name" --strip-components 1
}
fetch ffmpeg https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz 1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
fetch x264 "https://codeload.github.com/mirror/x264/tar.gz/$x264" cd71a7515b0e9a012e1ac9b1f8415bebcaf6fc97d4db32286642ac4c0fbe24f9
fetch x265 https://bitbucket.org/multicoreware/x265_git/downloads/x265_4.1.tar.gz a31699c6a89806b74b0151e5e6a7df65de4b49050482fe5ebf8a4379d7af8f29
fetch zlib https://zlib.net/fossils/zlib-1.3.1.tar.gz 9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23
fetch nv https://codeload.github.com/FFmpeg/nv-codec-headers/tar.gz/refs/tags/n13.0.19.0 86d15d1a7c0ac73a0eafdfc57bebfeba7da8264595bf531cf4d8db1c22940116

export PKG_CONFIG_PATH="$prefix/lib/pkgconfig:${PKG_CONFIG_PATH:-}"
ext=""
flags=(--enable-vaapi --enable-libxcb --enable-libxcb-shm --enable-libxcb-xfixes --enable-libxcb-shape)
ld="-static-libgcc"
if [[ "${MSYSTEM:-}" == UCRT64 ]]; then
  ext=.exe
  flags=(--enable-d3d11va --enable-dxva2)
  ld="-static"
  export CMAKE_GENERATOR="Ninja"
fi
make -C "$work/nv" PREFIX="$prefix" install
cmake -S "$work/zlib" -B "$work/zlib-build" -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5
cmake --build "$work/zlib-build" --target zlibstatic -j "$jobs"
mkdir -p "$prefix/include" "$prefix/lib"
cp "$work/zlib/zlib.h" "$work/zlib-build/zconf.h" "$prefix/include/"
cp "$work/zlib-build/libz"*.a "$prefix/lib/libz.a"

# Bloodshot reads MOV/MP4 plates and writes ProRes via libav. Only the two
# separate GPL programs below link x264 and x265. Ship these LGPL libraries
# as replaceable shared objects, with the exact recipe in the source bundle.
mkdir "$work/film"
(
  cd "$work/film"
  extra=()
  if [[ "$ext" == .exe ]]; then
    # libavutil still pulls in the MinGW threading runtime with w32threads.
    # Link just that archive statically so a clean PC doesn't need MSYS2.
    extra=(--disable-pthreads --enable-w32threads --extra-cflags="-I$prefix/include"
           --extra-ldflags="-L$prefix/lib -static-libgcc" --extra-libs=-l:libwinpthread.a)
  fi
  "$work/ffmpeg/configure" --prefix="$work/film-sdk" --disable-autodetect --enable-zlib \
    --disable-static --enable-shared --disable-programs --disable-doc --disable-debug \
    --disable-network --disable-avdevice --disable-avfilter --disable-swresample \
    --disable-protocols --enable-protocol=file --disable-demuxers --enable-demuxer=mov \
    --disable-encoders --enable-encoder=prores_ks --disable-muxers --enable-muxer=mov "${extra[@]}"
  make -j"$jobs" install-libs install-headers
  if [[ "$ext" == .exe ]]; then
    cp "${MINGW_PREFIX:-/ucrt64}/share/licenses/winpthreads/COPYING" "$work/film-sdk/COPYING.winpthreads"
    for lib in avcodec avformat avutil swscale; do
      cp "$work/film-sdk/lib/$lib"-*.def "$work/film-sdk/lib/$lib.def"
      test -s "$work/film-sdk/bin/$lib"-*.dll
    done
  fi
)
cp "$work/ffmpeg/COPYING.LGPLv2.1" "$work/film-sdk/"
rm -rf "$root/dist/film-sdk"
mv "$work/film-sdk" "$root/dist/film-sdk"

(cd "$work/x264" && ./configure --prefix="$prefix" --enable-static --disable-cli --disable-opencl --disable-avs && make -j"$jobs" install)
# All HEVC exports are Main 10. Use a static library so the host's HEVC package is immaterial.
# CMake 4 retired the compatibility modes used by the upstream build.
sed -i -E '/cmake_policy.*(CMP0025|CMP0054).*OLD/d' "$work/x265/source/CMakeLists.txt"
# GCC 11 on our Linux baseline can assemble Armv8 code but does not accept -march=armv9-a.
arch=()
if [[ $(uname -m) == aarch64 ]]; then arch=(-DENABLE_SVE2=OFF); fi
cmake -S "$work/x265/source" -B "$work/x265-build" "${arch[@]}" -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DENABLE_SHARED=OFF -DENABLE_CLI=OFF -DHIGH_BIT_DEPTH=ON -DENABLE_LIBNUMA=OFF -DENABLE_HDR10_PLUS=OFF
cmake --build "$work/x265-build" --target install -j "$jobs"

cd "$work/ffmpeg"
./configure --prefix="$prefix" --disable-autodetect --disable-doc --disable-debug --disable-ffplay --disable-network \
  --enable-gpl --enable-libx264 --enable-libx265 --enable-zlib --enable-ffnvcodec --enable-nvdec --enable-nvenc \
  --extra-cflags="-I$prefix/include" --extra-ldflags="-L$prefix/lib $ld" --extra-libs="-lstdc++ -lm -lpthread" "${flags[@]}" \
  || { tail -45 ffbuild/config.log; exit 1; }
make -j"$jobs" ffmpeg"$ext" ffprobe"$ext"
out="$root/bridges/ffmpeg"
cp "ffmpeg$ext" "ffprobe$ext" "$out/"
cp COPYING.GPLv2 "$out/COPYING.txt"
cp "$root/scripts/build-port-ffmpeg.sh" "$sources/"
tar -C "$root/dist" -czf "$root/dist/Crimson-FFmpeg-sources.tar.gz" ffmpeg-source
"$out/ffmpeg$ext" -hide_banner -encoders > "$work/encoders"
grep -w libx264 "$work/encoders"
grep -w libx265 "$work/encoders"
"$out/ffprobe$ext" -version
