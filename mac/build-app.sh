#!/bin/sh
# Builds FundTrail.app next to this script.
set -e
cd "$(dirname "$0")"
swift build -c release
APP=FundTrail.app
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
cp "$(swift build -c release --show-bin-path)/FundTrail" "$APP/Contents/MacOS/"
# Debug symbols name the folders of the machine that built it.
strip -S -x "$APP/Contents/MacOS/FundTrail"

# What the app needs to set itself up: uv, the package and its locked dependencies.
RESOURCES="$APP/Contents/Resources"
mkdir -p "$RESOURCES"
UV_VERSION=0.14.0
UV_SHA256=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1
UV_TAR=".build/uv-$UV_VERSION.tar.gz"
if [ ! -f "$UV_TAR" ]; then
  curl -fsSL -o "$UV_TAR.part" \
    "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-aarch64-apple-darwin.tar.gz"
  mv "$UV_TAR.part" "$UV_TAR"
fi
echo "$UV_SHA256  $UV_TAR" | shasum -a 256 -c -
tar -xzf "$UV_TAR" -C "$RESOURCES" --strip-components 1 uv-aarch64-apple-darwin/uv
cp uv-LICENSE-MIT AppIcon.icns "$RESOURCES/"
uv build --wheel --out-dir "$RESOURCES" ..
rm -f "$RESOURCES/.gitignore"
uv export --project .. --frozen --no-dev --no-emit-project --quiet --output-file "$RESOURCES/requirements.txt"
cat "$RESOURCES"/*.whl "$RESOURCES/requirements.txt" | shasum -a 256 | cut -d' ' -f1 > "$RESOURCES/version"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>FundTrail</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundleIdentifier</key><string>local.fundtrail</string>
  <key>CFBundleExecutable</key><string>FundTrail</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
codesign --force --sign - "$RESOURCES/uv"
codesign --force --sign - "$APP"
echo "built $(pwd)/$APP"
