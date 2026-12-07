/* The picture itself: a flight through a music-driven geometric tunnel.
   It starts in the dark, then opens into the corridor. Not an overlay. */
const Generated = (() => {
  const VERT = [
    "attribute vec2 aPos;",
    "void main(){ gl_Position = vec4(aPos, 0.0, 1.0); }",
  ].join("\n");

  const FRAG = [
    "precision mediump float;",
    "uniform vec2 uRes;",
    "uniform float uTime;",
    "uniform float uFlight;",
    "uniform float uBass;",
    "uniform float uMid;",
    "uniform float uHigh;",
    "uniform float uReveal;",
    "uniform float uSeed;",
    "uniform float uShock;",
    "const float TAU = 6.2831853;",
    "float sdSeg(vec2 p, vec2 a, vec2 b){",
    "  vec2 pa = p - a;",
    "  vec2 ba = b - a;",
    "  float h = clamp(dot(pa, ba) / max(dot(ba, ba), 0.0001), 0.0, 1.0);",
    "  return length(pa - ba * h);",
    "}",
    "vec2 proj4(float i, float c1, float s1, float c2, float s2, float c3, float s3, float scale){",
    "  float x = mod(i, 2.0) * 2.0 - 1.0;",
    "  float y = mod(floor(i * 0.5), 2.0) * 2.0 - 1.0;",
    "  float z = mod(floor(i * 0.25), 2.0) * 2.0 - 1.0;",
    "  float w = mod(floor(i * 0.125), 2.0) * 2.0 - 1.0;",
    "  float x1 = x * c1 + w * s1;",
    "  float w1 = -x * s1 + w * c1;",
    "  float y1 = y * c2 + z * s2;",
    "  float z1 = -y * s2 + z * c2;",
    "  float z2 = z1 * c3 + w1 * s3;",
    "  float w2 = -z1 * s3 + w1 * c3;",
    "  float persp = 1.55 / (3.15 - w2);",
    "  return vec2(x1, y1) * persp * scale;",
    "}",
    "float tesseract(vec2 p, float time, float scale){",
    "  if (length(p) > 0.5) return 1.0;",
    "  float c1 = cos(time * 0.62), s1 = sin(time * 0.62);",
    "  float c2 = cos(time * 0.41), s2 = sin(time * 0.41);",
    "  float c3 = cos(time * 0.27), s3 = sin(time * 0.27);",
    "  float best = 1.0;",
    "  for (int i = 0; i < 16; i++){",
    "    float fi = float(i);",
    "    vec2 a = proj4(fi, c1, s1, c2, s2, c3, s3, scale);",
    "    if (mod(fi, 2.0) < 0.5) best = min(best, sdSeg(p, a, proj4(fi + 1.0, c1, s1, c2, s2, c3, s3, scale)));",
    "    if (mod(floor(fi * 0.5), 2.0) < 0.5) best = min(best, sdSeg(p, a, proj4(fi + 2.0, c1, s1, c2, s2, c3, s3, scale)));",
    "    if (mod(floor(fi * 0.25), 2.0) < 0.5) best = min(best, sdSeg(p, a, proj4(fi + 4.0, c1, s1, c2, s2, c3, s3, scale)));",
    "    if (mod(floor(fi * 0.125), 2.0) < 0.5) best = min(best, sdSeg(p, a, proj4(fi + 8.0, c1, s1, c2, s2, c3, s3, scale)));",
    "  }",
    "  return best;",
    "}",
    "float being(vec2 p, float fi){",
    "  float zed = fract(uFlight * 0.17 + fi * 0.173 + uSeed);",
    "  float rad = mix(0.1, 0.78, zed);",
    "  float spin = fi * 1.2566 + uTime * 0.28 + uFlight * 0.22 + uSeed;",
    "  vec2 c = vec2(cos(spin), sin(spin)) * rad;",
    "  vec2 d = p - c;",
    "  float s = mix(0.09, 0.02, zed) * (0.85 + uMid * 1.1 + uBass * 0.45);",
    "  float form = mod(floor(uTime * 0.16 + fi * 1.7), 3.0);",
    "  float a = atan(d.y, d.x) + uTime * (form - 1.0) * 0.8;",
    "  float rr = length(d);",
    "  float glow = exp(-rr / max(s, 0.004)) * 0.9;",
    "  float folds = form < 0.5 ? 6.0 : (form < 1.5 ? 8.0 : 5.0);",
    "  float petal = 0.55 + 0.45 * cos(a * folds);",
    "  glow += smoothstep(0.012, 0.0, abs(rr - s * (1.5 + petal))) * 1.3;",
    "  glow += smoothstep(0.01, 0.0, abs(rr - s * 2.7)) * (0.45 + uHigh);",
    "  float mark = abs(fract(a / TAU * folds + uTime * 0.2) - 0.5);",
    "  glow += smoothstep(0.08, 0.0, mark) * (1.0 - smoothstep(s * 0.4, s * 3.2, rr)) * 0.9;",
    "  for (int sidx = 0; sidx < 3; sidx++){",
    "    float sa = uTime * (1.8 + uMid * 2.0) + float(sidx) * 2.0944 + fi;",
    "    vec2 sp = vec2(cos(sa), sin(sa)) * s * 3.3;",
    "    glow += exp(-length(d - sp) * 55.0) * (0.55 + uMid);",
    "  }",
    "  return glow * sin(zed * 3.14159);",
    "}",
    "vec3 tone(float t){",
    "  vec3 violet = vec3(0.58, 0.10, 1.0);",
    "  vec3 emerald = vec3(0.0, 0.95, 0.42);",
    "  vec3 gold = vec3(1.0, 0.78, 0.16);",
    "  vec3 cyan = vec3(0.15, 0.92, 1.0);",
    "  float w = fract(t);",
    "  vec3 a = mix(violet, emerald, smoothstep(0.0, 0.33, w));",
    "  vec3 b = mix(gold, cyan, smoothstep(0.33, 0.66, w));",
    "  vec3 c = mix(b, violet, smoothstep(0.66, 1.0, w));",
    "  return mix(a, c, step(0.5, w));",
    "}",
    "void main(){",
    "  vec2 uv = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;",
    "  float rise = smoothstep(0.2, 4.2, uTime);",
    "  uv += vec2(sin(uTime * 46.0), cos(uTime * 37.0)) * (1.0 - uReveal) * rise * 0.012;",
    "  uv *= 1.0 + uBass * 0.06 + uShock * 0.04;",
    "  float r = length(uv);",
    "  float ang0 = atan(uv.y, uv.x) + uSeed;",
    "  float breathe = 1.0 + sin(uTime * 1.45) * 0.045 + uBass * 0.16;",
    "  float points = 6.0 + 4.0 * (0.5 + 0.5 * sin(uTime * 0.27));",
    "  float star = 0.74 + 0.26 * cos(ang0 * points + sin(uTime * 0.4) * 0.6);",
    "  float depth = 1.0 / max(r / star * breathe, 0.004) + uFlight;",
    "  float twist = 0.85 + 0.7 * sin(uTime * 0.23);",
    "  float ang = ang0 + depth * twist + sin(depth * 0.35) * 0.55;",
    "  float sides = 8.0;",
    "  float slice = TAU / sides;",
    "  float folded = mod(ang, slice);",
    "  folded = abs(folded - slice * 0.5);",
    "  float rib = abs(fract(depth * 0.42) - 0.5);",
    "  float spoke = abs(fract(folded * 6.2) - 0.5);",
    "  float lattice = smoothstep(0.07, 0.0, rib) + smoothstep(0.045, 0.0, spoke);",
    "  float depth2 = depth * 2.15 + 3.7;",
    "  float ang2 = abs(folded * 2.4 - 0.4);",
    "  lattice += 0.65 * smoothstep(0.06, 0.0, abs(fract(depth2 * 0.5) - 0.5));",
    "  lattice += 0.45 * smoothstep(0.04, 0.0, abs(fract(ang2) - 0.5));",
    "  float panel = 0.18 + 0.82 * abs(fract(depth * 0.42) - 0.5) * 2.0;",
    "  panel *= 0.55 + 0.45 * abs(fract(folded * 3.0) - 0.5) * 2.0;",
    "  float travel = fract(depth * 0.04 + ang0 * 0.16 + uSeed * 0.01);",
    "  vec3 paint = tone(travel + uBass * 0.2);",
    "  vec3 rainbow = 0.55 + 0.45 * cos(vec3(0.0, 2.0, 4.0) + depth * 0.18 + ang0 + uTime * 0.35);",
    "  paint = mix(paint, rainbow, uBass * 0.8);",
    "  float cellX = fract(folded * 6.0);",
    "  float cellY = fract(depth * 0.55);",
    "  float diamond = abs(cellX - 0.5) + abs(cellY - 0.5);",
    "  float motif = smoothstep(0.045, 0.0, abs(diamond - 0.28));",
    "  float tess = smoothstep(0.04, 0.0, abs(min(cellX, cellY) - 0.08));",
    "  vec3 col = (paint * panel * 0.42 + paint * lattice * (0.85 + uMid * 0.4) + paint * motif * 0.7 + vec3(1.0, 0.86, 0.3) * tess * 0.35) * uReveal;",
    "  float buttress = smoothstep(0.05, 0.0, folded);",
    "  float spire = smoothstep(0.02, 0.0, abs(fract(depth * 1.35) - 0.5));",
    "  col += mix(vec3(0.15, 0.9, 1.0), vec3(1.0, 0.8, 0.2), fract(depth * 0.2)) * max(buttress * 0.35, spire * buttress * 3.0) * uReveal;",
    "  float glyph = step(0.78, fract(sin(floor(depth * 5.0) * 91.7 + floor(folded * 18.0) * 13.2 + uSeed) * 43758.5));",
    "  float dash = smoothstep(0.025, 0.0, abs(fract(depth * 5.0) - 0.5));",
    "  col += vec3(1.0, 0.92, 0.55) * glyph * dash * (0.25 + uHigh) * uReveal;",
    "  float m = 0.0;",
    "  for (int i = 1; i <= 6; i++){",
    "    float rr = float(i) * (0.028 + uBass * 0.008);",
    "    float petals = 6.0 + float(i) * 2.0;",
    "    float wave = 0.004 * cos(ang0 * petals + uTime * (mod(float(i), 2.0) - 0.5) * 2.0);",
    "    m += smoothstep(0.0032, 0.0, abs(r - rr + wave));",
    "  }",
    "  float tri = 0.11 + 0.012 * cos(ang0 * 3.0 + uTime * 0.6);",
    "  m += smoothstep(0.004, 0.0, abs(r - tri));",
    "  m += smoothstep(0.004, 0.0, abs(r - (0.11 + 0.012 * cos(-ang0 * 3.0 + uTime * 0.45))));",
    "  col += tone(0.08 + uTime * 0.05) * m * (0.7 + uMid) * uReveal * 1.4;",
    "  float wire = tesseract(uv, uTime + uSeed, 0.2 + uBass * 0.05);",
    "  col += vec3(0.85, 0.95, 1.0) * smoothstep(0.0045, 0.0, wire) * uReveal;",
    "  col += vec3(0.5, 0.2, 1.0) * exp(-wire * 18.0) * 0.35 * uReveal;",
    "  float life = 0.0;",
    "  for (int n = 0; n < 5; n++) life += being(uv, float(n));",
    "  col += tone(0.7 + uTime * 0.07) * life * 1.15 * uReveal;",
    "  float plasma = sin(uv.x * 7.0 + depth * 0.25 + uTime) * sin(uv.y * 6.0 - uTime * 0.7);",
    "  col += paint * plasma * plasma * 0.08 * uReveal;",
    "  col += vec3(0.55, 0.25, 1.0) * exp(-r * 7.5) * (0.35 + uBass * 1.5) * uReveal;",
    "  col += vec3(1.0, 0.95, 0.85) * exp(-r * 22.0) * (0.25 + uHigh) * uReveal;",
    "  float crystal = 0.0;",
    "  for (int i = 0; i < 6; i++){",
    "    float rr = (0.04 + float(i) * 0.055) * (0.25 + rise * 1.5);",
    "    rr += sin(uTime * (18.0 + float(i) * 3.4)) * 0.0035;",
    "    crystal += smoothstep(0.004, 0.0, abs(r - rr));",
    "  }",
    "  float ringWindow = smoothstep(0.6, 1.6, uTime) * (1.0 - smoothstep(4.0, 7.2, uTime));",
    "  float streak = smoothstep(0.018, 0.0, abs(fract(ang0 * 2.2 + uSeed) - 0.5));",
    "  float burst = smoothstep(3.2, 4.4, uTime) * (1.0 - smoothstep(6.2, 8.4, uTime));",
    "  vec3 tunnel = col;",
    "  tunnel += vec3(0.75, 1.0, 1.0) * crystal * ringWindow * (0.55 + uHigh);",
    "  tunnel += tone(ang0) * streak * burst * smoothstep(0.02, 0.2, r) * (1.0 - smoothstep(0.2, 0.95, r));",
    "  tunnel += vec3(0.8, 0.95, 1.0) * exp(-r * 48.0) * smoothstep(0.3, 1.1, uTime) * (1.0 - smoothstep(2.0, 5.5, uTime));",
    "  float boom = abs(r - uShock * 0.85);",
    "  tunnel += vec3(1.0, 0.9, 0.55) * smoothstep(0.02, 0.0, boom) * uShock;",
    "  col = tunnel;",
    "  col *= 1.0 - smoothstep(0.55, 1.35, r);",
    "  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);",
    "}",
  ].join("\n");

  let canvas = null;
  let gl = null;
  let program = null;
  let ctx2d = null;
  let running = false;
  let born = 0;
  let last = 0;
  let flight = 0;
  let seed = 0.4;
  let shock = 0;
  let prevBass = 0;
  let uniforms = null;

  function attach() {
    canvas = document.getElementById("generated");
    if (!canvas || gl || ctx2d) return;
    gl = canvas.getContext("webgl", {
      alpha: false,
      antialias: false,
      depth: false,
      stencil: false,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    if (gl && !build()) gl = null;
    if (!gl) ctx2d = canvas.getContext("2d", { alpha: false });
  }

  function build() {
    const vs = compile(gl.VERTEX_SHADER, VERT);
    const fs = compile(gl.FRAGMENT_SHADER, FRAG);
    if (!vs || !fs) return false;
    program = gl.createProgram();
    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      console.warn(gl.getProgramInfoLog(program));
      program = null;
      return false;
    }
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(program, "aPos");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    gl.useProgram(program);
    uniforms = {};
    ["uRes", "uTime", "uFlight", "uBass", "uMid", "uHigh", "uReveal", "uSeed", "uShock"].forEach((name) => {
      uniforms[name] = gl.getUniformLocation(program, name);
    });
    return true;
  }

  function compile(type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      console.warn(gl.getShaderInfoLog(shader));
      gl.deleteShader(shader);
      return null;
    }
    return shader;
  }

  function reseed() {
    seed = Math.random() * 6.28;
    born = performance.now();
    last = born;
    flight = Math.random() * 12;
    shock = 0;
    prevBass = 0;
  }

  function resize() {
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 1.25);
    let w = Math.max(1, Math.round(rect.width * dpr));
    let h = Math.max(1, Math.round(rect.height * dpr));
    const cap = 1600;
    if (w > cap) {
      h = Math.max(1, Math.round(h * (cap / w)));
      w = cap;
    }
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      if (gl) gl.viewport(0, 0, w, h);
    }
  }

  function energy() {
    if (window.Visuals && typeof Visuals.sample === "function") return Visuals.sample();
    return { bass: 0.2, freq: new Uint8Array(32) };
  }

  function band(freq, start, end) {
    if (!freq || !freq.length) return 0;
    const i0 = Math.floor(start * freq.length);
    const i1 = Math.max(i0 + 1, Math.min(freq.length, Math.floor(end * freq.length)));
    let sum = 0;
    for (let i = i0; i < i1; i += 1) sum += freq[i];
    return sum / ((i1 - i0) * 255);
  }

  function smooth(edge0, edge1, value) {
    const t = Math.max(0, Math.min(1, (value - edge0) / (edge1 - edge0)));
    return t * t * (3 - 2 * t);
  }

  function frame(now) {
    if (!running) return;
    requestAnimationFrame(frame);
    if (!canvas || document.hidden) return;
    resize();
    const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016);
    last = now;
    if (!born) born = now;
    const elapsed = (now - born) / 1000;
    const sound = energy();
    const bass = sound.bass || 0;
    const mid = band(sound.freq, 0.18, 0.55);
    const high = band(sound.freq, 0.55, 1);
    if (bass - prevBass > 0.2) shock = 1;
    prevBass = bass;
    shock *= 0.94;
    const reveal = smooth(2.4, 8.2, elapsed);
    flight += dt * (0.55 + bass * 1.45) * (0.15 + reveal);
    if (gl && program) drawGL(elapsed, bass, mid, high, reveal);
    else draw2d(elapsed, bass, mid, high, reveal);
  }

  function drawGL(elapsed, bass, mid, high, reveal) {
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.useProgram(program);
    gl.uniform2f(uniforms.uRes, canvas.width, canvas.height);
    gl.uniform1f(uniforms.uTime, elapsed);
    gl.uniform1f(uniforms.uFlight, flight);
    gl.uniform1f(uniforms.uBass, bass);
    gl.uniform1f(uniforms.uMid, mid);
    gl.uniform1f(uniforms.uHigh, high);
    gl.uniform1f(uniforms.uReveal, reveal);
    gl.uniform1f(uniforms.uSeed, seed);
    gl.uniform1f(uniforms.uShock, shock);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  function draw2d(elapsed, bass, mid, high, reveal) {
    if (!ctx2d) return;
    const width = canvas.width;
    const height = canvas.height;
    const cx = width * 0.5;
    const cy = height * 0.5;
    const ctx = ctx2d;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "rgba(0,0,2," + (0.35 + (1 - reveal) * 0.6) + ")";
    ctx.fillRect(0, 0, width, height);
    const reach = Math.min(width, height);
    ctx.strokeStyle = "hsla(" + ((seed * 40 + elapsed * 20) % 360) + ",90%,65%," + (0.15 + reveal * 0.7) + ")";
    for (let i = 12; i >= 1; i -= 1) {
      const z = ((i / 13 + flight * 0.08) % 1);
      const radius = (reach * (0.04 + bass * 0.05)) / (0.12 + z);
      ctx.beginPath();
      ctx.ellipse(cx, cy, radius, radius * 0.72, elapsed * 0.2 + z * 2, 0, Math.PI * 2);
      ctx.lineWidth = (1 + mid * 4) / (0.3 + z);
      ctx.stroke();
    }
    ctx.strokeStyle = "rgba(210,255,255," + ((1 - reveal) * (0.2 + high)) + ")";
    for (let i = 0; i < 5; i += 1) {
      ctx.beginPath();
      ctx.arc(cx, cy, reach * (0.05 + i * 0.06) * Math.min(1, elapsed / 4), 0, Math.PI * 2);
      ctx.stroke();
    }
  }

  function start() {
    attach();
    if (!born) {
      born = performance.now();
      last = born;
    }
    if (running) return;
    running = true;
    requestAnimationFrame(frame);
  }

  function stop() {
    running = false;
    born = 0;
  }

  return { attach, start, stop, reseed };
})();
window.Generated = Generated;
