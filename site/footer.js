/* The footer: the eye and a very large name, made of dust that parts for the pointer. Point at a link and loose dust underlines it. */
import { $, $$, clamp, touch } from "./lib.js";

const VS = `#version 300 es
precision highp float;
layout(location=0) in vec3 a_home;layout(location=1) in vec4 a_seed;layout(location=2) in vec3 a_tint;
uniform vec2 u_size,u_hand,u_kick;uniform vec4 u_eye,u_name,u_line[4];uniform float u_in,u_time,u_push,u_dot,u_reach,u_on[4];
out vec4 v_c;
void main(){
  vec4 box=a_home.z<.5?u_eye:u_name;
  vec2 home=box.xy+a_home.xy*box.zw;
  float free=step(1.5,a_home.z);
  vec2 roam=vec2(fract(a_seed.x+u_time*(.004+.006*a_seed.z)),a_seed.y)*u_size+vec2(sin(u_time*.4+a_seed.z*40.),cos(u_time*.3+a_seed.w*40.))*18.;
  float late=clamp(u_in*1.7-a_seed.x*.4-(home.x/u_size.x)*.3,0.,1.);late=late*late*(3.-2.*late);
  vec2 p=mix(mix(vec2(home.x+(a_seed.x-.5)*u_size.x*.5,home.y-(a_seed.y+.2)*u_size.y*.8),home,late),roam,free);
  p+=vec2(sin(u_time*1.1+a_seed.z*50.),cos(u_time*.9+a_seed.w*50.))*.55*(1.-free);
  /* The nearest loose dust runs to the link being pointed at. */
  float called=0.,near_by=max(260.,u_size.x*.22);
  for(int k=0;k<4;k++){
    vec2 seat=vec2(u_line[k].x+fract(a_seed.x*37.)*u_line[k].z,u_line[k].y+(a_seed.z-.5)*2.4);
    float c=free*smoothstep(0.,1.,u_on[k]*1.5-a_seed.w*.5)*(1.-smoothstep(near_by*.8,near_by,length(roam-seat)));
    p=mix(p,seat,c);called=max(called,c);
  }
  vec2 away=p-u_hand;float r=length(away)+.01;
  float near=exp(-r*r/(u_reach*u_reach))*u_push*(1.-called);
  float wild=.45+a_seed.z*1.1;
  p+=near*wild*(away/r*u_reach*.42+vec2(-away.y,away.x)/r*u_reach*.2+u_kick*u_reach*.5);
  gl_Position=vec4(p.x/u_size.x*2.-1.,1.-p.y/u_size.y*2.,0,1);
  float a=mix(.25+.75*late,mix(.05+.3*a_seed.z*a_seed.z,.95,called),free);
  v_c=vec4(mix(a_tint,vec3(.071,.702,.455),clamp(near*.9+called,0.,1.)),a);
  gl_PointSize=u_dot*(.8+.45*a_seed.w);
}`;
const FS = `#version 300 es
precision mediump float;in vec4 v_c;out vec4 o;
void main(){float a=smoothstep(.5,.25,length(gl_PointCoord-.5))*v_c.a;o=vec4(v_c.rgb*a,a);}`;

/* Random points inside an SVG's shapes, from 0 to 1 across and down, each with its colour. */
async function inside(url, wide) {
  const svg = await (await fetch(url)).text();
  const [x, y, w, h] = svg.match(/viewBox="([^"]+)"/)[1].split(" ").map(Number);
  const c = document.createElement("canvas");
  c.width = wide;
  c.height = Math.round((wide * h) / w);
  const pen = c.getContext("2d", { willReadFrequently: true });
  pen.scale(wide / w, wide / w);
  pen.translate(-x, -y);
  [...svg.matchAll(/<path([^>]+)>/g)].forEach(([, tag]) => {
    pen.save();
    if (tag.includes("mask=")) pen.clip(new Path2D("M-10-10H38V110H-10ZM62-10H110V110H62Z")); // the eye stops short of the candle
    pen.fillStyle = tag.match(/fill="([^"]+)"/)[1];
    pen.fill(new Path2D(tag.match(/ d="([^"]+)"/)[1]), "evenodd");
    pen.restore();
  });
  const px = pen.getImageData(0, 0, c.width, c.height).data;
  const at = [];
  for (let i = 3; i < px.length; i += 4) if (px[i] > 127) at.push((i - 3) / 4);
  return { at, px, w: c.width, h: c.height };
}

export async function start(footer) {
  const canvas = $("canvas", footer);
  const [eye, name] = $$(".sign img", footer);
  const gl = canvas.getContext("webgl2", { alpha: true, antialias: false, premultipliedAlpha: true, failIfMajorPerformanceCaveat: true });
  if (!gl) return;
  const shapes = [await inside("mark.svg", 300), await inside("wordmark.svg", 1500)];
  const COUNT = touch ? 18000 : 46000;
  const FREE = Math.round(COUNT * 0.09);
  const data = new Float32Array(COUNT * 10);
  for (let i = 0; i < COUNT; i++) {
    const free = i < FREE;
    const which = i % 9 < 2 ? 0 : 1;
    const s = shapes[which];
    const at = s.at[(Math.random() * s.at.length) | 0];
    const tint = free ? [0.55, 0.66, 0.61] : [0, 1, 2].map((k) => s.px[at * 4 + k] / 255);
    data.set([((at % s.w) + Math.random()) / s.w, (((at / s.w) | 0) + Math.random()) / s.h, free ? 2 : which, Math.random(), Math.random(), Math.random(), Math.random(), ...tint], i * 10);
  }
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, source);
    gl.compileShader(sh);
    gl.attachShader(program, sh);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
  [[3, 0], [4, 12], [3, 28]].forEach(([n, offset], i) => {
    gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(i, n, gl.FLOAT, false, 40, offset);
  });
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  const u = Object.fromEntries(["size", "hand", "kick", "eye", "name", "line", "in", "time", "push", "dot", "reach", "on"].map((n) => [n, gl.getUniformLocation(program, `u_${n}`)]));

  const place = (el) => {
    const a = canvas.getBoundingClientRect();
    const b = el.getBoundingClientRect();
    return [b.left - a.left, b.top - a.top, b.width, b.height];
  };
  const size = () => {
    const [w, h] = [canvas.clientWidth, canvas.clientHeight];
    const ratio = Math.min(devicePixelRatio || 1, 2);
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    gl.viewport(0, 0, canvas.width, canvas.height);
    const box = place(name);
    gl.uniform2f(u.size, w, h);
    gl.uniform4f(u.eye, ...place(eye));
    gl.uniform4f(u.name, ...box);
    gl.uniform1f(u.dot, clamp(Math.sqrt((box[2] * box[3] * 0.42) / COUNT) * 1.35, 1.3, 5) * ratio);
    gl.uniform1f(u.reach, clamp(box[2] * 0.085, 42, 150));
  };

  let live = false, running = false, seen = 0, then = 0, push = 0, link = null, moved = -9999;
  /* A few links can be underlined at once, so the dust from the last one drifts off while the next one fills. */
  const lines = new Float32Array(16), on = new Float32Array(4), owner = [null, null, null, null];
  let goal = [-9999, -9999], hand = [-9999, -9999], kick = [0, 0];
  const loop = (now) => {
    const dt = Math.min((now - then) / 1000, 0.05);
    then = now;
    const soft = 1 - Math.exp(-dt * 9);
    seen = Math.min(1, seen + dt / 2.1);
    if (hand[0] < -999) hand = [...goal];
    const step = [0, 1].map((k) => (goal[k] - hand[k]) * soft);
    hand = hand.map((v, k) => v + step[k]);
    kick = kick.map((v, k) => v + (clamp(step[k] / 26, -1, 1) - v) * soft);
    push += ((now - moved < 1400 ? 1 : 0) - push) * (1 - Math.exp(-dt * 4));
    on.forEach((v, k) => (on[k] = clamp(v + (link && owner[k] === link ? dt / 0.5 : -dt / 3))));
    gl.uniform1f(u.in, seen);
    gl.uniform1f(u.time, now / 1000);
    gl.uniform1f(u.push, push);
    gl.uniform1fv(u.on, on);
    gl.uniform4fv(u.line, lines);
    gl.uniform2f(u.hand, ...hand);
    gl.uniform2f(u.kick, ...kick);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.POINTS, 0, COUNT);
    running = live;
    if (running) requestAnimationFrame(loop);
  };
  footer.addEventListener("pointermove", (e) => {
    const a = canvas.getBoundingClientRect();
    goal = [e.clientX - a.left, e.clientY - a.top];
    if (performance.now() - moved > 1400) hand = [...goal];
    moved = performance.now();
  }, { passive: true });
  $$("nav a", footer).forEach((a) => {
    const point = () => {
      const [x, y, w, h] = place(a);
      const own = owner.indexOf(a);
      const k = own >= 0 ? own : on.indexOf(Math.min(...on));
      if (own < 0) on[k] = 0;
      owner[k] = a;
      lines.set([x, y + h - 3, w, 0], k * 4);
      link = a;
    };
    const leave = () => link === a && (link = null);
    ["pointerenter", "focus"].forEach((n) => a.addEventListener(n, point));
    ["pointerleave", "blur"].forEach((n) => a.addEventListener(n, leave));
  });
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    live = false;
    footer.classList.remove("live");
  });
  footer.classList.add("live");
  size();
  new ResizeObserver(size).observe(canvas);
  new IntersectionObserver(([e]) => {
    live = e.isIntersecting;
    if (!live || running) return;
    running = true;
    then = performance.now();
    size();
    requestAnimationFrame(loop);
  }, { threshold: 0.12 }).observe(canvas);
}
