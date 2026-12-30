#!/usr/bin/env bash
# stdin is a git archive from the release controller. Only the final bundle goes to stdout.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
# One writer per host for the shared tool archive. A busy host falls back.
exec 9>"${XDG_RUNTIME_DIR:-$HOME}/crimson-release.lock"
flock -n 9 || exit 75
tar xf -
image=localhost/crimson-release:$(cat package.blood scripts/linux-build-deps.sh | sha256sum | cut -c1-16)
if ! podman image exists "$image"; then
  printf '%s\n' 'FROM docker.io/library/almalinux:9' 'COPY package.blood /build/' \
    'COPY scripts/linux-build-deps.sh /build/scripts/' 'RUN echo ipv4 > /root/.curlrc && /build/scripts/linux-build-deps.sh && dnf clean all' > Containerfile
  timeout 900 podman build -t "$image" . >&2 || exit 75
fi
media=crimson-media-$(cat scripts/build-port-ffmpeg.sh scripts/build-speech.py | sha256sum | cut -c1-16)
podman run --rm -v "$work:/build" -v "$media:/media-cache" -w /build \
  -e BLOOD_CC=/build/scripts/blood-cc "$image" bash -euc '
  timeout 180 blood pkg fetch || exit 75
  blood check
  mkdir -p bin dist
  blood build --release dxd_crimson.main -o bin/crimson
  bin/crimson --version
  blood test
  python3 tests/test_update.py
  if test -f /media-cache/tools.tar; then
    tar xf /media-cache/tools.tar
  else
    scripts/build-port-ffmpeg.sh
    python3 scripts/build-speech.py
    tar cf /media-cache/new.tar bridges/ffmpeg/{ffmpeg,ffprobe,COPYING.txt} bridges/speech/whisper-* bin/jfk.wav dist/Crimson-FFmpeg-sources.tar.gz dist/film-sdk
    mv /media-cache/{new,tools}.tar
  fi
  scripts/build-linux-bloodshot.sh
  bash ci/check-linux-film.sh
  scripts/package-linux.sh
  # Keep concurrent 4K encoders from exhausting the workstation memory.
  CRIMSON_SERIAL_FILMS=1 PYTHONUNBUFFERED=1 ci/linux-fixtures.sh
' >&2
tar cf - dist/Crimson-Linux-x86_64.tar.gz dist/Crimson-FFmpeg-sources.tar.gz bin/jfk.wav
