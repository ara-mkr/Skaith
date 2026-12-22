#!/bin/sh
# Rebuilds site/vendor from npm. Run from the repository root.
set -e
out="$PWD/site/vendor"
cd "$(mktemp -d)"
npm init -y >/dev/null
npm i --ignore-scripts three@0.188.0 lenis@1.3.32 esbuild@0.28.2 >/dev/null
cat > three.entry.js <<'JS'
export { WebGLRenderer, Scene, Group, PerspectiveCamera, InstancedMesh, Mesh, LatheGeometry, CircleGeometry, PlaneGeometry, MeshStandardMaterial, MeshBasicMaterial, CanvasTexture, Vector2, Vector3, Matrix4, Quaternion, Euler, Color, SpotLight, PMREMGenerator, ACESFilmicToneMapping, PCFShadowMap, DynamicDrawUsage, DoubleSide, EqualStencilFunc, ReplaceStencilOp } from "three";
JS
echo 'export { default } from "lenis";' > lenis.entry.js
build() { node node_modules/esbuild/bin/esbuild "$1.entry.js" --bundle --minify --format=esm --legal-comments=none "--banner:js=/* $2 See site/tools/vendor.sh */" --outfile="$out/$1.js"; }
build three "three.js 0.188.0, MIT, (c) three.js authors. Only the parts pot.js uses."
build lenis "Lenis 1.3.32, MIT, (c) 2024 darkroom.engineering."
