#!/bin/zsh
# Builds Explainer.app into the project folder. Needs Xcode or its command line tools.
set -e
cd "${0:A:h}/.."
T=$(mktemp -d)
A=$T/Explainer.app/Contents
mkdir -p $A/MacOS $A/Resources $T/i.iconset
PNG=$(.venv/bin/python -W ignore mac/icon.py "$PWD" $T/media | tail -1)
for s in 16 32 128 256 512; do
  sips -z $s $s "$PNG" --out $T/i.iconset/icon_${s}x$s.png >/dev/null
  sips -z $((s*2)) $((s*2)) "$PNG" --out $T/i.iconset/icon_${s}x$s@2x.png >/dev/null
done
iconutil -c icns $T/i.iconset -o $A/Resources/Explainer.icns
xcrun swiftc -O -swift-version 5 mac/main.swift -o $A/MacOS/Explainer
cat > $A/Info.plist <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Explainer</string>
<key>CFBundleIdentifier</key><string>local.explainer.app</string>
<key>CFBundleExecutable</key><string>Explainer</string>
<key>CFBundleIconFile</key><string>Explainer</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
P
codesign --force -s - $T/Explainer.app
rm -rf Explainer.app
mv $T/Explainer.app .
echo "Built Explainer.app"
