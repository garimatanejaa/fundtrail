#!/bin/bash
# Installs or removes the FundTrail app.
#   curl -fsSL https://raw.githubusercontent.com/garimatanejaa/fundtrail/main/install.sh | bash
#   ... | bash -s -- --uninstall
set -euo pipefail

# Everything is inside a function so a cut-off download runs nothing.
main() {
  local url="https://github.com/garimatanejaa/fundtrail/releases/latest/download/FundTrail.zip"
  local apps="${FUNDTRAIL_APPS:-}"
  if [ -z "$apps" ]; then
    apps="/Applications"
    if [ ! -w "$apps" ]; then apps="$HOME/Applications"; fi
  fi
  local target="$apps/FundTrail.app"

  if [ "${1:-}" = "--uninstall" ]; then
    rm -rf "$target"
    echo "Removed $target"
    echo "Your data is still in $HOME/Library/Application Support/FundTrail; delete that folder to remove it."
    return
  fi

  if [ "$(uname -s)" != "Darwin" ] || [ "$(uname -m)" != "arm64" ]; then
    echo "FundTrail needs a Mac with Apple Silicon." >&2
    return 1
  fi

  work="$(mktemp -d)"
  trap 'rm -rf "$work"' EXIT
  local zipped="${FUNDTRAIL_ZIP:-}"
  if [ -z "$zipped" ]; then
    zipped="$work/FundTrail.zip"
    echo "Downloading FundTrail"
    curl -fSL --progress-bar "$url" -o "$zipped"
  fi
  ditto -x -k "$zipped" "$work/unpacked"
  if [ ! -f "$work/unpacked/FundTrail.app/Contents/MacOS/FundTrail" ]; then
    echo "The download does not contain FundTrail.app; nothing was changed." >&2
    return 1
  fi

  mkdir -p "$apps"
  rm -rf "$target"
  mv "$work/unpacked/FundTrail.app" "$target"
  # The app is not notarized, so macOS would otherwise refuse to open a downloaded copy.
  xattr -dr com.apple.quarantine "$target" 2>/dev/null || true
  echo "Installed $target. Open it from Spotlight."
}

main "$@"
