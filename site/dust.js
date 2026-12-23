/* A field of fine points with weight, on the GPU. One point is one real market day. */

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const DEPTH = 3.2; // distance from the eye to the page

const NOISE = `
float h(float n){return fract(sin(n*12.9898)*43758.5453);}
vec3 seeds(int i){float n=float(i%65521)*.0137+float(i/65521)*3.1;return vec3(h(n),h(n+1.7),h(n+4.3));}
vec3 drift(vec3 p,float t){return vec3(sin(p.y*3.1+t*.43)+sin(p.z*2.3-t*.31),sin(p.x*2.7-t*.37)+sin(p.z*3.7+t*.29),sin(p.x*3.3+t*.33)+sin(p.y*2.9-t*.41));}`;
const VIEW = `
uniform vec2 u_turn,u_lean;uniform vec3 u_pivot;uniform float u_aspect;
vec3 turn(vec3 p){p-=u_pivot;float a=u_turn.x+u_lean.x,b=u_turn.y+u_lean.y;
p.xz=mat2(cos(a),-sin(a),sin(a),cos(a))*p.xz;p.yz=mat2(cos(b),-sin(b),sin(b),cos(b))*p.yz;return p+u_pivot;}
vec2 flat2(vec3 p){return p.xy*${DEPTH.toFixed(1)}/max(${DEPTH.toFixed(1)}-p.z,.1);}`;

const MOVE = `#version 300 es
precision highp float;
layout(location=0) in vec3 a_pos;layout(location=1) in vec3 a_vel;layout(location=2) in vec4 a_ink;
layout(location=3) in vec4 a_from;layout(location=4) in vec4 a_to;layout(location=5) in vec4 a_fromInk;layout(location=6) in vec4 a_toInk;
uniform float u_mix,u_dt,u_time,u_push,u_snap;uniform vec4 u_hand;
out vec3 v_pos;out vec3 v_vel;out vec4 v_ink;
${NOISE}${VIEW}
void main(){
  vec3 s=seeds(gl_VertexID);
  float m=clamp(u_mix*1.45-s.x*.45,0.,1.);m=m*m*(3.-2.*m);
  vec3 to=mix(a_from.xyz,a_to.xyz,m);
  vec3 d=drift(to+s*.6,u_time);
  to+=d*.0022+(s-.5+d*.22)*vec3(.55,.42,.7)*m*(1.-m);
  float k=mix(20.,62.,s.y);
  vec3 f=(to-a_pos)*k-a_vel*(1.65*sqrt(k));
  vec2 away=flat2(turn(a_pos))-u_hand.xy;float r=length(away);
  float near=exp(-r*r*34.)*u_push;
  f.xy+=near*(away/(r+.02)*7.+u_hand.zw*3.4);f.z+=near*(s.z-.3)*7.;
  v_vel=a_vel+f*u_dt;v_pos=a_pos+v_vel*u_dt;
  vec4 ink=vec4(mix(a_fromInk.rgb,a_toInk.rgb,m)*mix(a_fromInk.a,a_toInk.a,m),mix(a_from.w,a_to.w,m));
  v_ink=mix(a_ink,ink,1.-exp(-u_dt*7.));
  if(u_snap>.5){v_pos=to;v_vel=vec3(0);v_ink=ink;}
}`;
const DRAW = `#version 300 es
precision highp float;
layout(location=0) in vec3 a_pos;layout(location=2) in vec4 a_ink;
uniform float u_ratio,u_sweep,u_shade;out vec3 v_c;out float v_soft;
${VIEW}
void main(){
  vec3 p=turn(a_pos);vec2 q=flat2(p);float s=${DEPTH.toFixed(1)}/max(${DEPTH.toFixed(1)}-p.z,.1);
  gl_Position=vec4(q.x/u_aspect,q.y,0,1);
  float px=a_ink.w*u_ratio*mix(1.,s,.8);
  gl_PointSize=max(px,1.);v_soft=px;
  float lit=1.+1.6*exp(-pow((a_pos.x-u_sweep)*7.,2.))*u_shade;
  v_c=a_ink.rgb*min(px,1.)*lit;
}`;
const DOT = `#version 300 es
precision mediump float;in vec3 v_c;in float v_soft;out vec4 o;
void main(){float r=length(gl_PointCoord-.5)*2.;float a=v_soft<2.?1.:smoothstep(1.,1.-2./v_soft,r);o=vec4(v_c*a,a*min(.6,max(v_c.r,max(v_c.g,v_c.b))));}`;

export async function loadDays(url, step = 1) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status}`);
  const raw = new Uint8Array(await new Response(res.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
  const size = new DataView(raw.buffer).getUint32(0, true);
  const markets = JSON.parse(new TextDecoder().decode(raw.subarray(4, 4 + size)));
  let at = 4 + size;
  const days = [];
  markets.forEach(([, n, first, last], row) => {
    const shape = new Float32Array(n);
    for (let i = 0, v = 0; i < n; i++) shape[i] = (v = (v + raw[at + i]) & 255) / 255;
    const move = new Int8Array(raw.buffer, at + n, n);
    at += 2 * n;
    let sum = 0;
    const smooth = shape.map((v, i) => {
      sum += v - (i >= 9 ? shape[i - 9] : 0);
      return sum / Math.min(i + 1, 9);
    });
    for (let i = 0; i < n; i += step) days.push([row, first + ((last - first) * i) / (n - 1), smooth[Math.min(i + 4, n - 1)], move[i] / 127]);
  });
  return { days, span: Math.max(...markets.map((m) => m[3])) };
}

export class Dust {
  constructor(canvas, count) {
    const gl = (this.gl = canvas.getContext("webgl2", { alpha: true, antialias: false, premultipliedAlpha: true, powerPreference: "high-performance", failIfMajorPerformanceCaveat: true }));
    if (!gl) throw new Error("no WebGL2");
    this.canvas = canvas;
    this.count = count;
    this.turn = [0, 0];
    this.lean = [0, 0];
    this.pivot = [0, 0, 0];
    this.hand = [9, 9, 0, 0];
    this.push = 0;
    this.shade = 1;
    this.time = 0;
    this.snap = true;
    this.moveP = this.program(MOVE, `#version 300 es\nprecision mediump float;out vec4 o;void main(){o=vec4(0);}`, ["v_pos", "v_vel", "v_ink"]);
    this.drawP = this.program(DRAW, DOT);
    this.state = [0, 1].map(() => {
      const b = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.bufferData(gl.ARRAY_BUFFER, count * 40, gl.DYNAMIC_COPY);
      return b;
    });
    gl.bindBuffer(gl.ARRAY_BUFFER, null);
    this.tf = gl.createTransformFeedback();
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  }

  program(vs, fs, out) {
    const gl = this.gl;
    const p = gl.createProgram();
    [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]].forEach(([type, src]) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    });
    if (out) gl.transformFeedbackVaryings(p, out, gl.INTERLEAVED_ATTRIBS);
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const at = {};
    for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) {
      const { name } = gl.getActiveUniform(p, i);
      at[name] = gl.getUniformLocation(p, name);
    }
    return { p, at };
  }

  /* A layout is where every point rests, how big it is and what colour. */
  layout({ pos, ink }) {
    const gl = this.gl;
    return [pos, ink].map((data) => {
      const b = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      return b;
    });
  }
  drop(layout) {
    layout?.forEach((b) => this.gl.deleteBuffer(b));
  }

  resize(w, h, ratio) {
    this.canvas.width = Math.round(w * ratio);
    this.canvas.height = Math.round(h * ratio);
    this.ratio = ratio;
    this.grow = clamp(Math.sqrt(w * h) / 1400, 1, 2.4); // points keep their share of a very large screen
    this.aspect = w / h;
  }

  /* Where a point in the scene lands on the page, from -1 to 1 up and down. */
  project([x, y, z]) {
    const [a, b] = [this.turn[0] + this.lean[0], this.turn[1] + this.lean[1]];
    const [px, py, pz] = this.pivot;
    [x, y, z] = [x - px, y - py, z - pz];
    [x, z] = [x * Math.cos(a) + z * Math.sin(a), -x * Math.sin(a) + z * Math.cos(a)];
    [y, z] = [y * Math.cos(b) + z * Math.sin(b), -y * Math.sin(b) + z * Math.cos(b)];
    const s = DEPTH / Math.max(DEPTH - z - pz, 0.1);
    return [(x + px) * s, (y + py) * s, s];
  }

  frame(dt, from, to, mix) {
    const gl = this.gl;
    const attr = (buffer, loc, size, type, norm, stride, offset) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, type, norm, stride, offset);
    };
    const view = ({ at }) => {
      gl.uniform2fv(at.u_turn, this.turn);
      gl.uniform2fv(at.u_lean, this.lean);
      gl.uniform3fv(at.u_pivot, this.pivot);
      gl.uniform1f(at.u_aspect, this.aspect);
    };
    const bindState = (b) => {
      attr(b, 0, 3, gl.FLOAT, false, 40, 0);
      attr(b, 1, 3, gl.FLOAT, false, 40, 12);
      attr(b, 2, 4, gl.FLOAT, false, 40, 24);
    };
    const steps = !this.snap && dt > 0.02 ? 2 : 1;
    gl.useProgram(this.moveP.p);
    view(this.moveP);
    const { at } = this.moveP;
    gl.uniform1f(at.u_mix, mix);
    gl.uniform1f(at.u_push, this.push);
    gl.uniform4fv(at.u_hand, this.hand);
    gl.uniform1f(at.u_snap, this.snap ? 1 : 0);
    gl.uniform1f(at.u_dt, dt / steps);
    attr(from[0], 3, 4, gl.FLOAT, false, 0, 0);
    attr(to[0], 4, 4, gl.FLOAT, false, 0, 0);
    attr(from[1], 5, 4, gl.UNSIGNED_BYTE, true, 0, 0);
    attr(to[1], 6, 4, gl.UNSIGNED_BYTE, true, 0, 0);
    gl.enable(gl.RASTERIZER_DISCARD);
    for (let i = 0; i < steps; i++) {
      this.time += dt / steps;
      gl.uniform1f(at.u_time, this.time);
      bindState(this.state[0]);
      gl.bindBuffer(gl.ARRAY_BUFFER, null);
      gl.bindTransformFeedback(gl.TRANSFORM_FEEDBACK, this.tf);
      gl.bindBufferBase(gl.TRANSFORM_FEEDBACK_BUFFER, 0, this.state[1]);
      gl.beginTransformFeedback(gl.POINTS);
      gl.drawArrays(gl.POINTS, 0, this.count);
      gl.endTransformFeedback();
      gl.bindBufferBase(gl.TRANSFORM_FEEDBACK_BUFFER, 0, null);
      gl.bindTransformFeedback(gl.TRANSFORM_FEEDBACK, null);
      this.state.reverse();
    }
    gl.disable(gl.RASTERIZER_DISCARD);
    [1, 3, 4, 5, 6].forEach((l) => gl.disableVertexAttribArray(l));

    gl.useProgram(this.drawP.p);
    view(this.drawP);
    gl.uniform1f(this.drawP.at.u_ratio, this.ratio * this.grow);
    gl.uniform1f(this.drawP.at.u_shade, this.shade);
    gl.uniform1f(this.drawP.at.u_sweep, this.snap ? 99 : ((this.time * 0.32) % 7) - 3.2);
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    bindState(this.state[0]);
    gl.disableVertexAttribArray(1);
    gl.drawArrays(gl.POINTS, 0, this.count);
    this.snap = false;
  }

  /* Throws the points out so that they fall into place. */
  scatter(amount) {
    const gl = this.gl;
    const data = new Float32Array(this.count * 10);
    const r = () => Math.random() - 0.5;
    for (let i = 0; i < this.count; i++) data.set([r() * 2 * this.aspect * amount, r() * 2 * amount, r() * 2 * amount, r(), r(), r(), 0.02, 0.03, 0.04, 1], i * 10);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.state[0]);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, data);
    gl.bindBuffer(gl.ARRAY_BUFFER, null);
    this.snap = false;
  }
}

/* Layouts. Boxes are in pixels, so that the points line up with the labels on the page. */
const PALE = [224, 235, 229];
const ASH = [118, 138, 129];
const GREEN = [24, 214, 142];
const AMBER = [238, 168, 72];
const LIGHT = [-0.52, 0.62, 0.59];

const noise = (i, k) => {
  const n = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453;
  return n - Math.floor(n);
};

export function makeLayouts({ days, span }, ideas, { W, H }) {
  const N = days.length;
  const count = ideas.length;
  const per = Math.floor(N / count);
  const owner = new Uint16Array(N); // which idea a point belongs to, spread evenly
  const place = new Uint16Array(N); // and its number within that idea
  for (let i = 0; i < N; i++) {
    owner[i] = (i * 71) % count;
    place[i] = Math.floor(i / count);
  }
  const A = W / H;
  const wx = (px) => ((2 * px) / W - 1) * A;
  const wy = (py) => 1 - (2 * py) / H;
  const wr = (px) => (2 * px) / H;
  const small = W < 760;
  const blank = () => ({ pos: new Float32Array(N * 4), ink: new Uint8Array(N * 4) });
  const put = (out, i, x, y, z, s, c, a) => {
    out.pos[i * 4] = x;
    out.pos[i * 4 + 1] = y;
    out.pos[i * 4 + 2] = z;
    out.pos[i * 4 + 3] = s;
    for (let k = 0; k < 3; k++) out.ink[i * 4 + k] = c[k];
    out.ink[i * 4 + 3] = clamp(a) * 255;
  };

  /* Each market's history as a ridge, oldest day on the left. */
  function land({ base, rise, height, fade }) {
    const out = blank();
    const rows = 22;
    days.forEach(([row, day, shape, move], i) => {
      const back = (row + 0.5) / rows;
      const z = 0.35 - back * 4.4 + move * 0.13;
      const s = DEPTH / (DEPTH - z);
      const x = ((day / span) * 2 - 1) * A * 1.06 + (noise(i, 1) - 0.5) * 0.006;
      const y = base + rise * back + shape * height * (0.72 + back * 0.5) + move * 0.035;
      const big = Math.abs(move);
      const loose = noise(i, 2) < 0.16;
      const lift = loose ? noise(i, 3) ** 2 * 0.1 : 0;
      put(out, i, x / s, (y + lift) / s, z, loose ? 1 : 1.15 + big * 1.1, move > 0 ? GREEN : PALE, (1 - back * fade) * (loose ? 0.3 : 0.34 + big * 0.66));
    });
    return out;
  }

  /* A ball of dust, lit from the upper left. */
  function ball(out, i, k, n, [x, y, z], r, color, shine) {
    const u = (k + 0.5) / n;
    const t = k * 2.399963 + (noise(i, 15) - 0.5) * 0.5;
    const ny = clamp(1 - 2 * u + (noise(i, 16) - 0.5) * 0.03, -1, 1);
    const ring = Math.sqrt(1 - ny * ny);
    const [nx, nz] = [Math.cos(t) * ring, Math.sin(t) * ring];
    const halo = k % 8 === 0;
    const far = halo ? 1.04 + noise(i, 4) ** 3 * 0.9 : 0.97 + noise(i, 5) * 0.06;
    const lit = Math.max(0, nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]);
    const rim = (1 - Math.abs(nz)) ** 3 * 0.35;
    const a = halo ? 0.34 : nz < -0.1 ? 0.06 : 0.17 + lit ** 1.4 * 1.05 + rim;
    const dot = clamp(r * H * 0.02, 1.05, 1.5);
    put(out, i, x + nx * r * far, y + ny * r * far, z + nz * r * far, halo ? 1 : dot, color, a * shine);
  }
  /* Ideas that matter more in a scene can be drawn with more of the points. */
  function balls(seats, share) {
    const out = blank();
    if (!share) {
      for (let i = 0; i < N; i++) {
        const s = seats[owner[i]];
        ball(out, i, place[i], per + 1, s.at, s.r, s.color, s.shine ?? 1);
      }
      return { ...out, seats };
    }
    const parts = seats.map((_, i) => share(ideas[i]));
    const all = parts.reduce((a, b) => a + b, 0);
    const has = parts.map((v) => Math.floor((v / all) * N));
    const used = has.map(() => 0);
    const lots = has.flatMap((n, i) => Array(Math.max(1, Math.round((n / N) * 4096))).fill(i));
    for (let i = 0, open = 0; i < N; i++) {
      let id = lots[(i * 1597) % lots.length];
      if (used[id] >= has[id]) {
        while (open < has.length - 1 && used[open] >= has[open]) open++;
        id = open;
      }
      const s = seats[id];
      ball(out, i, used[id]++ % Math.max(has[id], 1), Math.max(has[id], 1), s.at, s.r, s.color, s.shine ?? 1);
    }
    return { ...out, seats };
  }
  const tint = (d) => (d.kind === 2 ? GREEN : d.kind === 1 ? PALE : ASH);

  /* Equal seats in rows, centred. */
  function rows(list, box, most = 99) {
    let cols = 1;
    let gap = 0;
    for (let c = 1; c <= list.length; c++) {
      const g = Math.min(box.w / c, box.h / Math.ceil(list.length / c), most);
      if (g > gap) [cols, gap] = [c, g];
    }
    const lines = Math.ceil(list.length / cols);
    return list.map((d, k) => {
      const line = Math.floor(k / cols);
      const inLine = line === lines - 1 ? list.length - line * cols : cols;
      return { d, x: box.x + box.w / 2 + ((k % cols) - (inLine - 1) / 2) * gap, y: box.y + box.h / 2 + (line - (lines - 1) / 2) * gap, r: gap * 0.36 };
    });
  }
  const seatsFrom = (list, extra = () => ({})) => {
    const seats = [];
    list.forEach((s) => (seats[s.d.i] = { at: [wx(s.x), wy(s.y), 0], r: wr(s.r), color: tint(s.d), px: s, ...extra(s) }));
    return seats;
  };

  const root = (v) => Math.sign(v) * Math.sqrt(Math.abs(v)); // spreads the crowd near zero
  const up = (v) => (root(Math.max(v, -0.07)) - root(-0.08)) / (root(1.25) - root(-0.08));
  const pct = (v) => `${Math.round(v * 100)}%`.replace("-", "\u2212");

  return {
    small,
    hero: () => land({ base: -0.99, rise: small ? 0.4 : 0.5, height: small ? 0.34 : 0.42, fade: 0.66 }),
    days: () => land({ base: -0.96, rise: 0.78, height: small ? 0.42 : 0.62, fade: 0.5 }),

    ideas: (box) => balls(seatsFrom(rows([...ideas].sort((a, b) => b.kind - a.kind || a.i - b.i), box))),
    eleven(box) {
      const cols = small ? 3 : 6;
      const list = ideas.filter((d) => d.state).sort((a, b) => b.state - a.state || b.kind - a.kind);
      const lines = Math.ceil(list.length / cols);
      const cell = { w: Math.min(box.w / cols, 196), h: Math.min((box.h * 0.8) / lines, 210) };
      const r = Math.min(cell.w * 0.36, (cell.h - (small ? 42 : 66)) / 2);
      const kept = list.map((d, k) => {
        const line = Math.floor(k / cols);
        const inLine = line === lines - 1 ? list.length - line * cols : cols;
        return { d, x: box.x + box.w / 2 + ((k % cols) - (inLine - 1) / 2) * cell.w, y: box.y + line * cell.h + r, r };
      });
      const used = lines * cell.h;
      const low = { x: box.x, y: box.y + used, w: box.w, h: Math.min(box.h - used, 150) };
      const rest = rows(ideas.filter((d) => !d.state), low, 30);
      return balls(seatsFrom([...kept, ...rest], (s) => ({ shine: s.d.state ? 1 : 0.42 })), (d) => (d.state ? 60 : 1));
    },
    two(box) {
      const won = ideas.filter((d) => d.state === 3);
      const veto = ideas.find((d) => d.state === 2);
      const free = box.h * 0.9 - 92; // room for the names below
      const r = Math.min(box.w * (small ? 0.19 : 0.15), free / 2.16); // the names start 0.16 of a radius below
      const mid = box.y + (free - r * 0.16) / 2;
      const step = box.w * 0.27;
      const cx = box.x + box.w / 2;
      const apart = Math.max(r, 74); // room for the names on a short screen
      const seats = won.map((d, k) => ({ d, x: small ? cx + (k ? 1 : -1) * step : cx + (k ? 0.45 : -2) * apart, y: small ? mid - r * 0.35 : mid, r }));
      seats.push({ d: veto, x: cx + (small ? 0 : apart * 2.5), y: small ? mid + r * 1.75 : mid + r * 0.5, r: r * 0.36 });
      const rest = rows(ideas.filter((d) => d.state < 2), { x: box.x, y: box.y + box.h * 0.93, w: box.w, h: box.h * 0.07 }, 16);
      return balls(seatsFrom([...seats, ...rest], (s) => (s.d === veto ? { color: AMBER } : { shine: s.d.state === 3 ? 1 : 0.3 })), (d) => (d.state === 3 ? 900 : d.state === 2 ? 110 : 2));
    },

    /* The views a visitor can choose. */
    map(box) {
      const x = (v) => box.x + (v / 0.8) * box.w;
      const y = (v) => box.y + box.h - up(v) * box.h;
      const r = clamp(box.w / 120, 4.5, 9);
      return {
        ...balls(seatsFrom(ideas.map((d) => ({ d, x: x(d.fall), y: y(d.growth), r: d.state >= 2 ? r * 1.7 : d.state ? r * 1.35 : r })))),
        rules: [0, 0.05, 0.25, 0.5, 1].map((v) => ({ y: y(v), text: pct(v) })),
        ticks: (small ? [0.4, 0.6, 0.8] : [0.2, 0.4, 0.6, 0.8]).map((v) => ({ x: x(v), text: pct(v) })),
        foot: "Worst fall",
        notes: ideas.filter((d) => d.state >= 2).map((d) => ({ x: x(d.fall), y: y(d.growth), r: r * 1.7, text: d.name.split(",")[0] })),
      };
    },
    rank(box, by) {
      const order = [...ideas].sort((a, b) => b[by] - a[by]);
      const values = order.map((d) => d[by]);
      const [lo, hi] = [Math.min(0, ...values), Math.max(...values)];
      const y = (v) => box.y + box.h - ((v - lo) / (hi - lo)) * box.h;
      const step = box.w / count;
      const out = blank();
      const seats = [];
      order.forEach((d, k) => {
        const px = { x: box.x + (k + 0.5) * step, y: y(d[by]), r: step };
        seats[d.i] = { px, at: [wx(px.x), wy(px.y), 0], color: tint(d), zero: wy(y(0)), wide: wr(step * 0.62) };
      });
      for (let i = 0; i < N; i++) {
        const s = seats[owner[i]];
        const edge = place[i] % 7 === 0;
        const v = edge ? 1 - noise(i, 7) * 0.012 : noise(i, 6);
        put(out, i, s.at[0] + (noise(i, 8) - 0.5) * s.wide, s.zero + (s.at[1] - s.zero) * v, (noise(i, 9) - 0.5) * 0.05, edge ? 1.35 : 1.05, s.color, edge ? 1 : 0.16 + v * v * 0.5);
      }
      const plain = by === "sharpe";
      const marks = plain ? [0, 0.5, 1, 1.5, 2] : [0, 0.25, 0.5, 0.75, 1];
      return { ...out, seats, rules: marks.filter((v) => v <= hi).map((v) => ({ y: y(v), text: plain ? String(v) : pct(v) })), foot: by === "fall" ? "Deepest fall first" : "Highest first" };
    },
    groups(box, of) {
      const cols = small ? 2 : of.length;
      const lines = Math.ceil(of.length / cols);
      const cell = { w: box.w / cols, h: box.h / lines };
      const most = Math.max(...of.map((g) => g.list.length));
      const gap = Math.min(Math.min(cell.w, cell.h - 52) / (2.15 * Math.sqrt(most)), small ? 14 : 27);
      const heads = [];
      const list = of.flatMap((g, n) => {
        const cx = box.x + ((n % cols) + 0.5) * cell.w;
        const cy = box.y + (Math.floor(n / cols) + 0.5) * cell.h + 20;
        heads.push({ x: cx, y: cy - gap * Math.sqrt(g.list.length) - gap - 44, text: g.name, count: g.list.length });
        return g.list.map((d, k) => {
          const a = k * 2.399963;
          const far = gap * Math.sqrt(k + 0.35);
          return { d, x: cx + Math.cos(a) * far, y: cy + Math.sin(a) * far, r: gap * 0.74 };
        });
      });
      return { ...balls(seatsFrom(list)), heads };
    },
    space(box) {
      const low = H < 560; // a phone on its side, which has no chapters
      const side = Math.min(wr(box.w) * 0.33, low ? wr(box.h) * 0.36 : (wr(box.h) * 0.34 - wr(30)) / 0.85); // the names of the axes stay above the chapters at every angle
      const high = wr(box.h) * (low ? 0.27 : 0.46);
      const cy = wy(box.y + box.h * (low ? 0.7 : 0.66));
      const out = blank();
      const seats = [];
      ideas.forEach((d) => {
        const at = [(d.fall / 0.8) * 2 * side - side, cy + up(d.growth) * high, side - clamp((d.sharpe + 0.7) / 2.75) * 2 * side];
        seats[d.i] = { at, r: (small ? 0.02 : 0.026) * (d.state >= 2 ? 1.7 : d.state ? 1.3 : 1), color: tint(d) };
      });
      for (let i = 0; i < N; i++) {
        const s = seats[owner[i]];
        const k = place[i];
        if (k % 3) ball(out, i, Math.floor((k * 2) / 3), Math.ceil(((per + 1) * 2) / 3), s.at, s.r, s.color, 1);
        else if (k % 2) put(out, i, s.at[0], cy + (s.at[1] - cy) * noise(i, 10), s.at[2], 1, s.color, 0.3);
        else {
          const line = Math.floor(noise(i, 11) * 9) / 4 - 1;
          const along = noise(i, 12) * 2 - 1;
          put(out, i, (k % 4 ? line : along) * side, cy, (k % 4 ? along : line) * side, 1, ASH, 0.32);
        }
      }
      const e = side * 1.12;
      return { ...out, seats, pivot: [0, cy + high * 0.42, 0], axes: [[[-side, cy, e], [side, cy, e], "Worst fall"], [[e, cy, side], [e, cy, -side], "Return for risk"], [[-side, cy, -side], [-side, cy + high, -side], "Growth"]] };
    },
    numbers(box, by) {
      const order = [...ideas].sort((a, b) => b[by] - a[by]);
      const cols = small ? 6 : 12;
      const cell = { w: box.w / cols, h: box.h / Math.ceil(count / cols) };
      const most = Math.max(...order.map((d) => Math.abs(d[by])));
      const out = blank();
      const seats = [];
      order.forEach((d, k) => {
        const x = box.x + (k % cols) * cell.w;
        const y = box.y + Math.floor(k / cols) * cell.h;
        seats[d.i] = { px: { x: x + cell.w * 0.42, y: y + cell.h * 0.4, r: cell.h * 0.4 }, num: { x, y }, at: [wx(x), wy(y + cell.h * (small ? 0.94 : 0.84)), 0], long: wr(cell.w * 0.82), part: Math.abs(d[by]) / most, color: d[by] < 0 ? AMBER : tint(d) };
      });
      for (let i = 0; i < N; i++) {
        const s = seats[owner[i]];
        const on = place[i] % 4;
        put(out, i, s.at[0] + s.long * noise(i, 13) * (on ? Math.max(s.part, 0.012) : 1), s.at[1] + (noise(i, 14) - 0.5) * wr(on ? 2.4 : 1), 0, on ? 1.15 : 1, on ? s.color : ASH, on ? 0.8 : 0.16);
      }
      return { ...out, seats };
    },
  };
}
