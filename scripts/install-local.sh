#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ ! -x "${ROOT}/bin/crimson" ]]; then
  "${ROOT}/scripts/build.sh"
fi

mkdir -p "${HOME}/.local/bin"
ln -sf "${ROOT}/bin/crimson" "${HOME}/.local/bin/crimson"
echo "Installed symlink: ${HOME}/.local/bin/crimson -> ${ROOT}/bin/crimson"
echo "Ensure ${HOME}/.local/bin is in your PATH, then run: crimson doctor"
