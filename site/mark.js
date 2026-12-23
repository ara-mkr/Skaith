/* Loose dust gathers into the eye, the candle drops in, then both turn solid.
   The graphics chip places every point from one number: how far the visitor has scrolled. */

const VS = `#version 300 es
precision highp float;
layout(location=0) in vec2 a_to;layout(location=1) in vec4 a_seed;layout(location=2) in float a_candle;
uniform float u_p,u_time,u_dot,u_push,u_side;uniform vec2 u_size,u_at,u_hand;
out float v_lit,v_alpha;
void main(){
  /* The cloud: a slow spiral that fills the screen. */
  float turn=a_seed.x*6.2832+u_time*(.04+.09*(1.-a_seed.y));
  float far=sqrt(a_seed.y);
  vec2 cloud=u_size*.5+vec2(cos(turn),sin(turn)*.62)*far*max(u_size.x,u_size.y)*.66
    +vec2(sin(u_time*.5+a_seed.z*40.),cos(u_time*.4+a_seed.w*40.))*14.;
  /* The eye gathers first. The candle falls from above after it. Every point is home by 0.87, before the solid mark appears. */
  float start=mix(.04+a_seed.z*.34,.4+a_seed.z*.12+a_to.y*.0005,a_candle);
  float m=clamp((u_p-start)/.3,0.,1.);m=m*m*(3.-2.*m);
  vec2 home=u_at+a_to*u_side/100.;
  vec2 from=mix(cloud,vec2(home.x+(a_seed.x-.5)*u_side*.5,-u_size.y*(.15+a_seed.y*.6)),a_candle*smoothstep(.25,.4,u_p));
  vec2 p=mix(from,home,m);
  vec2 d=home-u_size*.5;
  p+=vec2(-d.y,d.x)*sin(m*3.1416)*.55*(1.-a_candle)*(a_seed.w*.8+.2);
  p+=vec2(sin(u_time*1.3+a_seed.x*50.),cos(u_time*1.1+a_seed.y*50.))*(.6+2.*(1.-m));
  vec2 away=p-u_hand;float r=length(away);
  p+=away/(r+1.)*exp(-r*r/(u_side*u_side*.012))*u_push*u_side*.09;
  gl_Position=vec4(p.x/u_size.x*2.-1.,1.-p.y/u_size.y*2.,0,1);
  float glint=exp(-pow((a_to.x+a_to.y*.35)/22.-(mod(u_time*.55,7.)-1.),2.))*m;
  v_lit=clamp(m*.95+glint*.6,0.,1.4);
  v_alpha=mix(.16+.5*a_seed.w*a_seed.w,.95,m);
  gl_PointSize=u_dot*mix(.55+a_seed.z*.9,1.,m);
}`;
const FS = `#version 300 es
precision mediump float;in float v_lit,v_alpha;uniform float u_fade;out vec4 o;
void main(){
  float a=smoothstep(.5,.28,length(gl_PointCoord-.5))*v_alpha*u_fade;
  vec3 c=mix(vec3(.62,.72,.67),vec3(.071,.702,.455),min(v_lit,1.));
  c=mix(c,vec3(.78,1.,.9),max(v_lit-1.,0.)*1.6);
  o=vec4(c*a,a);
}`;

/* Random points inside the mark, read back from a drawing of it, in its own 100 by 100 units. */
async function shape(count) {
  const svg = await (await fetch("mark.svg")).text();
  const [eye, candle] = [...svg.matchAll(/ d="([^"]+)"/g)].map((m) => new Path2D(m[1]));
  const N = 400;
  const c = document.createElement("canvas");
  c.width = c.height = N;
  const pen = c.getContext("2d", { willReadFrequently: true });
  pen.scale(N / 100, N / 100);
  const inside = (draw) => {
    pen.clearRect(0, 0, 100, 100);
    pen.save();
    draw();
    pen.restore();
    const data = pen.getImageData(0, 0, N, N).data;
    const found = [];
    for (let i = 3; i < data.length; i += 4) if (data[i] > 127) found.push((i - 3) / 4);
    return found;
  };
  const ring = inside(() => {
    pen.clip(new Path2D("M-10-10H38V110H-10ZM62-10H110V110H62Z")); // the eye stops short of the candle
    pen.fill(eye, "evenodd");
  });
  const stick = inside(() => pen.fill(candle));
  const to = new Float32Array(count * 2);
  const seed = new Float32Array(count * 4);
  const part = new Float32Array(count);
  const share = ring.length / (ring.length + stick.length);
  for (let i = 0; i < count; i++) {
    const isCandle = i >= count * share;
    const from = isCandle ? stick : ring;
    const at = from[(Math.random() * from.length) | 0];
    to.set([(((at % N) + Math.random()) * 100) / N, ((((at / N) | 0) + Math.random()) * 100) / N], i * 2);
    seed.set([Math.random(), Math.random(), Math.random(), Math.random()], i * 4);
    part[i] = isCandle ? 1 : 0;
  }
  return { to, seed, part };
}

export async function makeMark(canvas, count) {
  const gl = canvas.getContext("webgl2", { alpha: true, antialias: false, premultipliedAlpha: true });
  if (!gl) throw new Error("no WebGL2");
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    gl.attachShader(program, s);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const { to, seed, part } = await shape(count);
  [[to, 2], [seed, 4], [part, 1]].forEach(([data, size], i) => {
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(i, size, gl.FLOAT, false, 0, 0);
  });
  const u = Object.fromEntries(["p", "time", "dot", "push", "size", "at", "hand", "side", "fade"].map((n) => [n, gl.getUniformLocation(program, `u_${n}`)]));
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

  return {
    /* at: the mark's top left corner and side, in CSS pixels of the canvas. */
    size(w, h, ratio, at) {
      canvas.width = Math.round(w * ratio);
      canvas.height = Math.round(h * ratio);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform2f(u.size, w, h);
      gl.uniform2f(u.at, at.x, at.y);
      gl.uniform1f(u.side, at.side);
      /* Dots just big enough for the finished mark to close up. */
      gl.uniform1f(u.dot, Math.max(1.6, (at.side * 0.7) / Math.sqrt(count)) * ratio);
    },
    draw(p, time, fade, hand, push) {
      gl.uniform1f(u.p, p);
      gl.uniform1f(u.time, time);
      gl.uniform1f(u.fade, fade);
      gl.uniform2f(u.hand, hand[0], hand[1]);
      gl.uniform1f(u.push, push);
      gl.clear(gl.COLOR_BUFFER_BIT);
      if (fade > 0) gl.drawArrays(gl.POINTS, 0, count);
    },
  };
}
