#!/usr/bin/env bash
# Installs a package from scripts/package-linux.sh on a fresh Linux and makes a small video with it, in a container as
# root:  tests/test_linux.sh Crimson-Linux-x86_64.tar.gz [folder for the results]
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARCHIVE="$(realpath "$1")"; OUT="${2:-out}"; mkdir -p "$OUT"; OUT="$(realpath "$OUT")"
# Root made these, and somebody else picks them up.
trap 'chmod -R a+rX "$OUT"' EXIT

# What install.sh tells people to get, plus a driver that draws without a graphics card.
if command -v pacman; then pacman -Syu --noconfirm --needed ffmpeg curl python chromium wayland libxkbcommon libxcb harfbuzz fontconfig freetype2 vulkan-icd-loader vulkan-swrast ttf-dejavu >/dev/null
elif command -v apt-get; then
  apt-get update -qq; export DEBIAN_FRONTEND=noninteractive
  apt-get install -y -qq ffmpeg curl python3 libwayland-client0 libxkbcommon0 libxcb1 libxcb-randr0 libharfbuzz0b libfontconfig1 libfreetype6 libvulkan1 mesa-vulkan-drivers fonts-dejavu-core >/dev/null
  # Ubuntu's own chromium is a snap, which needs a running system.
  if ! grep -qi ubuntu /etc/os-release; then apt-get install -y -qq chromium >/dev/null; fi
elif command -v dnf; then
  dnf -y -q install "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm" >/dev/null
  dnf -y -q install --allowerasing ffmpeg curl python3 chromium libwayland-client libxkbcommon libxcb harfbuzz fontconfig freetype vulkan-loader mesa-vulkan-drivers dejavu-sans-fonts >/dev/null
elif command -v zypper; then
  zypper -q -n install curl python3 chromium libwayland-client0 libxkbcommon0 libxcb1 libxcb-randr0 libharfbuzz0 fontconfig libfreetype6 libvulkan1 libvulkan_lvp dejavu-fonts ffmpeg gawk findutils opi >/dev/null
fi

export HOME="${HOME:-/root}" PATH="$HOME/.local/bin:$PATH"
CRIMSON_ARCHIVE="$ARCHIVE" sh "$HERE/scripts/install.sh"
cd /
crimson --version
crimson doctor || true
# openSUSE's own ffmpeg writes no H.264. Crimson says how to get the full one, and that has to work.
if command -v zypper; then
  crimson doctor | grep "opi codecs"
  opi -n codecs >/dev/null
fi
crimson app --headless-render "$OUT/home.png"
# One plain color means that nothing was drawn. wgpu refuses the software driver of older systems on some processors.
(( $(stat -c %s "$OUT/home.png") > 20000 )) || { echo "The window stayed empty"; EMPTY=1; }

if CHROME="$(command -v chromium || command -v chromium-browser)"; then # it refuses to run as root with its sandbox
  printf '#!/bin/sh\nexec %s --no-sandbox "$@"\n' "$CHROME" > /usr/local/bin/crimson-test-chrome
  chmod +x /usr/local/bin/crimson-test-chrome
  export CRIMSON_CHROME=/usr/local/bin/crimson-test-chrome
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
# Colors, and that every picture of a film comes at its time. Each of these systems has another ffmpeg.
export CRIMSON_BIN="$(command -v crimson)"
python3 "$HERE/tests/test_color.py"
for test in studio providers transcribe; do python3 "$HERE/tests/test_$test.py"; done
[[ -z "${EMPTY:-}" ]]
