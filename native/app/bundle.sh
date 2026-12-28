#!/bin/sh
set -eu
app=$(cd "$(dirname "$0")" && pwd)
icons=$app/../../desktop/src-tauri/icons
bundle="$app/build/smallcast blood.app"
PATH=$HOME/.blood/bin:$PATH
cd "$app"
rm -rf "$bundle"
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
blood build --release smallcast.main -o "$bundle/Contents/MacOS/smallcast-blood"
cp "$icons/tray.png" "$icons/icon.icns" "$bundle/Contents/Resources/"
cat > "$bundle/Contents/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key><string>smallcast-blood</string>
  <key>CFBundleIdentifier</key><string>com.smallcast.blood</string>
  <key>CFBundleName</key><string>smallcast blood</string>
  <key>CFBundleDisplayName</key><string>smallcast blood</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
P
plutil -lint "$bundle/Contents/Info.plist"
codesign --force --sign - "$bundle"
codesign --verify --strict "$bundle"
echo "$bundle"
