#!/usr/bin/env bash
# Build the desktop app for the system it runs on.
#   macOS: dist/quAIntitative.app and dist/quAIntitative-macos-<arch>.dmg
#   Linux: dist/quAIntitative/ plus dist/quAIntitative-linux-<arch>.deb and .tar.gz
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
cd "$here"
mkdir -p build/lib build/web dist

echo "1/5 Interface"
# Built from a copy: a static export always writes to .next, which would break a running dev server.
site="$here/build/site"; mkdir -p "$site"
rsync -a --delete --exclude .next --exclude node_modules --exclude out "$root/web/" "$site/"
ln -sfn "$root/web/node_modules" "$site/node_modules"
(cd "$site" && HELIX_STATIC=1 NEXT_PUBLIC_API_URL="" npm run build >/dev/null)
rsync -a --delete "$site/out/" build/web/

echo "2/5 Icon and libraries"
if [[ "$(uname)" == Darwin ]]; then
  set="build/icon.iconset"; mkdir -p "$set"
  for s in 16 32 128 256 512; do
    sips -z $s $s brand/app-icon.png --out "$set/icon_${s}x${s}.png" >/dev/null
    sips -z $((s * 2)) $((s * 2)) brand/app-icon.png --out "$set/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$set" -o build/icon.icns
fi

echo "3/5 App"
(cd "$root/core" && uv run --group desktop pyinstaller --noconfirm --clean --log-level ERROR \
  --distpath "$here/dist" --workpath "$here/build/pyinstaller" "$here/helix.spec")

echo "4/5 Self-test"
version="$(cd "$root/core" && uv run python -c 'import helix; print(helix.__version__)')"
arch="$(uname -m)"
if [[ "$(uname)" == Darwin ]]; then
  bin="dist/quAIntitative.app/Contents/MacOS/quAIntitative"
else
  bin="dist/quAIntitative/quAIntitative"
fi
HELIX_HOME="$here/build/selftest" "$bin" --self-test

echo "5/5 Package"
if [[ "$(uname)" == Darwin ]]; then
  # Without a paid Apple certificate the app gets a local signature, which macOS asks about once.
  codesign --force --deep --sign - dist/quAIntitative.app
  codesign --verify --deep --strict dist/quAIntitative.app
  stage="build/dmg-quAIntitative"; mkdir -p "$stage"  # its own folder: everything in it ships
  rsync -a --delete dist/quAIntitative.app "$stage/"
  ln -sfn /Applications "$stage/Applications"
  hdiutil create -volname quAIntitative -srcfolder "$stage" -ov -format UDZO \
    "dist/quAIntitative-macos-$arch.dmg" >/dev/null
else
  ./linux/package.sh "$version" "$arch"
fi
ls -lh dist/*."$([[ "$(uname)" == Darwin ]] && echo dmg || echo '*')" | grep quAIntitative-
