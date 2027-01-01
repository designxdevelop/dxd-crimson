#!/usr/bin/env bash
# Sends dist/Crimson.app to Apple with the account signed in to Xcode, waits, and
# replaces it with the stapled copy.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP="${1:-${ROOT}/dist/Crimson.app}"
TEAM="${CRIMSON_TEAM_ID:-2CKK5ZNTJG}"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
ARCHIVE="${WORK}/Crimson.xcarchive"
VERSION="$(plutil -extract CFBundleShortVersionString raw "${APP}/Contents/Info.plist")"
BUILD="$(plutil -extract CFBundleVersion raw "${APP}/Contents/Info.plist")"

mkdir -p "${ARCHIVE}/Products/Applications"
ditto "${APP}" "${ARCHIVE}/Products/Applications/Crimson.app"
cat > "${ARCHIVE}/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>ApplicationProperties</key><dict>
    <key>ApplicationPath</key><string>Applications/Crimson.app</string>
    <key>Architectures</key><array><string>arm64</string></array>
    <key>CFBundleIdentifier</key><string>com.designxdevelop.crimson</string>
    <key>CFBundleShortVersionString</key><string>${VERSION}</string>
    <key>CFBundleVersion</key><string>${BUILD}</string>
    <key>SigningIdentity</key><string>Developer ID Application</string>
    <key>Team</key><string>${TEAM}</string>
  </dict>
  <key>ArchiveVersion</key><integer>2</integer>
  <key>CreationDate</key><date>$(date -u +%Y-%m-%dT%H:%M:%SZ)</date>
  <key>Name</key><string>Crimson</string>
  <key>SchemeName</key><string>Crimson</string>
</dict></plist>
PLIST
cat > "${WORK}/options.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>method</key><string>developer-id</string>
  <key>destination</key><string>upload</string>
  <key>teamID</key><string>${TEAM}</string>
  <key>signingStyle</key><string>automatic</string>
</dict></plist>
PLIST

xcodebuild -exportArchive -archivePath "${ARCHIVE}" -exportOptionsPlist "${WORK}/options.plist" \
  -exportPath "${WORK}/upload" -allowProvisioningUpdates

echo "==> Waiting for Apple..."
until xcodebuild -exportNotarizedApp -archivePath "${ARCHIVE}" -exportPath "${WORK}/done" > "${WORK}/wait.log" 2>&1; do
  grep -qiE "processing|in progress|not yet|has not" "${WORK}/wait.log" || { cat "${WORK}/wait.log" >&2; exit 1; }
  rm -rf "${WORK}/done"
  sleep 20
done

xcrun stapler validate "${WORK}/done/Crimson.app"
codesign --verify --deep --strict "${WORK}/done/Crimson.app"
spctl --assess --type execute --verbose=4 "${WORK}/done/Crimson.app"
rm -rf "${APP}"
ditto "${WORK}/done/Crimson.app" "${APP}"
echo "==> Notarized: ${APP}"
