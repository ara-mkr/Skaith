#!/usr/bin/env bash
# Build the desktop app for the system it runs on.
#   macOS: dist/Skaith.app and dist/Skaith-macos-<arch>.dmg
#   Linux: dist/Skaith/ plus dist/Skaith-linux-<arch>.deb and .tar.gz
#   Windows, from Git Bash: dist/Skaith/ and dist/Skaith-windows-<arch>-setup.exe
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
cd "$here"
mkdir -p build/lib build/web dist
case "$(uname)" in Darwin) os=mac ;; MINGW* | MSYS*) os=windows ;; *) os=linux ;; esac

echo "1/5 Interface"
if [[ $os == windows ]]; then  # no rsync and no links there, so it builds in place
  (cd "$root/web" && HELIX_STATIC=1 NEXT_PUBLIC_API_URL="" npm run build >/dev/null)
  robocopy "$(cygpath -w "$root/web/out")" "$(cygpath -w "$here/build/web")" //MIR //NFL //NDL //NJH //NJS //NP \
    || [[ $? -lt 8 ]]  # robocopy counts up to 7 as success
else
  # Built from a copy: a static export always writes to .next, which would break a running dev server.
  site="$here/build/site"; mkdir -p "$site"
  rsync -a --delete --exclude .next --exclude node_modules --exclude out "$root/web/" "$site/"
  ln -sfn "$root/web/node_modules" "$site/node_modules"
  (cd "$site" && HELIX_STATIC=1 NEXT_PUBLIC_API_URL="" npm run build >/dev/null)
  rsync -a --delete "$site/out/" build/web/
fi

echo "2/5 Icon and libraries"
if [[ $os == mac ]]; then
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
if [[ $os == mac ]]; then
  bin="dist/Skaith.app/Contents/MacOS/Skaith"
elif [[ $os == windows ]]; then
  bin="dist/Skaith/Skaith.exe"
else
  bin="dist/Skaith/Skaith"
fi
HELIX_HOME="$here/build/selftest" "$bin" --self-test

echo "5/5 Package"
if [[ $os == mac ]]; then
  # Without a paid Apple certificate the app gets a local signature, which macOS asks about once.
  codesign --force --deep --sign - dist/Skaith.app
  codesign --verify --deep --strict dist/Skaith.app
  stage="build/dmg-Skaith"; mkdir -p "$stage"  # its own folder: everything in it ships
  rsync -a --delete dist/Skaith.app "$stage/"
  ln -sfn /Applications "$stage/Applications"
  hdiutil create -volname Skaith -srcfolder "$stage" -ov -format UDZO \
    "dist/Skaith-macos-$arch.dmg" >/dev/null
elif [[ $os == windows ]]; then
  (cd "$root/core" && uv run --group desktop python "$(cygpath -m "$here")/windows/check_libraries.py" \
    "$(cygpath -m "$here")/dist/Skaith")
  iscc="$(ls -d "/c/Program Files"*/"Inno Setup "*/ISCC.exe 2>/dev/null | tail -1)"
  [[ -n "$iscc" ]] || { echo "Install Inno Setup 6.3 or later: https://jrsoftware.org/isinfo.php"; exit 1; }
  "$iscc" //Q "//DVersion=$version" windows/skaith.iss
else
  ./linux/package.sh "$version" "$arch"
fi
ls -lh dist/Skaith-*
