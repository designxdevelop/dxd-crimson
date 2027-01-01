#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="${HOME}/.blood/bin:/opt/homebrew/bin:${PATH}"

INSTALL=0
PREVIEW=0
PIN_DOCK=0
IDENTITY="${CRIMSON_SIGN_IDENTITY:-}"
NOTARY_PROFILE="${CRIMSON_NOTARY_PROFILE:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --preview) PREVIEW=1 ;;
    --install) INSTALL=1 ;;
    --pin-dock) INSTALL=1; PIN_DOCK=1 ;;
    --sign) IDENTITY="${2:-}"; shift ;;
    --notarize) NOTARY_PROFILE="${2:-}"; shift ;;
    -h|--help)
      echo "usage: ./scripts/build-macos-app.sh [--preview] [--install] [--pin-dock] [--sign \"Developer ID Application: ...\"] [--notarize <keychain-profile>]"
      exit 0
      ;;
    *)
      echo "unknown option: $1" >&2
      exit 2
      ;;
  esac
  shift
done

if [[ "$PREVIEW" -eq 1 ]]; then
  if [[ "$INSTALL" -eq 1 ]]; then
    echo "A preview must be copied alongside the current app. Omit --install and --pin-dock." >&2
    exit 2
  fi
  IDENTITY="-"
  NOTARY_PROFILE=""
fi

cd "${ROOT}"

echo "==> 1. Building release Blood native Metal GPU binary..."
./scripts/build.sh

# Auto-detect best signing identity: Developer ID Application -> Apple Development -> ad-hoc (-)
if [[ -z "${IDENTITY}" ]]; then
  IDENTITY="$(security find-identity -v -p codesigning 2>/dev/null | sed -n 's/.*"Developer ID Application: \([^"]*\)".*/Developer ID Application: \1/p' | head -n 1 || true)"
fi
if [[ -z "${IDENTITY}" ]]; then
  IDENTITY="$(security find-identity -v -p codesigning 2>/dev/null | sed -n 's/.*"Apple Development: \([^"]*\)".*/Apple Development: \1/p' | head -n 1 || true)"
fi
if [[ -z "${IDENTITY}" ]]; then
  IDENTITY="-"
fi

# Never sign a film on the strength of a timestamp or a local checkout.
# A preview can reuse the working film without downloading the sources.
if [[ "$(uname -m)" == arm64 ]]; then
  if [[ "${IDENTITY}" == "-" ]]; then
    ./scripts/build-bloodshot.sh --ensure
  else
    ./scripts/build-bloodshot.sh --fetch
  fi
  test -x bridges/bloodshot/crimson_studio && test -s bridges/bloodshot/NOTICE.txt || { echo "Bloodshot packaging failed." >&2; exit 1; }
fi

APP="${ROOT}/dist/Crimson.app"
if [[ "$PREVIEW" -eq 1 ]]; then APP="${ROOT}/dist/Crimson Studio Preview.app"; fi
rm -rf "${APP}"
mkdir -p "${APP}/Contents/MacOS" "${APP}/Contents/Resources"

echo "==> 2. Assembling Crimson.app bundle..."
cp "${ROOT}/bin/crimson" "${APP}/Contents/MacOS/Crimson"
chmod +x "${APP}/Contents/MacOS/Crimson"
cp "${ROOT}/macos/Info.plist" "${APP}/Contents/Info.plist"
if [[ "$PREVIEW" -eq 1 ]]; then
  plist="$APP/Contents/Info.plist"
  plutil -replace CFBundleIdentifier -string com.designxdevelop.crimson.studio-preview "$plist"
  plutil -replace CFBundleDisplayName -string "Crimson Studio Preview" "$plist"
  plutil -replace CFBundleName -string "Crimson Studio Preview" "$plist"
  plutil -replace CFBundleDocumentTypes.0.LSHandlerRank -string None "$plist"
  plutil -remove UTExportedTypeDeclarations "$plist"
  touch "$APP/Contents/Resources/studio-preview"
fi
VERSION="$("${ROOT}/bin/crimson" --version | awk '{print $2}')"
BUILD="$("${ROOT}/bin/crimson" --build)"
plutil -replace CFBundleShortVersionString -string "${VERSION}" "${APP}/Contents/Info.plist"
plutil -replace CFBundleVersion -string "${BUILD}" "${APP}/Contents/Info.plist"
cp "${ROOT}/LICENSE" "${APP}/Contents/Resources/LICENSE.txt"
cp "${ROOT}/THIRD-PARTY-NOTICES.txt" "${APP}/Contents/Resources/"
cp "${ROOT}/src/bloodsynth/NOTICE.md" "${APP}/Contents/Resources/Bloodsynth-NOTICE.md"
cp "${ROOT}/src/blood_sound/NOTICE.md" "${APP}/Contents/Resources/Blood-Sound-NOTICE.md"
cp "${ROOT}/opencode.json" "${APP}/Contents/Resources/opencode.json"
mkdir -p "${APP}/Contents/Resources/scripts" "${APP}/Contents/Resources/examples"
cp "${ROOT}/scripts/crimson-film-code.py" "${APP}/Contents/Resources/scripts/"
cp -R "${ROOT}/examples/custom-film" "${APP}/Contents/Resources/examples/"
cp -R "${ROOT}/bridges" "${APP}/Contents/Resources/bridges"
cp -R "${ROOT}/assets" "${APP}/Contents/Resources/assets"
cp -R "${ROOT}/.opencode" "${APP}/Contents/Resources/.opencode"
cp -R "${ROOT}/skills" "${APP}/Contents/Resources/skills"
find "${APP}/Contents/Resources" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true

# Bundle Metal-enabled OpenImageDenoise (OIDN) alongside crimson_studio when present so
# Bloodshot renders default to GPU AI denoising out of the box on Apple silicon Macs.
OIDN_PREFIX="${CRIMSON_OIDN_PREFIX:-${HOME}/.local/opt/oidn}"
if [[ "$(uname -m)" == arm64 && -f "${OIDN_PREFIX}/lib/libOpenImageDenoise.dylib" ]] && \
   compgen -G "${OIDN_PREFIX}/lib/libOpenImageDenoise_device_metal*.dylib" >/dev/null; then
  OIDN_DEST="${APP}/Contents/Resources/bridges/bloodshot/oidn"
  mkdir -p "${OIDN_DEST}/lib"
  cp -a "${OIDN_PREFIX}/lib"/libOpenImageDenoise*.dylib "${OIDN_DEST}/lib/"
  if compgen -G "${OIDN_PREFIX}/lib/libtbb*.dylib" >/dev/null; then
    cp -a "${OIDN_PREFIX}/lib"/libtbb*.dylib "${OIDN_DEST}/lib/"
  fi
  if [[ -f "${OIDN_PREFIX}/doc/LICENSE.txt" ]]; then
    cp "${OIDN_PREFIX}/doc/LICENSE.txt" "${OIDN_DEST}/LICENSE.txt"
  fi
fi

echo "==> 3. Generating AppIcon.icns..."
swift "${ROOT}/scripts/make-icon.swift" "${ROOT}/macos/AppIcon.svg" "${APP}/Contents/Resources/AppIcon.icns"

if [[ "${IDENTITY}" != "-" ]]; then
  # build.sh may have reused a pair of tools already in the checkout. Stage
  # the exact pair that produced the Mac source receipt before signing.
  ./scripts/build-ffmpeg.sh --release "${APP}/Contents/Resources/bridges/ffmpeg"
fi

echo "==> 4. Signing Crimson.app with identity: ${IDENTITY}"
xattr -cr "${APP}" 2>/dev/null || true

if [[ "${IDENTITY}" == "-" ]]; then
  codesign --force --deep --sign - --entitlements "${ROOT}/macos/Crimson.entitlements" "${APP}"
else
  # Sign main executable and bundle with hardened runtime + secure timestamp
  tools=(speech/listen speech/whisper-cli director/director local-sound/score ffmpeg/ffmpeg ffmpeg/ffprobe)
  if [[ -x bridges/bloodshot/crimson_studio ]]; then tools+=(bloodshot/crimson_studio); fi
  if [[ -x bridges/matte/matte ]]; then tools+=(matte/matte); fi
  for tool in "${tools[@]}"; do
    codesign --force --options runtime --timestamp --sign "${IDENTITY}" "${APP}/Contents/Resources/bridges/${tool}"
  done
  if [[ -d "${APP}/Contents/Resources/bridges/bloodshot/oidn/lib" ]]; then
    for dylib in "${APP}/Contents/Resources/bridges/bloodshot/oidn/lib"/*.dylib; do
      if [[ -f "$dylib" && ! -L "$dylib" ]]; then
        codesign --force --options runtime --timestamp --sign "${IDENTITY}" "$dylib"
      fi
    done
  fi
  codesign --force --options runtime --timestamp \
    --entitlements "${ROOT}/macos/Crimson.entitlements" \
    --sign "${IDENTITY}" "${APP}/Contents/MacOS/Crimson"
  codesign --force --options runtime --timestamp \
    --entitlements "${ROOT}/macos/Crimson.entitlements" \
    --sign "${IDENTITY}" "${APP}"
fi

echo "==> 5. Verifying code signature..."
codesign --verify --deep --strict --verbose=2 "${APP}"
codesign -dvv "${APP}" 2>&1 | grep -E 'Authority=|TeamIdentifier=|Signature=|Runtime Version=|Timestamp=' || true

if [[ -n "${NOTARY_PROFILE}" ]]; then
  echo "==> 5b. Submitting Crimson.app for Apple notarization (profile: ${NOTARY_PROFILE})..."
  ZIP_TMP="$(mktemp -u /tmp/crimson-notarize.XXXXXX.zip)"
  ditto -c -k --keepParent "${APP}" "${ZIP_TMP}"
  xcrun notarytool submit "${ZIP_TMP}" --keychain-profile "${NOTARY_PROFILE}" --wait
  rm -f "${ZIP_TMP}"
  xcrun stapler staple "${APP}"
  spctl --assess --type execute --verbose=4 "${APP}"
fi

if [[ "${INSTALL}" -eq 1 ]]; then
  TARGET="/Applications/Crimson.app"
  echo "==> 6. Installing to ${TARGET}..."
  rm -rf "${TARGET}"
  ditto "${APP}" "${TARGET}"
  xattr -cr "${TARGET}" 2>/dev/null || true
  codesign --verify --deep --strict "${TARGET}"
  echo "Installed signed app: ${TARGET}"

  if [[ "${PIN_DOCK}" -eq 1 ]]; then
    echo "==> 7. Pinning Crimson.app to macOS Dock..."
    if defaults read com.apple.dock persistent-apps | grep -q "Crimson.app"; then
      echo "Crimson.app is already pinned in the Dock."
    else
      defaults write com.apple.dock persistent-apps -array-add \
        "<dict><key>tile-data</key><dict><key>file-data</key><dict><key>_CFURLString</key><string>file:///Applications/Crimson.app/</string><key>_CFURLStringType</key><integer>15</integer></dict></dict></dict>"
      killall Dock
      echo "Pinned Crimson.app to Dock!"
    fi
  fi
fi

echo "==> Done: ${APP}"
