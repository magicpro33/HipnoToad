/* Sensory lab: fractals, timewarp, phosphenes, pattern morph, pareidolic noise, closed-eye flicker.
   Levels: 1 = current player only; 2–7 add the sensory stack. */
const Sensory = (() => {
  const LEVELS = {
    1: "current",
    2: "fractals",
    3: "phosphenes",
    4: "timewarp",
    5: "pattern",
    6: "pareidolia",
    7: "dreamachine",
  };

  let level = 1;
  let showVideo = false;
  let canvas = null;
  let ctx = null;
  let loopOn = false;
  let frozen = false;
  let audioCtx = null;
  let masterGain = null;
  let noiseGain = null;
  let noiseNode = null;
  let noiseFilter = null;
  let syllableTimer = 0;
  let syllableOsc = null;
  let syllableGain = null;
  let panNode = null;
  let musicDuck = 1;
  let t0 = performance.now();
  let hue = 28;
  const ghosts = [];
  let ghostClock = 0;
  const warp = [];
  let warpClock = 0;
  const warpSprites = [];

  function node(id) {
    return document.getElementById(id);
  }

  function ensureCanvas() {
    canvas = node("sensory");
    if (canvas && !ctx) ctx = canvas.getContext("2d", { alpha: true });
    return Boolean(canvas && ctx);
  }

  function sizeCanvas() {
    if (!ensureCanvas()) return;
    const stage = node("stage");
    const w = (stage && stage.clientWidth) || window.innerWidth || 800;
    const h = (stage && stage.clientHeight) || window.innerHeight || 600;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
  }

  function ensureAudio() {
    const Factory = window.AudioContext || window.webkitAudioContext;
    if (!Factory) return null;
    if (!audioCtx) {
      audioCtx = new Factory();
      masterGain = audioCtx.createGain();
      masterGain.gain.value = 0;
      masterGain.connect(audioCtx.destination);
      noiseGain = audioCtx.createGain();
      noiseGain.gain.value = 0.22;
      noiseFilter = audioCtx.createBiquadFilter();
      noiseFilter.type = "lowpass";
      noiseFilter.frequency.value = 400;
      noiseFilter.Q.value = 0.7;
      noiseGain.connect(noiseFilter);
      noiseFilter.connect(masterGain);
      syllableGain = audioCtx.createGain();
      syllableGain.gain.value = 0;
      panNode = audioCtx.createStereoPanner ? audioCtx.createStereoPanner() : null;
      if (panNode) {
        syllableGain.connect(panNode);
        panNode.connect(masterGain);
      } else {
        syllableGain.connect(masterGain);
      }
    }
    if (audioCtx.state === "suspended") audioCtx.resume();
    return audioCtx;
  }

  function makeNoiseBuffer(kind) {
    const ctxA = ensureAudio();
    if (!ctxA) return null;
    const seconds = 2;
    const rate = ctxA.sampleRate;
    const buffer = ctxA.createBuffer(2, rate * seconds, rate);
    for (let ch = 0; ch < 2; ch += 1) {
      const data = buffer.getChannelData(ch);
      let last = 0;
      for (let i = 0; i < data.length; i += 1) {
        const white = Math.random() * 2 - 1;
        if (kind === "brown") {
          last = (last + 0.02 * white) / 1.02;
          data[i] = last * 3.5;
        } else if (kind === "speech") {
          data[i] = white * (0.55 + 0.45 * Math.sin(i * 0.0017));
        } else {
          last = 0.98 * last + 0.02 * white;
          data[i] = (white * 0.3 + last) * 0.9;
        }
      }
    }
    return buffer;
  }

  function stopNoise() {
    if (noiseNode) {
      try { noiseNode.stop(); } catch (error) { /* already stopped */ }
      try { noiseNode.disconnect(); } catch (error) { /* ignore */ }
      noiseNode = null;
    }
    clearInterval(syllableTimer);
    syllableTimer = 0;
    if (syllableOsc) {
      try { syllableOsc.stop(); } catch (error) { /* ignore */ }
      try { syllableOsc.disconnect(); } catch (error) { /* ignore */ }
      syllableOsc = null;
    }
    if (syllableGain) syllableGain.gain.value = 0;
  }

  function startNoise(kind) {
    const ctxA = ensureAudio();
    if (!ctxA || !noiseFilter || !noiseGain || !masterGain) return;
    stopNoise();
    if (kind === "off") {
      masterGain.gain.value = 0;
      musicDuck = 1;
      return;
    }
    if (kind === "brown") {
      noiseFilter.type = "lowpass";
      noiseFilter.frequency.value = 320;
      noiseGain.gain.value = 0.28;
    } else if (kind === "phantom") {
      noiseFilter.type = "bandpass";
      noiseFilter.frequency.value = 1400;
      noiseFilter.Q.value = 0.9;
      noiseGain.gain.value = 0.12;
    }
    const buffer = makeNoiseBuffer(kind === "brown" ? "brown" : "speech");
    if (!buffer) return;
    const src = ctxA.createBufferSource();
    src.buffer = buffer;
    src.loop = true;
    src.connect(noiseGain);
    src.start();
    noiseNode = src;
    masterGain.gain.value = 0.55;
    musicDuck = kind === "phantom" ? 0.72 : 0.82;

    if (kind === "phantom") {
      syllableGain.gain.value = 0.08;
      const tones = [220, 280, 330, 390];
      let ear = -1;
      let idx = 0;
      syllableTimer = setInterval(function () {
        if (!audioCtx || frozen) return;
        if (syllableOsc) {
          try { syllableOsc.stop(); } catch (error) { /* ignore */ }
          try { syllableOsc.disconnect(); } catch (error) { /* ignore */ }
        }
        const osc = audioCtx.createOscillator();
        osc.type = "sine";
        osc.frequency.value = tones[idx % tones.length];
        idx += 1;
        ear = -ear;
        if (panNode) panNode.pan.value = ear;
        osc.connect(syllableGain);
        osc.start();
        osc.stop(audioCtx.currentTime + 0.18);
        syllableOsc = osc;
      }, 420);
    }
  }

  // L5 brown (field + patterns), L6 phantom/speech. Other levels stay silent.
  function syncBed() {
    if (level === 6) startNoise("phantom");
    else if (level === 5) startNoise("brown");
    else startNoise("off");
  }

  function syncBodyClasses() {
    document.body.classList.toggle("sensory-on", level >= 2);
    document.body.classList.toggle("sensory-dream", level >= 7);
    document.body.classList.toggle("sensory-video", level >= 2 && showVideo);
  }

  function setShowVideo(value) {
    showVideo = Boolean(value);
    syncBodyClasses();
  }

  function setLevel(next) {
    const n = Math.max(1, Math.min(7, Math.round(Number(next) || 1)));
    const changed = n !== level;
    level = n;
    if (!ensureCanvas()) return;
    canvas.hidden = level < 2;
    syncBodyClasses();
    if (changed || !noiseNode) syncBed();
    if (level >= 2) start();
    else {
      stopNoise();
      if (ctx && canvas) ctx.clearRect(0, 0, canvas.width, canvas.height);
    }
  }

  function mix(base) {
    return showVideo ? base * 0.34 : base;
  }

  function setFrozen(value) {
    frozen = Boolean(value);
    if (!masterGain || !audioCtx) return;
    if (frozen || level < 5 || level === 7) {
      masterGain.gain.setTargetAtTime(0, audioCtx.currentTime, 0.05);
    } else {
      masterGain.gain.setTargetAtTime(0.55, audioCtx.currentTime, 0.08);
    }
  }

  function wake() {
    ensureAudio();
  }

  function musicScale() {
    if (frozen || level < 5 || level === 7) return 1;
    return musicDuck;
  }

  function start() {
    if (loopOn) return;
    loopOn = true;
    requestAnimationFrame(frame);
  }

  function drawGanzfeld(now, breathe) {
    const w = canvas.width;
    const h = canvas.height;
    const warm = 0.45 + 0.12 * Math.sin(now * 0.00015);
    hue = (28 + now * 0.004) % 360;
    const light = 0.42 + 0.16 * breathe;
    const a0 = mix(0.92 * light);
    const a1 = mix(0.75 * light);
    const a2 = mix(0.88 + 0.08 * (1 - light));
    const grad = ctx.createRadialGradient(w * 0.5, h * 0.45, 20, w * 0.5, h * 0.5, Math.max(w, h) * 0.72);
    grad.addColorStop(0, "hsla(" + hue.toFixed(1) + ", 42%, " + (58 + warm * 10).toFixed(1) + "%, " + a0.toFixed(3) + ")");
    grad.addColorStop(0.55, "hsla(" + ((hue + 40) % 360).toFixed(1) + ", 28%, 28%, " + a1.toFixed(3) + ")");
    grad.addColorStop(1, "rgba(8, 6, 4, " + a2.toFixed(3) + ")");
    ctx.globalCompositeOperation = "source-over";
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
  }

  function drawPulseVeil(breathe) {
    const alpha = mix(0.08 + 0.18 * ((breathe + 1) * 0.5));
    ctx.fillStyle = "rgba(255, 236, 200, " + alpha.toFixed(3) + ")";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
  }

  function drawPatterns(now, breathe) {
    const w = canvas.width;
    const h = canvas.height;
    const cx = w * 0.5;
    const cy = h * 0.48;
    const energy = 0.35 + 0.25 * ((breathe + 1) * 0.5);
    ctx.save();
    ctx.globalAlpha = mix(0.22 + 0.12 * energy);
    ctx.translate(cx, cy);
    ctx.rotate(now * 0.00008);
    const rings = 9;
    for (let i = 1; i <= rings; i += 1) {
      const r = (Math.min(w, h) * 0.06) * i * (1 + 0.04 * Math.sin(now * 0.001 + i));
      ctx.beginPath();
      ctx.strokeStyle = "hsla(" + ((hue + i * 18) % 360).toFixed(1) + ", 70%, 70%, 0.85)";
      ctx.lineWidth = 1.2 + (i % 3) * 0.4;
      ctx.arc(0, 0, r, 0, Math.PI * 2);
      ctx.stroke();
    }
    const spokes = 16;
    for (let s = 0; s < spokes; s += 1) {
      const a = (s / spokes) * Math.PI * 2 + now * 0.0002;
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(Math.cos(a) * Math.min(w, h) * 0.55, Math.sin(a) * Math.min(w, h) * 0.55);
      ctx.strokeStyle = "rgba(244, 239, 230, 0.18)";
      ctx.lineWidth = 1;
      ctx.stroke();
    }
    ctx.rotate(-now * 0.00005);
    ctx.globalAlpha = mix(0.12);
    const step = Math.max(28, Math.min(w, h) / 18);
    ctx.strokeStyle = "rgba(226, 160, 74, 0.55)";
    for (let x = -w; x < w; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, -h);
      ctx.lineTo(x + h * 0.15 * Math.sin(now * 0.0004), h);
      ctx.stroke();
    }
    ctx.restore();
  }

  function oilColor(t, alpha) {
    // Thin-film interference: cyan, magenta, gold, violet bands.
    const hue = (t * 360 + Math.sin(t * 9.0) * 40) % 360;
    const sat = 78 + 18 * Math.sin(t * 14.0);
    const light = 48 + 16 * Math.sin(t * 11.0 + 1.2);
    return "hsla(" + hue.toFixed(1) + ", " + sat.toFixed(1) + "%, " + light.toFixed(1) + "%, " + alpha.toFixed(3) + ")";
  }

  function drawSmoke(now) {
    const w = canvas.width;
    const h = canvas.height;
    const t = now * 0.00022;
    ctx.globalCompositeOperation = showVideo ? "source-over" : "lighter";
    for (let i = 0; i < 16; i += 1) {
      const x = w * 0.5 + Math.sin(t * 1.3 + i) * w * 0.28 + Math.sin(t * 0.7 + i * 2) * w * 0.1;
      const y = h * 0.52 + Math.cos(t * 1.05 + i * 0.8) * h * 0.24;
      const r = Math.min(w, h) * (0.16 + 0.07 * Math.sin(t * 1.4 + i));
      const film = (i * 0.11 + t) % 1;
      const grad = ctx.createRadialGradient(x, y, r * 0.08, x, y, r);
      grad.addColorStop(0, oilColor(film, mix(0.42)));
      grad.addColorStop(0.45, oilColor((film + 0.18) % 1, mix(0.18)));
      grad.addColorStop(1, "rgba(8, 6, 12, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.ellipse(x, y, r * 1.15, r * 0.82, t + i, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalCompositeOperation = "source-over";
  }

  function fractalBranch(x, y, angle, len, depth, film) {
    if (depth <= 0 || len < 2.2) return;
    const x2 = x + Math.cos(angle) * len;
    const y2 = y + Math.sin(angle) * len;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x2, y2);
    ctx.strokeStyle = oilColor(film, mix(0.55 + depth * 0.04));
    ctx.lineWidth = Math.max(1.1, depth * 0.55);
    ctx.stroke();
    const spread = 0.42 + 0.08 * Math.sin(film * 8 + depth);
    fractalBranch(x2, y2, angle - spread, len * 0.72, depth - 1, (film + 0.07) % 1);
    fractalBranch(x2, y2, angle + spread, len * 0.72, depth - 1, (film + 0.13) % 1);
  }

  function drawFractals(now) {
    const w = canvas.width;
    const h = canvas.height;
    const cx = w * 0.5;
    const cy = h * 0.5;
    const cycle = (now * 0.00018) % 1;
    ctx.globalCompositeOperation = showVideo ? "source-over" : "lighter";
    for (let pass = 0; pass < 6; pass += 1) {
      const z = (cycle + pass / 6) % 1;
      // z near 1 is close to the viewer: larger, brighter, then it pops past.
      const scale = 0.12 + z * 1.35;
      const alphaFade = z < 0.12 ? z / 0.12 : (z > 0.82 ? (1 - z) / 0.18 : 1);
      ctx.save();
      ctx.globalAlpha = mix(0.85) * Math.max(0, alphaFade);
      ctx.translate(cx, cy);
      ctx.scale(scale, scale);
      const film = (pass * 0.16 + now * 0.00005) % 1;
      for (let arm = 0; arm < 5; arm += 1) {
        const angle = -Math.PI / 2 + (arm / 5) * Math.PI * 2 + now * 0.00012;
        fractalBranch(0, 0, angle, Math.min(w, h) * 0.16, 6, (film + arm * 0.08) % 1);
      }
      ctx.restore();
    }
    ctx.globalCompositeOperation = "source-over";
  }

  function slickColor(t, alpha) {
    // Oil-on-water bands: silver sheen, bronze, magenta, blue, cyan, green, gold.
    const stops = [
      [0.00, 214, 220, 228],
      [0.10, 196, 154, 78],
      [0.22, 214, 92, 176],
      [0.34, 92, 118, 220],
      [0.46, 64, 196, 188],
      [0.58, 120, 206, 96],
      [0.70, 226, 196, 78],
      [0.82, 214, 112, 86],
      [0.92, 168, 96, 196],
      [1.00, 214, 220, 228],
    ];
    const x = ((t % 1) + 1) % 1;
    let i = 0;
    while (i < stops.length - 2 && x > stops[i + 1][0]) i += 1;
    const a = stops[i];
    const b = stops[i + 1];
    const u = (x - a[0]) / Math.max(0.0001, b[0] - a[0]);
    const r = Math.round(a[1] + (b[1] - a[1]) * u);
    const g = Math.round(a[2] + (b[2] - a[2]) * u);
    const bl = Math.round(a[3] + (b[3] - a[3]) * u);
    return "rgba(" + r + ", " + g + ", " + bl + ", " + alpha.toFixed(3) + ")";
  }

  const phospheneSprites = { smoke: [], veil: [], orb: [] };

  function smokeTwig(paint, x, y, angle, len, depth, film, alpha) {
    if (depth <= 0 || len < 1.05) return;
    const bend = Math.sin(film * 16 + depth * 1.6) * 0.7;
    const x2 = x + Math.cos(angle) * len;
    const y2 = y + Math.sin(angle) * len;
    paint.beginPath();
    paint.moveTo(x, y);
    paint.quadraticCurveTo(
      x + Math.cos(angle + bend) * len * 0.52,
      y + Math.sin(angle + bend) * len * 0.52,
      x2,
      y2
    );
    paint.strokeStyle = slickColor(film + depth * 0.035, alpha * (0.42 + depth * 0.07));
    paint.lineWidth = Math.max(0.55, depth * 0.26);
    paint.stroke();
    const spread = 0.34 + 0.18 * Math.sin(film * 12 + depth);
    smokeTwig(paint, x2, y2, angle - spread, len * 0.67, depth - 1, film + 0.045, alpha);
    smokeTwig(paint, x2, y2, angle + spread * 0.9, len * 0.63, depth - 1, film + 0.1, alpha);
    if (depth > 3) smokeTwig(paint, x2, y2, angle + bend * 0.4, len * 0.5, depth - 2, film + 0.16, alpha * 0.75);
  }

  function resetGhosts() {
    ghosts.length = 0;
    const kinds = ["smoke", "veil", "orb"];
    for (let i = 0; i < 24; i += 1) {
      ghosts.push({
        kind: kinds[i % kinds.length],
        x: 0.08 + Math.random() * 0.84,
        y: 0.1 + Math.random() * 0.8,
        rx: 0.028 + Math.random() * 0.03,
        ry: 0.02 + Math.random() * 0.026,
        rot: Math.random() * Math.PI,
        drift: Math.random() * Math.PI * 2,
        life: Math.random(),
        pace: (0.03 + Math.random() * 0.028) * 1.2,
        film: Math.random(),
      });
    }
  }

  function makePhospheneSprite(kind, film) {
    const size = 160;
    const sprite = document.createElement("canvas");
    sprite.width = size;
    sprite.height = size;
    const paint = sprite.getContext("2d");
    const rx = 34;
    const ry = 26;
    paint.translate(size / 2, size / 2);
    if (kind === "veil") {
      paint.filter = "blur(7px)";
      const veil = paint.createRadialGradient(0, 0, rx * 0.1, 0, 0, rx * 1.4);
      veil.addColorStop(0, slickColor(film, 0.55));
      veil.addColorStop(1, "rgba(8, 6, 12, 0)");
      paint.fillStyle = veil;
      paint.beginPath();
      paint.ellipse(0, 0, rx * 1.6, ry * 0.85, 0, 0, Math.PI * 2);
      paint.fill();
      paint.filter = "none";
      return sprite;
    }
    if (kind === "orb") {
      paint.filter = "blur(4px)";
      const orb = paint.createRadialGradient(0, 0, 1, 0, 0, rx);
      orb.addColorStop(0, slickColor(film + 0.12, 0.9));
      orb.addColorStop(0.55, slickColor(film + 0.28, 0.32));
      orb.addColorStop(1, "rgba(8, 6, 12, 0)");
      paint.fillStyle = orb;
      paint.beginPath();
      paint.arc(0, 0, rx, 0, Math.PI * 2);
      paint.fill();
      paint.filter = "none";
      return sprite;
    }
    paint.filter = "blur(5px)";
    for (let puff = 0; puff < 4; puff += 1) {
      const ox = Math.sin(puff * 1.6) * rx * 0.42;
      const oy = Math.cos(puff * 0.8) * ry * 0.38;
      const pr = rx * (0.7 + puff * 0.16);
      const blob = paint.createRadialGradient(ox, oy, pr * 0.04, ox, oy, pr);
      blob.addColorStop(0, slickColor(film + puff * 0.08, 0.72 - puff * 0.08));
      blob.addColorStop(0.45, slickColor(film + 0.16 + puff * 0.05, 0.34));
      blob.addColorStop(1, "rgba(8, 6, 12, 0)");
      paint.fillStyle = blob;
      paint.beginPath();
      paint.ellipse(ox, oy, pr * 1.15, pr * 0.78, puff * 0.5, 0, Math.PI * 2);
      paint.fill();
    }
    paint.filter = "none";
    paint.lineCap = "round";
    for (let arm = 0; arm < 4; arm += 1) {
      const angle = (arm / 4) * Math.PI * 2;
      smokeTwig(paint, 0, 0, angle, rx * 0.95, 5, film + arm * 0.07, 0.85);
    }
    return sprite;
  }

  function ensurePhospheneSprites() {
    if (phospheneSprites.smoke.length) return;
    for (let i = 0; i < 12; i += 1) {
      const film = i / 12;
      phospheneSprites.smoke.push(makePhospheneSprite("smoke", film));
      phospheneSprites.veil.push(makePhospheneSprite("veil", film));
      phospheneSprites.orb.push(makePhospheneSprite("orb", film));
    }
  }

  function drawPhospheneShape(ghost, rx, ry, film, alpha) {
    const bank = phospheneSprites[ghost.kind] || phospheneSprites.smoke;
    const sprite = bank[Math.floor(film * bank.length) % bank.length];
    const wide = ghost.kind === "veil" ? rx * 4.2 : rx * 3.6;
    const tall = ghost.kind === "veil" ? ry * 3.2 : Math.max(ry, rx * 0.72) * 3.6;
    ctx.globalAlpha = alpha;
    ctx.drawImage(sprite, -wide / 2, -tall / 2, wide, tall);
    ctx.globalAlpha = 1;
  }

  function drawGhostSmoke(now) {
    if (!ghosts.length) resetGhosts();
    ensurePhospheneSprites();
    const w = canvas.width;
    const h = canvas.height;
    const dt = ghostClock ? Math.min(0.05, (now - ghostClock) / 1000) : 0.016;
    ghostClock = now;
    const t = now * 0.000084;
    const span = Math.min(w, h);

    ctx.globalCompositeOperation = "source-over";
    if (!showVideo) {
      ctx.fillStyle = "#121014";
      ctx.fillRect(0, 0, w, h);
    } else {
      ctx.fillStyle = "rgba(18, 16, 20, 0.32)";
      ctx.fillRect(0, 0, w, h);
    }

    const haze = ctx.createRadialGradient(w * 0.5, h * 0.46, 12, w * 0.5, h * 0.5, Math.max(w, h) * 0.72);
    haze.addColorStop(0, "rgba(86, 80, 92, " + mix(0.2).toFixed(3) + ")");
    haze.addColorStop(0.62, "rgba(42, 38, 46, " + mix(0.12).toFixed(3) + ")");
    haze.addColorStop(1, "rgba(10, 9, 12, 0)");
    ctx.fillStyle = haze;
    ctx.fillRect(0, 0, w, h);

    for (let i = 0; i < ghosts.length; i += 1) {
      const ghost = ghosts[i];
      ghost.life += ghost.pace * dt;
      ghost.x += Math.sin(t * 0.65 + ghost.drift) * 0.012 * dt;
      ghost.y += Math.cos(t * 0.5 + ghost.drift * 1.4) * 0.0096 * dt;
      if (ghost.x < 0.05 || ghost.x > 0.95) ghost.drift += 0.4;
      if (ghost.y < 0.06 || ghost.y > 0.94) ghost.drift += 0.3;
      if (ghost.life >= 1) {
        ghost.life = 0;
        ghost.x = 0.08 + Math.random() * 0.84;
        ghost.y = 0.1 + Math.random() * 0.8;
        ghost.rx = 0.026 + Math.random() * 0.032;
        ghost.ry = 0.018 + Math.random() * 0.028;
        ghost.rot = Math.random() * Math.PI;
        ghost.drift = Math.random() * Math.PI * 2;
        ghost.pace = (0.028 + Math.random() * 0.03) * 1.2;
        ghost.film = Math.random();
        ghost.kind = ghost.kind || "smoke";
      }
      ghost.film = (ghost.film + dt * 0.042) % 1;
      const form = Math.sin(ghost.life * Math.PI);
      const alpha = mix(0.55 * form);
      if (alpha < 0.004) continue;
      const rx = ghost.rx * span * (0.85 + 0.3 * form);
      const ry = ghost.ry * span * (0.85 + 0.3 * form);
      const film = (ghost.film + t * 0.4) % 1;
      ctx.save();
      ctx.translate(ghost.x * w, ghost.y * h);
      ctx.rotate(ghost.rot + Math.sin(t * 1.68 + ghost.drift) * 0.35);
      ctx.globalCompositeOperation = showVideo ? "source-over" : "lighter";
      drawPhospheneShape(ghost, rx, ry, film, alpha);
      ctx.restore();
    }
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
  }

  function drawSmokeFractals(now) {
    const w = canvas.width;
    const h = canvas.height;
    if (!showVideo) {
      ctx.fillStyle = "#07060a";
      ctx.fillRect(0, 0, w, h);
    } else {
      ctx.fillStyle = "rgba(7, 6, 10, 0.18)";
      ctx.fillRect(0, 0, w, h);
    }
    drawSmoke(now);
    drawFractals(now);
  }

  function makeWarpSprite(hue) {
    const sprite = document.createElement("canvas");
    sprite.width = 96;
    sprite.height = 96;
    const paint = sprite.getContext("2d");
    for (let lobe = 0; lobe < 4; lobe += 1) {
      const ox = 48 + Math.cos(lobe * 1.7) * 10;
      const oy = 48 + Math.sin(lobe * 1.3) * 8;
      const blob = paint.createRadialGradient(ox, oy, 2, ox, oy, 34);
      const hueNow = (hue + lobe * 28) % 360;
      blob.addColorStop(0, "hsla(" + hueNow + ", 88%, 62%, 0.72)");
      blob.addColorStop(0.45, "hsla(" + ((hueNow + 36) % 360) + ", 80%, 46%, 0.32)");
      blob.addColorStop(1, "hsla(" + ((hueNow + 72) % 360) + ", 70%, 28%, 0)");
      paint.fillStyle = blob;
      paint.beginPath();
      paint.ellipse(ox, oy, 38, 26, lobe * 0.5, 0, Math.PI * 2);
      paint.fill();
    }
    return sprite;
  }

  function ensureWarpSprites() {
    if (warpSprites.length) return;
    for (let i = 0; i < 12; i += 1) warpSprites.push(makeWarpSprite(i * 30));
  }

  function resetWarp() {
    warp.length = 0;
    for (let i = 0; i < 36; i += 1) {
      warp.push({
        z: Math.random(),
        angle: Math.random() * Math.PI * 2,
        radius: 0.42 + Math.random() * 0.5,
        size: 0.18 + Math.random() * 0.2,
        spin: (Math.random() - 0.5) * 0.35,
        hue: Math.random() * 360,
      });
    }
  }

  let warpLayer = null;
  let warpPaint = null;

  function ensureWarpLayer(w, h) {
    const lw = Math.max(2, Math.round(w * 0.5));
    const lh = Math.max(2, Math.round(h * 0.5));
    if (!warpLayer) {
      warpLayer = document.createElement("canvas");
      warpPaint = warpLayer.getContext("2d", { alpha: true });
    }
    if (warpLayer.width !== lw || warpLayer.height !== lh) {
      warpLayer.width = lw;
      warpLayer.height = lh;
    }
    return { lw: lw, lh: lh };
  }

  function drawTimewarp(now) {
    if (!warp.length) resetWarp();
    ensureWarpSprites();
    const fullW = canvas.width;
    const fullH = canvas.height;
    const layer = ensureWarpLayer(fullW, fullH);
    const paint = warpPaint;
    const w = layer.lw;
    const h = layer.lh;
    const dt = warpClock ? Math.min(0.05, (now - warpClock) / 1000) : 0.016;
    warpClock = now;
    const cx = w * 0.5;
    const cy = h * 0.5;
    const span = Math.max(w, h);
    const travel = now * 0.00018;

    paint.setTransform(1, 0, 0, 1, 0, 0);
    paint.globalAlpha = 1;
    paint.globalCompositeOperation = "source-over";
    if (!showVideo) {
      paint.fillStyle = "#05040a";
      paint.fillRect(0, 0, w, h);
    } else {
      paint.clearRect(0, 0, w, h);
      paint.fillStyle = "rgba(5, 4, 10, 0.28)";
      paint.fillRect(0, 0, w, h);
    }

    const throat = paint.createRadialGradient(cx, cy, span * 0.02, cx, cy, span * 0.55);
    throat.addColorStop(0, "rgba(8, 6, 16, " + mix(0.15).toFixed(3) + ")");
    throat.addColorStop(0.35, "hsla(" + ((travel * 420) % 360).toFixed(1) + ", 80%, 42%, " + mix(0.16).toFixed(3) + ")");
    throat.addColorStop(1, "rgba(5, 4, 10, 0)");
    paint.fillStyle = throat;
    paint.fillRect(0, 0, w, h);

    paint.globalCompositeOperation = showVideo ? "source-over" : "lighter";
    for (let i = 0; i < warp.length; i += 1) {
      const puff = warp[i];
      puff.z += dt * (0.22 + puff.z * 0.55);
      puff.angle += puff.spin * dt + dt * 0.18;
      puff.hue = (puff.hue + dt * 48) % 360;
      if (puff.z >= 1.08) {
        puff.z = 0.02;
        puff.angle = Math.random() * Math.PI * 2;
        puff.radius = 0.42 + Math.random() * 0.5;
        puff.size = 0.18 + Math.random() * 0.2;
        puff.hue = (travel * 520 + Math.random() * 80) % 360;
      }
      const depth = Math.max(0.04, puff.z);
      const dist = puff.radius * span * (0.08 + depth * 0.92);
      const x = cx + Math.cos(puff.angle + travel * 1.4) * dist;
      const y = cy + Math.sin(puff.angle + travel * 1.4) * dist * 0.92;
      const radius = puff.size * span * (0.08 + depth * 0.72);
      const fade = depth < 0.12 ? depth / 0.12 : (depth > 0.92 ? Math.max(0, (1.08 - depth) / 0.16) : 1);
      const alpha = mix(0.7 * fade);
      if (alpha < 0.01 || radius < 2) continue;
      const sprite = warpSprites[Math.floor(puff.hue / 30) % warpSprites.length];
      const turn = puff.angle;
      paint.setTransform(Math.cos(turn), Math.sin(turn), -Math.sin(turn), Math.cos(turn), x, y);
      paint.globalAlpha = alpha;
      paint.drawImage(sprite, -radius, -radius * 0.78, radius * 2, radius * 1.56);
    }
    paint.setTransform(1, 0, 0, 1, 0, 0);
    paint.globalAlpha = 1;

    const core = paint.createRadialGradient(cx, cy, 0, cx, cy, span * 0.16);
    core.addColorStop(0, "rgba(4, 3, 8, " + (showVideo ? 0.08 : 0.55).toFixed(3) + ")");
    core.addColorStop(1, "rgba(4, 3, 8, 0)");
    paint.globalCompositeOperation = "source-over";
    paint.fillStyle = core;
    paint.fillRect(0, 0, w, h);

    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = 1;
    ctx.drawImage(warpLayer, 0, 0, fullW, fullH);
  }

  function drawDreamachine(now) {
    const hz = 10;
    const phase = (now / 1000) * hz;
    const on = (phase % 1) < 0.3;
    ctx.globalCompositeOperation = "source-over";
    if (on) {
      ctx.fillStyle = showVideo ? "rgba(246, 231, 200, 0.28)" : "#f6e7c8";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    } else {
      ctx.fillStyle = showVideo ? "rgba(5, 4, 3, 0.22)" : "#050403";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    }
  }

  function frame(now) {
    if (!loopOn) return;
    requestAnimationFrame(frame);
    if (frozen || level < 2 || !ensureCanvas()) return;
    sizeCanvas();
    const breathe = Math.sin((now - t0) * 0.001 * Math.PI * 2 * 1.4);
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (level === 7) {
      drawDreamachine(now);
      return;
    }
    if (level === 2) {
      drawSmokeFractals(now);
      return;
    }
    if (level === 3) {
      drawGhostSmoke(now);
      return;
    }
    if (level === 4) {
      drawTimewarp(now);
      return;
    }
    // Levels 5–6: field + pulse + patterns.
    drawGanzfeld(now, breathe);
    drawPulseVeil(breathe);
    drawPatterns(now, breathe);
  }

  return {
    LEVELS: LEVELS,
    setLevel: setLevel,
    setShowVideo: setShowVideo,
    setFrozen: setFrozen,
    wake: wake,
    musicScale: musicScale,
    level: function () { return level; },
  };
})();

window.Sensory = Sensory;
