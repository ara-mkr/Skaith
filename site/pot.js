/* The pot in 3D: one coin for every dollar. */
import * as T from "./vendor/three.js";

const MOST = 1000;
const LOOSE = 600; // coins that can be falling at once
const HIGH = 20; // coins in a stack
const THICK = 0.13;
const FLOOR = -9;

/* Stacks sit on a hexagon grid, nearest the middle first. */
const spots = [];
for (let q = -6; q <= 6; q++) for (let r = -6; r <= 6; r++) spots.push([(q + r / 2) * 1.12, r * 0.97]);
spots.sort((a, b) => Math.hypot(...a) - Math.hypot(...b) || Math.atan2(a[1], a[0]) - Math.atan2(b[1], b[0]));

export function makePot(canvas, calm) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const scene = new T.Scene();
  const pmrem = new T.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new T.RoomEnvironment(), 0.03).texture;
  scene.environmentIntensity = 0.42;
  const camera = new T.PerspectiveCamera(30, 1, 0.1, 80);

  const p = (x, y) => new T.Vector2(x, y);
  const h = THICK / 2;
  const shape = new T.LatheGeometry([p(0, -h * 0.72), p(0.4, -h * 0.72), p(0.415, -h), p(0.485, -h), p(0.5, -h * 0.8), p(0.5, h * 0.8), p(0.485, h), p(0.415, h), p(0.4, h * 0.72), p(0, h * 0.72)], 56);
  const metal = new T.MeshStandardMaterial({ color: "#dfe8ec", metalness: 1, roughness: 0.27 });
  const coins = new T.InstancedMesh(shape, metal, MOST + LOOSE);
  coins.instanceMatrix.setUsage(T.DynamicDrawUsage);
  coins.castShadow = coins.receiveShadow = true;
  coins.frustumCulled = false;
  scene.add(coins);

  const plate = new T.Mesh(
    new T.LatheGeometry([p(0, -0.42), p(5.1, -0.42), p(5.22, -0.36), p(5.22, -0.07), p(5.15, 0), p(5.0, 0), p(4.97, -0.03), p(0, -0.03)], 160),
    new T.MeshStandardMaterial({ color: "#141f26", metalness: 0.25, roughness: 0.5 }),
  );
  plate.receiveShadow = true;
  scene.add(plate);

  const key = new T.SpotLight("#eaf4fb", 520, 40, 0.62, 0.7);
  key.position.set(-6, 11, 7);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.radius = 5;
  key.shadow.bias = -0.0004;
  key.shadow.camera.near = 4;
  key.shadow.camera.far = 26;
  const rim = new T.SpotLight("#6cb0f7", 700, 40, 0.8, 0.9);
  rim.position.set(8, 5, -8);
  scene.add(key, rim, key.target, rim.target);
  const cool = [new T.Color("#eaf4fb"), new T.Color("#6cb0f7")];
  const hot = [new T.Color("#ff8f86"), new T.Color("#ff3b30")];

  const state = Array.from({ length: MOST + LOOSE }, (_, i) => {
    const [x, z] = spots[Math.floor(i / HIGH)];
    const a = i * 2.4;
    return { home: [x + Math.cos(a) * 0.022, 0.035 + ((i % HIGH) + 0.5) * THICK, z + Math.sin(a) * 0.022], at: [0, FLOOR, 0], v: [0, 0, 0], tilt: 0, spin: a, mode: 0 };
  });
  let want = 0;
  let next = 0;
  let danger = 0;
  let red = 0;
  let far = 9;
  let turn = 0;
  let swing = 0;
  let awake = true;
  const m = new T.Matrix4();
  const q = new T.Quaternion();
  const e = new T.Euler();
  const one = new T.Vector3(1, 1, 1);
  const none = new T.Vector3(0, 0, 0);
  const v = new T.Vector3();

  function set(n, over) {
    n = Math.min(MOST, Math.round(n));
    for (let i = 0; i < MOST; i++) {
      const c = state[i];
      if (i < n && !c.mode) {
        /* Always a new coin from above. Coins that fell keep falling. */
        c.at = [c.home[0], c.home[1] + 3.2 + (i % HIGH) * 0.12 + Math.abs(i - want) * 0.004, c.home[2]];
        c.v = [0, 0, 0];
        c.mode = 1;
      } else if (i >= n && c.mode) {
        const [x, , z] = c.home;
        const l = Math.hypot(x, z) || 1;
        const a = l < 0.2 ? i : Math.atan2(z / l, x / l) + Math.sin(i * 7) * 0.5;
        const f = 4.4 + ((i * 37) % 10) * 0.22;
        const loose = state[MOST + (next++ % LOOSE)];
        Object.assign(loose, { at: c.at, v: [Math.cos(a) * f, 2.2 + ((i * 13) % 7) * 0.25, Math.sin(a) * f], tilt: 0, spin: c.spin, mode: 2 });
        c.at = [0, FLOOR, 0];
        c.mode = 0;
      }
    }
    want = n;
    danger = over ? 1 : 0;
    awake = true;
  }

  function step(dt) {
    let busy = false;
    red += (danger - red) * (1 - Math.exp(-dt * 5));
    if (Math.abs(red - danger) > 0.004) busy = true;
    key.color.lerpColors(cool[0], hot[0], red);
    rim.color.lerpColors(cool[1], hot[1], red);
    state.forEach((c, i) => {
      if (c.mode === 1) {
        const gap = c.at[1] - c.home[1];
        if (gap > 0.0005 || c.v[1] || c.at[0] !== c.home[0]) {
          busy = true;
          c.v[1] -= 26 * dt;
          c.at[1] += c.v[1] * dt;
          const pull = 1 - Math.exp(-dt * 14);
          c.at[0] += (c.home[0] - c.at[0]) * pull;
          c.at[2] += (c.home[2] - c.at[2]) * pull;
          if (c.at[1] <= c.home[1]) {
            c.at[1] = c.home[1];
            c.v[1] = c.v[1] < -1.6 ? -c.v[1] * 0.16 : 0;
            if (!c.v[1]) c.at = [...c.home];
          }
        }
      } else if (c.mode === 2) {
        busy = true;
        c.v[1] -= 20 * dt;
        for (let k = 0; k < 3; k++) c.at[k] += c.v[k] * dt;
        c.tilt += dt * 7;
        const edge = Math.hypot(c.at[0], c.at[2]) < 5.1;
        if (edge && c.at[1] < 0.1 && c.at[1] > -0.5 && c.v[1] < 0) {
          c.at[1] = 0.1;
          c.v[1] *= -0.35;
        }
        if (c.at[1] < FLOOR) c.mode = 0;
      }
      if (c.mode) {
        e.set(c.tilt, c.spin, c.tilt * 0.4);
        m.compose(v.set(...c.at), q.setFromEuler(e), one);
      } else m.compose(none, q.identity(), none);
      coins.setMatrixAt(i, m);
    });
    coins.instanceMatrix.needsUpdate = true;
    const wide = Math.sqrt(Math.max(1, want / HIGH));
    const goal = (10.6 + wide * 1.4) * Math.max(1, 1.25 / camera.aspect);
    far += (goal - far) * (1 - Math.exp(-dt * 3));
    if (Math.abs(goal - far) > 0.004) busy = true;
    swing += (turn - swing) * (1 - Math.exp(-dt * 3.4));
    if (Math.abs(turn - swing) > 0.0006) busy = true;
    camera.position.set(Math.sin(swing + 0.42) * far, far * 0.42, Math.cos(swing + 0.42) * far);
    camera.lookAt(0, 0.75, 0);
    return busy;
  }

  /* Warm up while still off screen, so that nothing stutters when it arrives. */
  renderer.compile(scene, camera);

  return {
    set,
    turn: (a) => {
      turn = a;
      awake = true;
    },
    size(w, height, ratio) {
      renderer.setPixelRatio(ratio);
      renderer.setSize(w, height, false);
      camera.aspect = w / height;
      camera.updateProjectionMatrix();
      awake = true;
    },
    frame(dt) {
      if (!awake) return;
      if (calm) for (let i = 0; i < 400; i++) step(1 / 60);
      awake = step(Math.min(dt, 1 / 30)) && !calm;
      renderer.render(scene, camera);
    },
  };
}
