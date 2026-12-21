#!/usr/bin/env bash
# Build the desktop app. On macOS this produces dist/Helix.app and dist/Helix.dmg.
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
  qlmanage -t -s 1024 -o build "$root/web/public/icon.svg" >/dev/null 2>&1
  for s in 16 32 128 256 512; do
    sips -z $s $s build/icon.svg.png --out "$set/icon_${s}x${s}.png" >/dev/null
    sips -z $((s * 2)) $((s * 2)) build/icon.svg.png --out "$set/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$set" -o build/icon.icns
fi

echo "3/5 App"
(cd "$root/core" && uv run --group desktop pyinstaller --noconfirm --clean --log-level ERROR \
  --distpath "$here/dist" --workpath "$here/build/pyinstaller" "$here/helix.spec")

echo "4/5 Self-test"
if [[ "$(uname)" == Darwin ]]; then
  bin="dist/Helix.app/Contents/MacOS/Helix"
else
  bin="dist/Helix/Helix"
fi
HELIX_HOME="$here/build/selftest" "$bin" --self-test

if [[ "$(uname)" == Darwin ]]; then
  echo "5/5 Disk image"
  codesign --force --deep --sign - dist/Helix.app
  codesign --verify --deep --strict dist/Helix.app
  stage="build/dmg"; mkdir -p "$stage"
  rsync -a --delete dist/Helix.app "$stage/"
  ln -sfn /Applications "$stage/Applications"
  hdiutil create -volname Helix -srcfolder "$stage" -ov -format UDZO dist/Helix.dmg >/dev/null
fi
du -sh dist/*
