#!/usr/bin/env bash
# Installs a package from scripts/package-linux.sh on a fresh Linux and makes a small video with it, in a container as
# root:  tests/test_linux.sh Crimson-Linux-x86_64.tar.gz [folder for the results]
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARCHIVE="$(realpath "$1")"; OUT="${2:-out}"; mkdir -p "$OUT"; OUT="$(realpath "$OUT")"
# Root made these, and somebody else picks them up.
trap 'chmod -R a+rX "$OUT"' EXIT

# What install.sh tells people to get, plus a driver that draws without a graphics card.
if command -v pacman; then pacman -Syu --noconfirm --needed libva zstd unzip curl python chromium wayland libxkbcommon libxcb harfbuzz fontconfig freetype2 vulkan-icd-loader vulkan-swrast ttf-dejavu glu fribidi libexif cairo >/dev/null
elif command -v apt-get; then
  apt-get update -qq; export DEBIAN_FRONTEND=noninteractive
  apt-get install -y -qq libdrm2 zstd unzip xz-utils curl python3 libwayland-client0 libxkbcommon0 libxcb1 libxcb-randr0 libharfbuzz0b libfontconfig1 libfreetype6 libvulkan1 mesa-vulkan-drivers fonts-dejavu-core libglu1-mesa libfribidi0 libexif12 libcairo2 >/dev/null
  # Ubuntu's own chromium is a snap, which needs a running system.
  if grep -qi ubuntu /etc/os-release; then
    sound=libasound2
    if grep -q '24.04' /etc/os-release; then sound=libasound2t64; fi
    apt-get install -y -qq libgtk-3-0 libnss3 libgbm1 libxss1 libsm6 libgl1 libxi6 "$sound" >/dev/null
  else apt-get install -y -qq chromium >/dev/null; fi
elif command -v dnf; then
  dnf -y -q install --allowerasing libva unzip zstd xz curl python3 chromium libwayland-client libxkbcommon libxcb harfbuzz fontconfig freetype vulkan-loader mesa-vulkan-drivers dejavu-sans-fonts mesa-libGLU fribidi libexif cairo >/dev/null
elif command -v zypper; then
  zypper -q -n install curl python3 chromium libwayland-client0 libxkbcommon0 libxcb1 libxcb-randr0 libharfbuzz0 fontconfig libfreetype6 libvulkan1 libvulkan_lvp dejavu-fonts libva2 libva-drm2 libxcb-shm0 libxcb-xfixes0 libxcb-shape0 unzip zstd xz gawk findutils libGLU1 libfribidi0 libexif12 libcairo2 >/dev/null
fi

export HOME="${HOME:-/root}" PATH="$HOME/.local/bin:$PATH"
CRIMSON_ARCHIVE="$ARCHIVE" sh "$HERE/scripts/install.sh"
cd /
crimson --version
test -s "$HOME/.agents/skills/crimson/SKILL.md" || { echo "The installed skill is missing"; exit 1; }
share="$HOME/.local/share/Crimson/share"
test -s "$share/scripts/crimson-film-code.py"
test -s "$share/scripts/portable-bloodshot-pose.blood"
test -s "$share/scripts/linux-bloodshot-compat.h"
test -s "$share/scripts/linux-bloodshot-half.wgsl"
test -s "$share/examples/custom-film/scene.blood"
film="$share/bridges/bloodshot/crimson_studio"
env -i "$film" --params --json | python3 -c 'import json, sys; assert any(p["name"] == "film" for p in json.load(sys.stdin)["params"])'
CRIMSON_BIN="$(command -v crimson)" python3 "$HERE/tests/test_film_gpu.py"
export PATH="$HOME/.local/share/Crimson/share/bridges/ffmpeg:$PATH"
ffmpeg -version
crimson doctor
crimson app --headless-render "$OUT/home.png"
# One plain color means that nothing was drawn. wgpu refuses the software driver of older systems on some processors.
(( $(stat -c %s "$OUT/home.png") > 20000 )) || { echo "The window stayed empty"; EMPTY=1; }

if ! CHROME="$(command -v chromium || command -v chromium-browser)"; then
  # Stock Ubuntu without a Snap service. Exercise the actual first-run downloads.
  crimson setup 2> "$OUT/setup.log" || { tail -c 800 "$OUT/setup.log"; exit 1; }
  CHROME="$(find "$HOME/.local/share/crimson/tools" -type f -name chrome -print -quit)"
fi
"$CHROME" --version
# Only the root-owned test container needs this. The app never disables the browser sandbox.
printf '#!/bin/sh\nexec "%s" --no-sandbox "$@"\n' "$CHROME" > /usr/local/bin/crimson-test-chrome
chmod +x /usr/local/bin/crimson-test-chrome
export CRIMSON_CHROME=/usr/local/bin/crimson-test-chrome
if grep -q 'VERSION_ID="24.04"' /etc/os-release; then
  python3 "$HERE/ci/creative.py" "$(command -v crimson)" "$OUT"
fi
crimson init "Linux Reel" --id linux-reel --brief "Test" --aspect 16:9 --fps 30
crimson render linux-reel
VIDEO="$(find "$HOME" -path '*linux-reel/exports/*.mp4' | head -1)"
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames,color_transfer -of csv=p=0 "$VIDEO" | tee "$OUT/video.txt"
grep -q '^h264,1920,1080' "$OUT/video.txt"
cp "$VIDEO" "$OUT/reel.mp4"
ffmpeg -v error -y -ss 1 -i "$VIDEO" -frames:v 1 "$OUT/frame.png"

# A user with many pipes open only gets small ones, 8 KB. ffmpeg tells more than that about a few pictures of an HDR10 film,
# and waits until somebody listens: exports hung.
(
  export CRIMSON_HOME="$(mktemp -d)"; cd "$CRIMSON_HOME"; mkdir -p projects/bars
  ffmpeg -v error -f lavfi -i testsrc2=s=384x128:r=30:d=4 -c:v libx265 \
    -vf format=yuv420p10le,setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc \
    -x265-params "log-level=error:master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(100000000,1):max-cll=10000,1000" hdr.mp4
  echo '{"id":"bars","name":"Bars","format":{"aspect":"custom","width":384,"height":128,"fps":30},"shots":[{"id":"a","name":"A",' \
    '"kind":"media","duration_ms":3000,"video_path":"'"$PWD"'/hdr.mp4"}]}' > projects/bars/project.json
  ulimit -n 4096
  for i in $(seq 1100); do mkfifo "p$i"; exec {held}<>"p$i"; done
  timeout -k 1 60 crimson assemble bars --codec hevc --color-space pq
)
# Every system exercises the media tools that ship in the archive.
export CRIMSON_BIN="$(command -v crimson)"
python3 "$HERE/tests/test_color.py"
for test in studio providers transcribe; do python3 "$HERE/tests/test_$test.py"; done
[[ -z "${EMPTY:-}" ]]
