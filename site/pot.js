/* Three pots of money in 3D, one coin for every dollar. The taller the pile, the more it holds. */
import * as T from "./vendor/three.js";

const EACH = 240; // most coins in one pile
const PILES = 3;
const MOST = EACH * PILES;
const LOOSE = 500; // coins that can be falling at once
const WIDE = 7; // stacks in a pile, filled layer by layer
const START = 100;
const THICK = 0.13;
const FLOOR = -9;
const APART = 4.7;
const TOP = 0.035;

const spots = [[0, 0], ...Array.from({ length: 6 }, (_, i) => [Math.cos((i * Math.PI) / 3 + 0.26) * 1.03, Math.sin((i * Math.PI) / 3 + 0.26) * 1.03])];
const middle = (pile) => (pile - 1) * APART;

/* The coin's face as a height map: a beaded rim and the mark, raised with soft edges. */
function face() {
  const c = document.createElement("canvas");
  c.width = c.height = 1024;
  const pen = c.getContext("2d");
  pen.fillStyle = "#404040";
  pen.fillRect(0, 0, 1024, 1024);
  const raise = (draw) => [[16, 90], [11, 135], [7, 180], [3, 220]].forEach(([w, v]) => draw(w, `rgb(${v},${v},${v})`));
  raise((w, tone) => {
    pen.fillStyle = tone;
    for (let i = 0; i < 72; i++) {
      const t = (i / 72) * Math.PI * 2;
      pen.beginPath();
      pen.arc(512 + Math.cos(t) * 385, 512 + Math.sin(t) * 385, 4 + w * 0.55, 0, 7);
      pen.fill();
    }
  });
  const map = new T.CanvasTexture(c);
  map.anisotropy = 8;
  fetch("mark.svg")
    .then((r) => r.text())
    .then((svg) => {
      const [eye, candle] = [...svg.matchAll(/ d="([^"]+)"/g)].map((m) => new Path2D(m[1]));
      const sides = new Path2D("M-10-10H36V110H-10ZM64-10H110V110H64Z"); // the eye stops short of the candle
      const [x, y, side] = svg.match(/viewBox="([^"]+)"/)[1].split(" ").map(Number);
      pen.setTransform(540 / side, 0, 0, 540 / side, 242 - (x * 540) / side, 242 - (y * 540) / side);
      pen.lineJoin = "round";
      [[eye, sides], [candle]].forEach(([shape, within]) => {
        pen.save();
        if (within) pen.clip(within);
        raise((w, tone) => {
          pen.strokeStyle = pen.fillStyle = tone;
          pen.lineWidth = (w * side) / 400;
          pen.stroke(shape);
          pen.fill(shape, "evenodd");
        });
        pen.restore();
      });
      map.needsUpdate = true;
    })
    .catch(() => {});
  return map;
}

/* Minted metal: relief on the faces, ridges round the edge, and shade where coins touch. */
function minted(map, mirrored) {
  const metal = new T.MeshStandardMaterial({ color: "#dfe9e4", metalness: 1, roughness: 0.2 });
  metal.onBeforeCompile = (sh) => {
    sh.uniforms.u_face = { value: map };
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 v_coin;varying float v_high;")
      .replace("#include <project_vertex>", "#include <project_vertex>\nv_coin=position;v_high=(modelMatrix*instanceMatrix*vec4(position,1.)).y;");
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying vec3 v_coin;varying float v_high;uniform sampler2D u_face;")
      .replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
        float c_r=length(v_coin.xz);float c_flat=step(c_r,.412);
        float c_face=texture2D(u_face,v_coin.xz*vec2(1.,sign(v_coin.y))+.5).r;
        roughnessFactor=mix(roughnessFactor,mix(.42,.16,smoothstep(.3,.7,c_face)),c_flat);`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        float c_turn=atan(v_coin.z,v_coin.x)*17.5;float c_fine=smoothstep(1.4,.35,fwidth(c_turn*step(abs(c_turn),52.)));
        float c_high=c_flat*c_face*.020+step(.49,c_r)*cos(c_turn*2.)*.0045*c_fine;
        vec3 c_x=dFdx(vViewPosition),c_y=dFdy(vViewPosition);
        vec3 c_a=cross(c_y,normal),c_b=cross(normal,c_x);float c_d=dot(c_x,c_a);
        normal=normalize(abs(c_d)*normal+sign(c_d)*(clamp(dFdx(c_high),-.01,.01)*c_a+clamp(dFdy(c_high),-.01,.01)*c_b));`)
      .replace("#include <opaque_fragment>", `float c_gap=(${(THICK / 2).toFixed(4)}-abs(v_coin.y))/${(THICK / 2).toFixed(4)};
        outgoingLight*=mix(1.,mix(.16,1.,smoothstep(.0,.42,c_gap)),smoothstep(.47,.495,c_r));
        ${mirrored ? "outgoingLight*=.75*exp(min(v_high,0.)*1.1);" : ""}
        #include <opaque_fragment>`);
  };
  metal.customProgramCacheKey = () => (mirrored ? "mirror" : "coin");
  return metal;
}

/* A photographer's room for the metal to reflect: dark, with a few long soft lights. */
function studio() {
  const room = new T.Scene();
  const light = (w, h, at, power, tone = "#ffffff") => {
    const panel = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(tone).multiplyScalar(power), side: T.DoubleSide }));
    panel.position.set(...at);
    panel.lookAt(0, 0, 0);
    room.add(panel);
  };
  const dim = new T.Color("#08110d");
  room.background = dim;
  light(9, 3.2, [0, 9, 2], 7);
  light(1.4, 9, [-9, 3, 4], 9, "#f8fffc");
  light(0.7, 9, [-6, 2, 9], 5, "#e8f7f0");
  light(1.8, 9, [9, 3, -3], 8, "#4dffb8");
  light(0.8, 8, [6, 3, 9], 2.6, "#d8f3e8");
  light(14, 1.2, [0, 3, -10], 3.2, "#a9ecd0");
  return room;
}

export function makePot(canvas, calm) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, stencil: true, powerPreference: "high-performance" });
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const scene = new T.Scene();
  scene.environment = new T.PMREMGenerator(renderer).fromScene(studio(), 0.015).texture;
  scene.environmentIntensity = 1.15;
  const camera = new T.PerspectiveCamera(30, 1, 0.1, 80);

  const p = (x, y) => new T.Vector2(x, y);
  const h = THICK / 2;
  const shape = new T.LatheGeometry([p(0, -h * 0.74), p(0.4, -h * 0.74), p(0.412, -h * 0.94), p(0.424, -h), p(0.478, -h), p(0.492, -h * 0.93), p(0.5, -h * 0.78), p(0.5, h * 0.78), p(0.492, h * 0.93), p(0.478, h), p(0.424, h), p(0.412, h * 0.94), p(0.4, h * 0.74), p(0, h * 0.74)], 44);
  const map = face();
  const metal = minted(map, false);
  const coins = new T.InstancedMesh(shape, metal, MOST + LOOSE);
  coins.castShadow = coins.receiveShadow = true;

  /* Each table is black glass. The coins are drawn again upside down, seen only through its top. */
  const ghost = minted(map, true);
  const mirror = new T.InstancedMesh(shape, ghost, MOST + LOOSE);
  ghost.stencilWrite = true;
  ghost.stencilRef = 1;
  ghost.stencilFunc = T.EqualStencilFunc;
  mirror.renderOrder = -2;
  const under = new T.Group();
  under.scale.y = -1;
  under.position.y = TOP * 2;
  under.add(mirror);
  const tones = Array.from({ length: MOST + LOOSE }, (_, i) => new T.Color().setScalar(0.9 + ((i * 53) % 17) / 170));
  [coins, mirror].forEach((mesh) => {
    mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
    mesh.frustumCulled = false;
    tones.forEach((tone, i) => mesh.setColorAt(i, tone));
    mesh.count = 0;
  });
  scene.add(under, coins);
  const R = 2.12;
  const disc = new T.CircleGeometry(R - 0.06, 120).rotateX(-Math.PI / 2);
  const cut = new T.MeshBasicMaterial({ colorWrite: false, depthWrite: false, stencilWrite: true, stencilRef: 1, stencilZPass: T.ReplaceStencilOp });
  const black = new T.MeshStandardMaterial({ color: "#08100d", metalness: 0, roughness: 0.16, transparent: true, opacity: 0.78 });
  const rail = new T.MeshStandardMaterial({ color: "#3a4a43", metalness: 1, roughness: 0.24 });
  const side = new T.LatheGeometry([p(0, -0.26), p(R - 0.2, -0.26), p(R - 0.02, -0.23), p(R + 0.03, -0.17), p(R + 0.03, -0.05), p(R + 0.01, 0), p(R - 0.02, TOP), p(R - 0.06, TOP)], 140);
  /* A thin ring at the height of the money it started with. */
  const level = TOP + (START / WIDE) * THICK;
  const band = new T.LatheGeometry([p(1.72, -0.006), p(1.75, -0.006), p(1.75, 0.006), p(1.72, 0.006), p(1.72, -0.006)], 120);
  const line = new T.MeshBasicMaterial({ color: "#2fe3a0" });
  for (let k = 0; k < PILES; k++) {
    const hole = new T.Mesh(disc, cut);
    hole.renderOrder = -3;
    const glass = new T.Mesh(disc, black);
    glass.receiveShadow = true;
    const ring = new T.Mesh(band, line);
    hole.position.set(middle(k), TOP, 0);
    glass.position.set(middle(k), TOP, 0);
    ring.position.set(middle(k), level, 0);
    const edge = new T.Mesh(side, rail);
    edge.position.x = middle(k);
    scene.add(hole, glass, ring, edge);
  }

  const key = new T.SpotLight("#f2fff9", 760, 50, 0.62, 0.7);
  key.position.set(-6, 14, 9);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.radius = 5;
  key.shadow.bias = -0.0004;
  key.shadow.camera.near = 4;
  key.shadow.camera.far = 34;
  const rim = new T.SpotLight("#1fdc97", 520, 40, 0.8, 0.9);
  rim.position.set(8, 5, -8);
  scene.add(key, rim, key.target, rim.target);
  const state = Array.from({ length: MOST + LOOSE }, (_, i) => {
    const pile = Math.min(Math.floor(i / EACH), PILES - 1);
    const [x, z] = spots[(i % EACH) % WIDE];
    const a = i * 2.4;
    return { pile, home: [middle(pile) + x + Math.cos(a) * 0.02, TOP + 0.001 + (Math.floor((i % EACH) / WIDE) + 0.5) * THICK, z + Math.sin(a) * 0.02], at: [0, FLOOR, 0], v: [0, 0, 0], tilt: 0, spin: a, mode: 0 };
  });
  const want = [0, 0, 0];
  let next = 0;
  let turn = 0;
  let swing = 0;
  let awake = true;
  const m = new T.Matrix4();
  const q = new T.Quaternion();
  const e = new T.Euler();
  const one = new T.Vector3(1, 1, 1);
  const v = new T.Vector3();

  function set(money) {
    money.forEach((dollars, pile) => {
      const n = Math.min(EACH, Math.round(dollars));
      for (let k = 0; k < EACH; k++) {
        const i = pile * EACH + k;
        const c = state[i];
        if (k < n && !c.mode) {
          /* Always a new coin from above. Coins that fell keep falling. */
          c.at = [c.home[0], c.home[1] + 6 + Math.max(0, k - want[pile]) * 0.045, c.home[2]];
          c.v = [0, 0, 0];
          c.mode = 1;
        } else if (k >= n && c.mode) {
          const a = Math.atan2(c.home[2], c.home[0] - middle(pile)) + Math.sin(i * 7) * 0.5;
          const f = 2.6 + ((i * 37) % 10) * 0.16;
          Object.assign(state[MOST + (next++ % LOOSE)], { pile, at: c.at, v: [Math.cos(a) * f, 2 + ((i * 13) % 7) * 0.25, Math.sin(a) * f], tilt: 0, spin: c.spin, mode: 2 });
          c.at = [0, FLOOR, 0];
          c.mode = 0;
        }
      }
      want[pile] = n;
    });
    awake = true;
  }

  function step(dt) {
    let busy = false;
    let seen = 0; // only coins that are somewhere get drawn
    let shown = 0;
    state.forEach((c, i) => {
      if (c.mode === 1) {
        const gap = c.at[1] - c.home[1];
        if (gap > 0.0005 || c.v[1]) {
          busy = true;
          c.v[1] -= 26 * dt;
          c.at[1] += c.v[1] * dt;
          if (c.at[1] <= c.home[1]) {
            c.at[1] = c.home[1];
            c.v[1] = c.v[1] < -1.6 ? -c.v[1] * 0.14 : 0;
          }
        }
      } else if (c.mode === 2) {
        busy = true;
        c.v[1] -= 20 * dt;
        for (let k = 0; k < 3; k++) c.at[k] += c.v[k] * dt;
        c.tilt += dt * 7;
        if (Math.hypot(c.at[0] - middle(c.pile), c.at[2]) < 2 && c.at[1] < 0.1 && c.at[1] > -0.5 && c.v[1] < 0) {
          c.at[1] = 0.1;
          c.v[1] *= -0.35;
        }
        if (c.at[1] < -1.8) c.mode = 0;
      }
      if (c.mode) {
        e.set(c.tilt, c.spin, c.tilt * 0.4);
        m.compose(v.set(...c.at), q.setFromEuler(e), one.setScalar(Math.min(1, Math.max(0, 1 + (c.at[1] + 0.2) / 1.5))));
        coins.setMatrixAt(seen, m);
        coins.setColorAt(seen++, tones[i]);
        if (c.at[1] >= 0) {
          mirror.setMatrixAt(shown, m);
          mirror.setColorAt(shown++, tones[i]);
        }
      }
    });
    coins.count = seen;
    mirror.count = shown;
    coins.instanceColor.needsUpdate = mirror.instanceColor.needsUpdate = true;
    coins.instanceMatrix.needsUpdate = mirror.instanceMatrix.needsUpdate = true;
    swing += (turn - swing) * (1 - Math.exp(-dt * 3.4));
    if (Math.abs(turn - swing) > 0.0006) busy = true;
    look();
    return busy;
  }

  /* Far enough back for all three tables to fit, whatever the shape of the screen. */
  function look() {
    const far = Math.max(15.5, (APART + R + 0.5) / (Math.tan((camera.fov * Math.PI) / 360) * camera.aspect) + 1.2);
    camera.position.set(Math.sin(swing) * far, far * 0.3 + 0.9, Math.cos(swing) * far);
    camera.lookAt(0, 1.45, 0);
    camera.updateMatrixWorld();
  }

  /* Warm up while still off screen, so that nothing stutters when it arrives. */
  renderer.compile(scene, camera);

  return {
    set,
    turn: (a) => {
      turn = a;
      awake = true;
    },
    /* Where each table's front edge is, from 0 to 1 across and down. */
    places: () => [0, 1, 2].map((k) => {
      v.set(middle(k), 0, R).project(camera);
      return [(v.x + 1) / 2, (1 - v.y) / 2];
    }),
    size(w, height, ratio) {
      renderer.setPixelRatio(ratio);
      renderer.setSize(w, height, false);
      camera.aspect = w / height;
      camera.updateProjectionMatrix();
      look();
      awake = true;
    },
    frame(dt) {
      if (!awake) return false;
      if (calm) for (let i = 0; i < 400; i++) step(1 / 60);
      awake = step(Math.min(dt, 1 / 30)) && !calm;
      renderer.render(scene, camera);
      return awake;
    },
  };
}
