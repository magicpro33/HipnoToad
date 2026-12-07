/* Winamp-style overlays. Bars and shapes follow the sound that is actually
   playing: the song, the movie, or both. Swapping a clip does not reset this. */
const Visuals = (() => {
  const BINS = 128;
  const WAVE = 256;
  const particles = Array.from({ length: 72 }, (_, index) => ({
    angle: (index / 72) * Math.PI * 2,
    radius: 0.15 + (index % 9) * 0.08,
    speed: 0.15 + (index % 5) * 0.07,
    size: 1.2 + (index % 4),
  }));

  let canvas = null;
  let ctx = null;
  let mode = "off";
  let amount = 0.4;
  let freq = new Uint8Array(BINS);
  let wave = new Uint8Array(WAVE);
  let musicEl = null;
  let loopOn = false;
  let audioCtx = null;
  let analyser = null;
  let pulse = { tempo: 118, energy: 0.62, danceability: 0.55, valence: 0.5 };
  let clock = { position: 0, at: 0, paused: true, spotify: false };
  let hue = 28;
  let frozen = false;

  function attach(audio) {
    musicEl = audio || null;
    canvas = document.getElementById("visuals");
    if (canvas) ctx = canvas.getContext("2d", { alpha: true });
    arm(musicEl);
    arm(document.getElementById("picture"));
    arm(document.getElementById("standby"));
  }

  function arm(el) {
    if (!el || el._hipnoArm) return;
    el._hipnoArm = true;
    el.addEventListener("playing", () => tap(el));
    if (!el.paused && el.readyState >= 2) tap(el);
  }

  function ensureGraph() {
    const Factory = window.AudioContext || window.webkitAudioContext;
    if (!Factory) return null;
    if (!audioCtx) {
      audioCtx = new Factory();
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = WAVE;
      analyser.smoothingTimeConstant = 0.75;
      freq = new Uint8Array(analyser.frequencyBinCount);
      wave = new Uint8Array(analyser.fftSize);
    }
    return audioCtx;
  }

  function wake() {
    const context = ensureGraph();
    if (context && context.state === "suspended") context.resume();
  }

  function tap(el) {
    // Capture the stream when the browser allows it. Never route the element
    // through Web Audio: a cross-origin song would go silent.
    if (!el || el._hipnoTap) return;
    const context = ensureGraph();
    if (!context || !analyser) return;
    const capture = el.captureStream || el.mozCaptureStream;
    if (typeof capture !== "function") return;
    try {
      const stream = capture.call(el);
      if (!stream.getAudioTracks().length) return;
      const source = context.createMediaStreamSource(stream);
      source.connect(analyser);
      el._hipnoTap = true;
    } catch (error) {
      return;
    }
  }

  function start() {
    if (loopOn) return;
    loopOn = true;
    requestAnimationFrame(frame);
  }

  function setMode(next) {
    mode = next || "off";
    if (ctx && canvas && mode === "off") ctx.clearRect(0, 0, canvas.width, canvas.height);
  }

  function setAmount(value) {
    amount = Math.max(0, Math.min(1, Number(value) || 0));
  }

  function setFrozen(value) {
    frozen = Boolean(value);
  }

  function setMusic(features) {
    if (!features) return;
    pulse = {
      tempo: Number(features.tempo) || pulse.tempo,
      energy: features.energy == null ? pulse.energy : Number(features.energy),
      danceability: features.danceability == null ? pulse.danceability : Number(features.danceability),
      valence: features.valence == null ? pulse.valence : Number(features.valence),
    };
  }

  function notePlayback(info) {
    if (!info) return;
    clock = {
      position: Number(info.position) || 0,
      at: performance.now(),
      paused: Boolean(info.paused),
      spotify: Boolean(info.spotify),
    };
  }

  function position() {
    if (clock.paused) return clock.position;
    return clock.position + (performance.now() - clock.at);
  }

  function liveSpectrum() {
    if (!analyser || !audioCtx || audioCtx.state !== "running") return false;
    analyser.getByteFrequencyData(freq);
    analyser.getByteTimeDomainData(wave);
    let sum = 0;
    const limit = Math.min(32, freq.length);
    for (let i = 0; i < limit; i += 1) sum += freq[i];
    return sum > 12;
  }

  function synthesize() {
    const pos = position();
    const bpm = pulse.tempo || 118;
    const beat = (pos / 60000) * bpm;
    const phase = beat - Math.floor(beat);
    const kick = (1 - phase) ** 7;
    const snare = (1 - ((beat + 0.5) % 1)) ** 16;
    const body = 0.22 + pulse.energy * 0.7;
    const count = freq.length;
    for (let i = 0; i < count; i += 1) {
      const t = i / count;
      const harmonic = 0.5 + 0.5 * Math.sin(beat * (1.4 + (i % 6) * 0.35) + i * 0.42);
      const falloff = (1 - t) ** 1.2;
      const low = t < 0.16 ? kick : kick * 0.18;
      const high = t > 0.62 ? snare : 0;
      freq[i] = Math.max(0, Math.min(255, 255 * falloff * body * (0.3 + 0.7 * harmonic) + low * 170 + high * 80));
    }
    const span = wave.length;
    for (let i = 0; i < span; i += 1) {
      const x = i / span;
      const sample = Math.sin(x * 16 + beat * 5.2) * (28 + kick * 74)
        + Math.sin(x * 41 - beat * 2.4) * (10 + pulse.danceability * 18);
      wave[i] = Math.max(0, Math.min(255, 128 + sample));
    }
    return 0.2 + kick * 0.65 + pulse.energy * 0.15;
  }

  function level() {
    if (liveSpectrum()) {
      let sum = 0;
      const limit = Math.min(24, freq.length);
      for (let i = 0; i < limit; i += 1) sum += freq[i];
      return sum / (limit * 255);
    }
    return synthesize();
  }

  function sample() {
    return { bass: level(), freq, wave };
  }

  function resize() {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = Math.max(1, Math.round(rect.width * dpr));
    const h = Math.max(1, Math.round(rect.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
  }

  function color(turn, alpha) {
    const mood = 18 + pulse.valence * 70;
    return `hsla(${(hue + turn + mood) % 360}, 88%, 62%, ${alpha})`;
  }

  const peaks = new Float32Array(64);

  function drawSpectrum(width, height, bass) {
    const count = Math.min(64, freq.length);
    const gap = width / count;
    const floor = height * 0.92;
    for (let i = 0; i < count; i += 1) {
      const mag = freq[Math.floor(i * freq.length / count)] / 255;
      const bar = Math.max(4, mag * height * 0.28);
      ctx.fillStyle = color(i * 4, 0.35 + mag * 0.55);
      ctx.fillRect(i * gap + gap * 0.18, floor - bar, gap * 0.64, bar);
    }
    ctx.fillStyle = color(bass * 80, 0.18);
    ctx.fillRect(0, floor - 3, width * bass, 3);
  }

  function drawPeaks(width, height) {
    const count = peaks.length;
    const gap = width / count;
    const floor = height * 0.92;
    for (let i = 0; i < count; i += 1) {
      const mag = freq[Math.floor(i * freq.length / count)] / 255;
      peaks[i] = Math.max(mag, peaks[i] - 0.012);
      const bar = Math.max(4, mag * height * 0.28);
      ctx.fillStyle = color(i * 4, 0.35 + mag * 0.55);
      ctx.fillRect(i * gap + gap * 0.18, floor - bar, gap * 0.64, bar);
      const mark = Math.max(4, peaks[i] * height * 0.28);
      ctx.fillStyle = color(i * 8 + 40, 0.9);
      ctx.fillRect(i * gap + gap * 0.18, floor - mark - 5, gap * 0.64, 3);
    }
  }

  function drawMirror(width, height) {
    const count = 48;
    const gap = width / count;
    const mid = height * 0.62;
    for (let i = 0; i < count; i += 1) {
      const mag = freq[Math.floor(i * freq.length / count)] / 255;
      const bar = Math.max(3, mag * height * 0.22);
      ctx.fillStyle = color(i * 5, 0.4 + mag * 0.5);
      ctx.fillRect(i * gap + gap * 0.22, mid - bar, gap * 0.56, bar * 2);
    }
  }

  function drawFire(width, height, bass) {
    const count = 42;
    const gap = width / count;
    for (let i = 0; i < count; i += 1) {
      const mag = freq[Math.floor(i * freq.length / count)] / 255;
      const flames = 5 + Math.floor(mag * 10);
      for (let step = 0; step < flames; step += 1) {
        const rise = (step / flames) * height * (0.18 + mag * 0.34);
        const wobble = Math.sin(bass * 12 + i + step) * gap * 0.2;
        ctx.fillStyle = color(12 + step * 8, 0.18 + (1 - step / flames) * 0.55);
        ctx.fillRect(i * gap + gap * 0.2 + wobble, height * 0.94 - rise, gap * 0.5, gap * 0.55);
      }
    }
  }

  function drawScope(width, height) {
    ctx.beginPath();
    const mid = height * 0.62;
    const amp = height * 0.22;
    for (let i = 0; i < wave.length; i += 1) {
      const x = (i / (wave.length - 1)) * width;
      const y = mid + ((wave[i] - 128) / 128) * amp;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = color(40, 0.9);
    ctx.lineWidth = Math.max(2, width / 700);
    ctx.stroke();
    ctx.beginPath();
    for (let i = 0; i < wave.length; i += 4) {
      const x = (i / (wave.length - 1)) * width;
      const y = mid + ((wave[(i + 30) % wave.length] - 128) / 128) * amp * 0.65;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = color(180, 0.45);
    ctx.stroke();
  }

  function drawTunnel(width, height, now, bass) {
    const cx = width * 0.5;
    const cy = height * 0.46;
    const maxR = Math.hypot(cx, cy);
    ctx.translate(cx, cy);
    for (let ring = 8; ring >= 1; ring -= 1) {
      const spin = now / 900 + ring * 0.4;
      const radius = (maxR * ring) / 9 * (0.72 + bass * 0.35);
      ctx.beginPath();
      ctx.ellipse(0, 0, radius, radius * (0.42 + bass * 0.2), spin, 0, Math.PI * 2);
      ctx.strokeStyle = color(ring * 28 + now / 40, 0.18 + bass * 0.35);
      ctx.lineWidth = 2 + bass * 8;
      ctx.stroke();
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
  }

  function drawMilk(width, height, now, bass) {
    const cx = width * 0.5;
    const cy = height * 0.46;
    const reach = Math.min(width, height) * (0.16 + bass * 0.1);
    ctx.translate(cx, cy);
    ctx.rotate(now / 7000);
    for (let ring = 0; ring < 3; ring += 1) {
      ctx.beginPath();
      const points = 96;
      for (let i = 0; i <= points; i += 1) {
        const t = i / points;
        const sample = (wave[i % wave.length] - 128) / 128;
        const radius = reach * (0.55 + ring * 0.28) + sample * reach * 0.55;
        const angle = t * Math.PI * 2 + ring;
        const x = Math.cos(angle) * radius;
        const y = Math.sin(angle) * radius * 0.72;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();
      ctx.strokeStyle = color(ring * 70 + now / 30, 0.28 + bass * 0.5);
      ctx.lineWidth = 1.5 + bass * 4;
      ctx.stroke();
    }
    const count = Math.min(48, freq.length);
    for (let i = 0; i < count; i += 1) {
      const mag = freq[Math.floor(i * freq.length / count)] / 255;
      const angle = (i / count) * Math.PI * 2 + now / 5000;
      const inner = reach * 0.3;
      const outer = inner + mag * reach * 1.15;
      ctx.strokeStyle = color(i * 6, 0.25 + mag * 0.6);
      ctx.lineWidth = Math.max(2, width / 280);
      ctx.beginPath();
      ctx.moveTo(Math.cos(angle) * inner, Math.sin(angle) * inner * 0.72);
      ctx.lineTo(Math.cos(angle) * outer, Math.sin(angle) * outer * 0.72);
      ctx.stroke();
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    for (const speck of particles) {
      speck.angle += speck.speed * 0.01 * (0.6 + bass);
      const radius = speck.radius * Math.min(width, height) * (0.75 + bass * 0.4);
      const x = cx + Math.cos(speck.angle) * radius;
      const y = cy + Math.sin(speck.angle * 1.3) * radius * 0.55;
      ctx.fillStyle = color(speck.angle * 40, 0.35 + bass * 0.4);
      ctx.beginPath();
      ctx.arc(x, y, speck.size + bass * 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function drawLissajous(width, height) {
    ctx.beginPath();
    const span = wave.length;
    for (let i = 0; i < span; i += 1) {
      const x = width * 0.5 + ((wave[i] - 128) / 128) * width * 0.32;
      const y = height * 0.48 + ((wave[(i + 64) % span] - 128) / 128) * height * 0.26;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = color(200, 0.85);
    ctx.lineWidth = Math.max(2, width / 640);
    ctx.stroke();
  }

  function drawCorona(width, height, now, bass) {
    const cx = width * 0.5;
    const cy = height * 0.46;
    const count = 64;
    const inner = Math.min(width, height) * (0.08 + bass * 0.04);
    for (let i = 0; i < count; i += 1) {
      const mag = freq[Math.floor(i * freq.length / count)] / 255;
      const angle = (i / count) * Math.PI * 2 + now / 4000;
      const outer = inner + mag * Math.min(width, height) * 0.34;
      ctx.strokeStyle = color(i * 6, 0.25 + mag * 0.65);
      ctx.lineWidth = 2 + mag * 5;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(angle) * inner, cy + Math.sin(angle) * inner);
      ctx.lineTo(cx + Math.cos(angle) * outer, cy + Math.sin(angle) * outer);
      ctx.stroke();
    }
  }

  function drawSpiral(width, height, now, bass) {
    ctx.beginPath();
    const cx = width * 0.5;
    const cy = height * 0.46;
    const turns = 5;
    const steps = 180;
    for (let i = 0; i <= steps; i += 1) {
      const t = i / steps;
      const sample = (wave[i % wave.length] - 128) / 128;
      const angle = t * turns * Math.PI * 2 + now / 1800;
      const radius = t * Math.min(width, height) * (0.34 + bass * 0.08) + sample * 18;
      const x = cx + Math.cos(angle) * radius;
      const y = cy + Math.sin(angle) * radius * 0.72;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = color(now / 20, 0.75);
    ctx.lineWidth = 2 + bass * 3;
    ctx.stroke();
  }

  function drawDots(width, height, now) {
    const cols = 18;
    const rows = 10;
    for (let y = 0; y < rows; y += 1) {
      for (let x = 0; x < cols; x += 1) {
        const mag = freq[(x + y * 3) % freq.length] / 255;
        const px = ((x + 0.5) / cols) * width;
        const py = ((y + 0.5) / rows) * height * 0.84 + height * 0.06;
        const drift = Math.sin(now / 700 + x * 0.4 + y) * 6;
        ctx.fillStyle = color((x + y) * 9, 0.25 + mag * 0.7);
        ctx.beginPath();
        ctx.arc(px + drift, py, 2 + mag * 10, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }

  function project(x, y, z) {
    const depth = Math.max(0.2, z);
    return { x: x / depth, y: y / depth, s: 1 / depth };
  }

  function drawGrid(width, height, now, bass) {
    const cx = width * 0.5;
    const horizon = height * (0.42 - bass * 0.06);
    ctx.strokeStyle = color(bass * 40, 0.55);
    ctx.lineWidth = 1.5;
    const rows = 14;
    for (let i = 0; i < rows; i += 1) {
      const mag = freq[i % freq.length] / 255;
      const z = ((i / rows) + (now / 1800) % 1);
      const y = horizon + (z * z) * (height - horizon);
      ctx.beginPath();
      ctx.moveTo(width * 0.08, y);
      ctx.lineTo(width * 0.92, y);
      ctx.stroke();
      ctx.globalAlpha = 0.25 + mag * 0.5;
    }
    for (let i = -8; i <= 8; i += 1) {
      ctx.beginPath();
      ctx.moveTo(cx + i * 18, horizon);
      ctx.lineTo(cx + i * width * 0.08, height);
      ctx.stroke();
    }
  }

  function drawWarp(width, height, now, bass) {
    const cx = width * 0.5;
    const cy = height * 0.5;
    const count = 48;
    for (let i = 0; i < count; i += 1) {
      const mag = freq[i % freq.length] / 255;
      const angle = (i / count) * Math.PI * 2 + now / 900;
      const near = 18 + mag * 40 + bass * 30;
      const far = Math.min(width, height) * (0.2 + mag * 0.45);
      ctx.strokeStyle = color(i * 7, 0.35 + mag * 0.55);
      ctx.lineWidth = 1 + mag * 3;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(angle) * near, cy + Math.sin(angle) * near);
      ctx.lineTo(cx + Math.cos(angle) * far, cy + Math.sin(angle) * far);
      ctx.stroke();
    }
  }

  function drawCubes(width, height, now, bass) {
    const cx = width * 0.5;
    const cy = height * 0.48;
    const spin = now / 700;
    for (let i = 0; i < 10; i += 1) {
      const mag = freq[(i * 5) % freq.length] / 255;
      const orbit = (0.18 + (i % 5) * 0.08) * Math.min(width, height);
      const z = 0.55 + ((i * 0.17 + now / 4000) % 1) * 1.6;
      const point = project(Math.cos(spin + i) * orbit, Math.sin(spin * 0.7 + i * 1.3) * orbit * 0.55, z);
      const size = (10 + mag * 36 + bass * 16) * point.s;
      ctx.strokeStyle = color(i * 28, 0.45 + mag * 0.5);
      ctx.lineWidth = 1.5;
      ctx.strokeRect(cx + point.x - size, cy + point.y - size, size * 2, size * 2);
      ctx.strokeRect(cx + point.x - size * 0.6, cy + point.y - size * 1.15, size * 1.2, size * 1.2);
    }
  }

  function drawRings(width, height, now, bass) {
    const cx = width * 0.5;
    const cy = height * 0.5;
    for (let i = 0; i < 7; i += 1) {
      const mag = freq[(i * 8) % freq.length] / 255;
      const radius = (0.08 + i * 0.06) * Math.min(width, height) * (1 + mag * 0.35 + bass * 0.15);
      ctx.beginPath();
      ctx.ellipse(cx, cy, radius, radius * (0.28 + mag * 0.2), now / 2000 + i, 0, Math.PI * 2);
      ctx.strokeStyle = color(i * 24 + bass * 80, 0.4 + mag * 0.5);
      ctx.lineWidth = 2 + mag * 4;
      ctx.stroke();
    }
  }

  function frame(now) {
    requestAnimationFrame(frame);
    if (frozen) return;
    if (!ctx || !canvas || mode === "off" || amount <= 0.01) {
      if (ctx && canvas && (mode === "off" || amount <= 0.01)) ctx.clearRect(0, 0, canvas.width, canvas.height);
      return;
    }
    resize();
    const bass = level();
    hue = (now / 80) % 360;
    const { width, height } = canvas;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.globalCompositeOperation = "lighter";
    ctx.globalAlpha = Math.min(0.92, 0.28 + amount * 0.64);
    if (mode === "spectrum") drawSpectrum(width, height, bass);
    else if (mode === "peaks") drawPeaks(width, height);
    else if (mode === "mirror") drawMirror(width, height);
    else if (mode === "fire") drawFire(width, height, bass);
    else if (mode === "scope") drawScope(width, height);
    else if (mode === "lissajous") drawLissajous(width, height);
    else if (mode === "tunnel") drawTunnel(width, height, now, bass);
    else if (mode === "corona") drawCorona(width, height, now, bass);
    else if (mode === "spiral") drawSpiral(width, height, now, bass);
    else if (mode === "dots") drawDots(width, height, now);
    else if (mode === "grid") drawGrid(width, height, now, bass);
    else if (mode === "warp") drawWarp(width, height, now, bass);
    else if (mode === "cubes") drawCubes(width, height, now, bass);
    else if (mode === "rings") drawRings(width, height, now, bass);
    else drawMilk(width, height, now, bass);
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
  }

  return { attach, wake, start, setMode, setAmount, setFrozen, setMusic, notePlayback, tap, sample };
})();
window.Visuals = Visuals;
