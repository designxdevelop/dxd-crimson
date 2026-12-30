#!/usr/bin/env bash
# Everything a Linux build of Crimson needs, on the oldest system it supports: AlmaLinux 9 (glibc 2.34).
# Run as root in an almalinux:9 container.
set -euo pipefail
dnf -y -q install dnf-plugins-core epel-release
dnf config-manager --set-enabled crb
dnf -y -q install --allowerasing clang lld glibc-devel git curl unzip xz which findutils procps-ng python3 patchelf \
  wayland-devel freetype-devel harfbuzz-devel fontconfig-devel libxkbcommon-devel libxcb-devel dbus-devel \
  pipewire-devel gcc-c++ cmake make nasm libva-devel pkgconf-pkg-config diffutils perl-core nodejs \
  mesa-libGLU-devel fribidi-devel cairo-devel libexif-devel libicu-devel libpng-devel zlib-devel glslc

# Storyboard imports and continuity tests run the bundled Baku scene validator.
node --version

# CI can restore the preinstalled toolchain. System libraries still come from AlmaLinux.
if [[ ${CRIMSON_TOOLS_RESTORED:-} == true && -x /opt/blood/blood &&
      -s /usr/local/lib/libwgpu_native.so && -s /usr/local/include/webgpu/wgpu.h ]]; then
  ln -sf /opt/blood/blood /usr/local/bin/blood
  blood --version
  exit 0
fi

case "$(uname -m)" in
  x86_64) SHA=95a4d90c071005a98d03eab348beaa6b07e16eb00d1dcdb9f8348f75eb97ec5a BLOOD=linux-x86_64 ;;
  aarch64) SHA=015fcdf1dbae82e614a783cc38017e5399ae0927a889fe9b69c9b664bc61b47a BLOOD=linux-arm64 ;;
esac

# The window draws through wgpu-native. Crimson brings its own copy of the library.
WORK="$(mktemp -d)"
curl -fsSL -o "$WORK/wgpu.zip" "https://github.com/gfx-rs/wgpu-native/releases/download/v29.0.1.1/wgpu-linux-$(uname -m)-release.zip"
echo "$SHA  $WORK/wgpu.zip" | sha256sum -c -
unzip -q "$WORK/wgpu.zip" -d "$WORK/wgpu"
cp -r "$WORK"/wgpu/include/* /usr/local/include/
cp "$WORK"/wgpu/lib/libwgpu_native.so /usr/local/lib/

# The compiler that package.blood asks for.
VERSION="$(sed -n 's/^ *toolchain: "\(.*\)".*/\1/p' "$(dirname "${BASH_SOURCE[0]}")/../package.blood")"
FILE="blood-$VERSION-$BLOOD.tar.gz"
curl -fsSL --remote-name-all --output-dir "$WORK" "https://github.com/anomalyco/blood/releases/download/v$VERSION/{$FILE,SHA256SUMS.txt}"
(cd "$WORK" && grep " $FILE\$" SHA256SUMS.txt | sha256sum -c -)
mkdir -p /opt/blood && tar xzf "$WORK/$FILE" -C /opt/blood
ln -sf /opt/blood/blood /usr/local/bin/blood
rm -rf "$WORK"
blood --version
