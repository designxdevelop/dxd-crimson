#!/bin/sh
# Installs Crimson on Linux for the current user, or brings it up to date. Nothing needs root.
#   curl -fsSL https://github.com/designxdevelop/dxd-crimson/releases/latest/download/install.sh | sh
# CRIMSON_ARCHIVE=FILE takes that archive instead of the newest release. `sh -s -- --uninstall` removes the app and
# leaves the videos and settings.
set -eu

FROM="https://github.com/designxdevelop/dxd-crimson/releases/latest/download"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/Crimson"
LINK="$HOME/.local/bin/crimson"
ENTRY="$DATA/applications/crimson.desktop"
ICON="$DATA/icons/hicolor/scalable/apps/crimson.svg"

stop() { printf 'Crimson: %s\n' "$*" >&2; exit 1; }
has() { command -v "$1" >/dev/null 2>&1; }

# The command that installs packages here: for pacman, apt, dnf and zypper, in that order.
packages() {
  if has pacman; then echo "sudo pacman -S --needed $1"
  elif has apt-get; then echo "sudo apt install $2"
  elif has dnf; then echo "sudo dnf install $3"
  elif has zypper; then echo "sudo zypper install $4"
  else echo "your package manager: $1"
  fi
}

uninstall() {
  rm -rf "$APP"
  rm -f "$ENTRY" "$ICON"
  if [ -L "$LINK" ] && [ "$(readlink "$LINK")" = "$APP/bin/crimson" ]; then rm "$LINK"; fi
  echo "Crimson is gone. Your videos and settings are still there."
}

install() {
  [ "$(uname -s)" = Linux ] || stop "this script is for Linux. The Mac app and the Windows version are at https://designxdevelop.com/tools/crimson/"
  case "$(uname -m)" in
    x86_64) arch=x86_64; grep -qw avx2 /proc/cpuinfo || stop "this processor is too old: it has no AVX2." ;;
    aarch64) arch=arm64; grep -qw asimddp /proc/cpuinfo || stop "this processor is too old: it has no dot product instructions." ;;
    *) stop "there is no version for $(uname -m) processors." ;;
  esac
  mkdir -p "$DATA" "$HOME/.local/bin" "$(dirname "$ENTRY")" "$(dirname "$ICON")"
  new="$(mktemp -d "$DATA/.crimson-XXXXXX")"
  trap 'rm -rf "$new"' EXIT
  trap 'exit 1' INT TERM HUP

  name="Crimson-Linux-$arch.tar.gz"
  file="${CRIMSON_ARCHIVE:-}"
  if [ -z "$file" ]; then
    file="$new/$name"
    echo "Getting Crimson..."
    curl -fSL --proto '=https' --retry 2 --progress-bar -o "$file" "$FROM/$name" || stop "the download failed."
    curl -fsSL --proto '=https' --retry 2 -o "$new/sums" "$FROM/SHA256SUMS.txt" || stop "the download failed."
    (cd "$new" && grep " $name\$" sums | sha256sum -c - >/dev/null) || stop "the download is damaged. Try again."
  fi
  tar -xzf "$file" -C "$new" || stop "the archive cannot be opened."

  if ! version="$("$new/Crimson/bin/crimson" --version 2>"$new/why")"; then
    if ldd "$new/Crimson/bin/crimson" 2>/dev/null | grep -q 'not found'; then
      echo "Some libraries are missing on this computer. Get them, then run this again:"
      packages "wayland libxkbcommon libxcb harfbuzz fontconfig freetype2 vulkan-icd-loader ttf-dejavu" \
        "libwayland-client0 libxkbcommon0 libxcb1 libxcb-randr0 libharfbuzz0b libfontconfig1 libfreetype6 libvulkan1 mesa-vulkan-drivers fonts-dejavu-core" \
        "libwayland-client libxkbcommon libxcb harfbuzz fontconfig freetype vulkan-loader mesa-vulkan-drivers dejavu-sans-fonts" \
        "libwayland-client0 libxkbcommon0 libxcb1 libxcb-randr0 libharfbuzz0 fontconfig libfreetype6 libvulkan1 dejavu-fonts"
      exit 1
    fi
    cat "$new/why" >&2
    stop "it does not run on this system. It needs glibc 2.34 or newer, as in Ubuntu 22.04 and Debian 12."
  fi

  if [ -e "$APP" ]; then mv "$APP" "$new/old"; fi
  mv "$new/Crimson" "$APP"
  if [ -e "$LINK" ] && [ ! -L "$LINK" ]; then echo "Left your own $LINK as it is."; else ln -sf "$APP/bin/crimson" "$LINK"; fi
  sed "s|@APP@|$APP|" "$APP/share/crimson.desktop" > "$ENTRY"
  cp "$APP/share/crimson.svg" "$ICON"
  if has update-desktop-database; then update-desktop-database -q "$DATA/applications" || true; fi

  echo "Installed $version"
  echo "Open Crimson from your apps, or with: crimson"
  case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "For the crimson command, add ~/.local/bin to your PATH." ;; esac
  missing=
  for program in curl python3; do has "$program" || missing="$missing $program"; done
  has chromium || has chromium-browser || has google-chrome-stable || has google-chrome || has brave || has microsoft-edge-stable || missing="$missing chromium"
  # The ffmpeg that Fedora and openSUSE have writes no H.264.
  full=
  if ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -q " libx264 "; then
    if has pacman || has apt-get; then missing="$missing ffmpeg"
    elif has dnf; then full="sudo dnf swap ffmpeg-free ffmpeg --allowerasing, once RPM Fusion is set up: https://rpmfusion.org/Configuration"
    elif has zypper; then full="sudo zypper install opi && opi codecs"
    else missing="$missing ffmpeg"; fi
  fi
  if [ -n "$missing" ]; then
    echo "It works with these programs, which are not here yet:$missing. Get them with:"
    arch_names="$(echo "$missing" | sed 's/python3/python/')"
    # shellcheck disable=SC2086
    packages "$(echo $arch_names)" "$(echo $missing)" "$(echo $missing)" "$(echo $missing)"
  fi
  if [ -n "$full" ]; then echo "It needs an ffmpeg that writes H.264. Get it with: $full"; fi
}

# In a function, so a download that breaks off runs nothing.
if [ "${1:-}" = --uninstall ]; then uninstall; else install; fi
