#!/usr/bin/env bash
# Compile Crimson's trusted film against a disposable copy of a prepared Bloodshot checkout.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
bridge="$root/bridges/bloodshot"
pin="$bridge/release.json"

usage() {
  echo 'Usage: scripts/build-bloodshot.sh [--fetch | --ensure]
       scripts/build-bloodshot.sh --candidate PREPARED_CHECKOUT [--baseline FILM] [--no-metal-patch]

Default builds the approved film. --fetch verifies and prepares the pinned archive.
--ensure reuses a current film or builds the approved version for packaging.
--candidate tests a trusted local checkout in a separate directory, without installing it.'
}
die() { echo "Bloodshot: $*" >&2; exit 1; }
pinned() { /usr/bin/plutil -extract "$1" raw -expect string -o - "$pin" || die "Check $1 in $pin"; }

mode=build
baseline=/Applications/Crimson.app/Contents/Resources/bridges/bloodshot/crimson_studio
skip_patch=0
case "${1:-}" in
  -h|--help) usage; exit 0 ;;
  --candidate)
    [[ -n "${2:-}" && "$2" != --* ]] || { usage >&2; exit 2; }
    mode=candidate
    checkout="$2"
    shift 2
    while [[ $# -gt 0 ]]; do
      case "$1" in
        --no-metal-patch) skip_patch=1 ;;
        --baseline) [[ -n "${2:-}" && "$2" != --* ]] || { usage >&2; exit 2; }; baseline="$2"; shift ;;
        *) usage >&2; exit 2 ;;
      esac
      shift
    done ;;
  --fetch|--ensure) mode="${1#--}"; shift ;;
  "") ;;
  *) usage >&2; exit 2 ;;
esac
[[ $# -eq 0 ]] || { usage >&2; exit 2; }
[[ "$(uname -sm)" == "Darwin arm64" ]] || die "This script builds the Mac renderer. For Linux or Windows use the matching build script in docs/native-port.md."

version="$(pinned version)"
revision="$(pinned revision)"
compiler="$(pinned compiler)"
archive_sha="$(pinned archive_sha256)"
guard="$(pinned metal_header_sha256)"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+[-a-zA-Z0-9.]*$ && "$revision" =~ ^[0-9a-f]{40}$ &&
   "$compiler" =~ ^blood-[0-9]+\.[0-9]+\.[0-9]+-[0-9a-f]{9}$ && "$archive_sha" =~ ^[0-9a-f]{64}$ &&
   ( -z "$guard" || "$guard" =~ ^[0-9a-f]{64}$ ) ]] || die "Invalid release pin in $pin"
source_dir="${CRIMSON_BLOODSHOT_SOURCE:-$HOME/.local/share/bloodshot/$version}"
out="$bridge"
if [[ "$mode" == candidate ]]; then
  source_dir="$checkout"
  [[ -x "$baseline" && -f "$baseline" ]] || die "Missing installed studio at $baseline. Supply --baseline /absolute/path/to/crimson_studio."
  if [[ "$skip_patch" == 1 ]]; then guard=""; fi
elif [[ "$mode" == ensure && -z "${CRIMSON_BLOODSHOT_SOURCE:-}" ]]; then
  film="$bridge/crimson_studio"
  fresh=0
  if [[ -x "$film" && -s "$bridge/NOTICE.txt" && "$film" -nt "$film.blood" && "$film" -nt "$pin" &&
        "$film" -nt "$0" && ( -z "$guard" || ( -f "$bridge/metal-budget.patch" && "$film" -nt "$bridge/metal-budget.patch" ) ) ]]; then
    fresh=1
    if [[ -d "$bridge/bloodgrip" && -n "$(find "$bridge/bloodgrip" -type f -newer "$film" -print 2>/dev/null | head -n 1)" ]]; then
      fresh=0
    fi
  fi
  if [[ "$fresh" == 1 ]]; then exit 0; fi
  if [[ ! -d "$source_dir/pkg/ui" ]]; then mode=fetch; fi
fi

stage="$(mktemp -d "${TMPDIR:-/tmp}/crimson-bloodshot.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT
if [[ "$mode" == fetch ]]; then
  archive="$stage/bloodshot.tar.gz"
  curl --fail --location --retry 3 --proto '=https' --tlsv1.2 \
    "https://codeload.github.com/anomalyco/bloodshot/tar.gz/$revision" -o "$archive"
  printf '%s  %s\n' "$archive_sha" "$archive" | shasum -a 256 -c -
  source_dir="$stage/source"
  mkdir "$source_dir"
  tar -xzf "$archive" -C "$source_dir" --strip-components 1
  (cd "$source_dir" && unset BLOOD_BIN BLOOD_STD_STORE BLOOD_DB && ./scripts/bloodshot setup)
fi

[[ -d "$source_dir" ]] || die "No prepared checkout at $source_dir. Prepare Bloodshot first or use --fetch for the approved version."
source_dir="$(cd "$source_dir" && pwd -P)"
for required in workspace.blood scripts/BLOOD_SHA scripts/bloodshot src/examples/flagship pkg/ui tools LICENSE THIRD-PARTY-NOTICES.md; do
  [[ -e "$source_dir/$required" ]] || die "Missing $required in $source_dir. Use a complete, prepared Bloodshot checkout."
done
toolchain="$(sed -nE 's/^[[:space:]]*toolchain:[[:space:]]*"([0-9]+\.[0-9]+\.[0-9]+)".*/\1/p' "$source_dir/workspace.blood")"
blood_sha="$(tr -d '[:space:]' < "$source_dir/scripts/BLOOD_SHA")"
[[ "$toolchain" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && "$blood_sha" =~ ^[0-9a-f]{9,40}$ ]] ||
  die "Cannot identify the prepared compiler. Check workspace.blood and scripts/BLOOD_SHA."
prepared="blood-$toolchain-${blood_sha:0:9}"
checkout_rev=unverified
if [[ -e "$source_dir/.git" ]]; then
  checkout_rev="$(git -C "$source_dir" rev-parse --verify HEAD)" || die "Cannot identify the source revision."
fi
if [[ "$mode" == candidate ]]; then
  compiler="$prepared"
elif [[ "$prepared" != "$compiler" || ( "$checkout_rev" != unverified && "$checkout_rev" != "$revision" ) ]]; then
  die "Expected approved v$version ($revision, $compiler). Test other sources with --candidate."
fi
tc="$source_dir/.toolchain/$compiler"
[[ -x "$tc/bin/blood" && -f "$tc/bin/std-store/sysroot.k2" ]] ||
  die "Missing $compiler compiler or standard library. Run ./scripts/bloodshot setup in the trusted source checkout first."
strips=src/mac/pathtrace_strips.h
host_sha=absent
if [[ -f "$source_dir/$strips" ]]; then host_sha="$(shasum -a 256 "$source_dir/$strips" | cut -d' ' -f1)"; fi
if [[ -n "$guard" && "$host_sha" != "$guard" ]]; then
  die "Incompatible Metal host $strips (expected $guard, found $host_sha). Review the upstream scheduler before testing --candidate CHECKOUT --no-metal-patch."
fi
if [[ "$mode" == candidate ]]; then
  echo "Testing local source ($checkout_rev) with $compiler. Installed and working films stay in place."
  if [[ -z "$guard" ]]; then echo "Testing upstream Metal scheduling without the Crimson patch."; fi
fi

mkdir -p "$stage/film/.toolchain" "$stage/film/target"
cp -R "$source_dir"/{src,pkg,scripts,tools,workspace.blood} "$stage/film/"
cp -R "$tc" "$stage/film/.toolchain/"
# A candidate must not be able to redirect the film copy or patch to its original checkout.
[[ ! -L "$stage/film/src" && ! -L "$stage/film/src/examples" && ! -L "$stage/film/src/examples/flagship" &&
   ! -L "$stage/film/src/examples/flagship/crimson_studio.blood" ]] || die "Use a regular source tree for film compilation."
[[ -d "$bridge/bloodgrip/src" && -d "$bridge/bloodgrip/bloodshot" && -f "$bridge/bloodgrip/LICENSE" ]] ||
  die "Missing the bundled BloodGrip library in $bridge/bloodgrip."
mkdir -p "$stage/film/src/examples/studies"
rm -rf "$stage/film/src/examples/studies/bloodgrip"
cp -R "$bridge/bloodgrip" "$stage/film/src/examples/studies/bloodgrip"
cp "$bridge/crimson_studio.blood" "$stage/film/src/examples/flagship/"
(
  cd "$stage/film"
  if [[ -n "$guard" ]]; then
    [[ ! -L src/mac && ! -L "$strips" ]] || die "Use a regular file for $strips."
    printf '%s  %s\n' "$guard" "$strips" | shasum -a 256 -c - || die "Metal header changed while preparing the build."
    /usr/bin/patch -f -F 0 -p1 < "$bridge/metal-budget.patch" || die "Metal guard did not apply exactly. Review the patch."
  fi
  unset BLOOD_DB
  export BLOOD_CACHE_DIR="$stage/cache"
  export BLOOD_BIN="$stage/film/.toolchain/$compiler/bin/blood"
  export BLOOD_STD_STORE="${BLOOD_BIN%/*}/std-store"
  ./scripts/bloodshot build crimson_studio || die "The trusted Crimson Studio film did not build with $compiler. Check the upstream API and compiler diagnostics."
)
[[ -s "$stage/film/target/crimson_studio" ]] || die "No compiled film at target/crimson_studio. Check the upstream build layout."

if [[ "$mode" == candidate ]]; then
  out="$(mktemp -d "${TMPDIR:-/tmp}/crimson-bloodshot-candidate.XXXXXXXX")"
  echo "Candidate directory: $out"
fi
cat "$source_dir/LICENSE" "$source_dir/THIRD-PARTY-NOTICES.md" "$bridge/bloodgrip/LICENSE" > "$out/NOTICE.txt"
install -m 755 "$stage/film/target/crimson_studio" "$out/crimson_studio"
if [[ "$mode" == candidate ]]; then
  python3 "$root/scripts/compare_bloodshot.py" "$out" "$baseline" "$compiler" "$checkout_rev" "$host_sha" "${guard:+patched}"
else
  echo "Built $out/crimson_studio"
fi
