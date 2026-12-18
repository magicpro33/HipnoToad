/* Sensory lab: Ganzfeld, soft pulse, Klüver morph, noise beds, closed-eye flicker.
   Levels stack: 1 = current player only; 2–6 add phases from the research plan. */
const Sensory = (() => {
  const LEVELS = {
    1: "current",
    2: "ganzfeld",
    3: "pulse",
    4: "pattern",
    5: "pareidolia",
    6: "dreamachine",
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
          // Emphasize speech-ish mid band via cheap shaping; filter does the rest.
          data[i] = white * (0.55 + 0.45 * Math.sin(i * 0.0017));
        } else {
          // Approximate pink: leaky integrator on white.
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
    } else if (kind === "pink") {
      noiseFilter.type = "lowpass";
      noiseFilter.frequency.value = 1200;
      noiseGain.gain.value = 0.2;
    } else if (kind === "speech" || kind === "phantom") {
      noiseFilter.type = "bandpass";
      noiseFilter.frequency.value = 1400;
      noiseFilter.Q.value = 0.9;
      noiseGain.gain.value = kind === "phantom" ? 0.12 : 0.18;
    }
    const buffer = makeNoiseBuffer(kind === "brown" ? "brown" : kind === "speech" || kind === "phantom" ? "speech" : "pink");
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

  // Audio beds by level only:
  // 2–4 brown (multimodal Ganzfeld), 5 phantom/speech, 6 silent (flicker only).
  function syncBed() {
    if (level === 5) startNoise("phantom");
    else if (level >= 2 && level <= 4) startNoise("brown");
    else startNoise("off");
  }

  function syncBodyClasses() {
    document.body.classList.toggle("sensory-on", level >= 2);
    document.body.classList.toggle("sensory-dream", level >= 6);
    document.body.classList.toggle("sensory-video", level >= 2 && showVideo);
  }

  function setShowVideo(value) {
    showVideo = Boolean(value);
    syncBodyClasses();
  }

  function setLevel(next) {
    const n = Math.max(1, Math.min(6, Math.round(Number(next) || 1)));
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
    // When the picture stays visible, keep the field as a light wash.
    return showVideo ? base * 0.34 : base;
  }

  function setFrozen(value) {
    frozen = Boolean(value);
    if (!masterGain || !audioCtx) return;
    if (frozen || level < 2 || level === 6) {
      masterGain.gain.setTargetAtTime(0, audioCtx.currentTime, 0.05);
    } else {
      masterGain.gain.setTargetAtTime(0.55, audioCtx.currentTime, 0.08);
    }
  }

  function wake() {
    ensureAudio();
  }

  function musicScale() {
    if (frozen || level < 2 || level === 6) return 1;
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
    const light = level >= 3 ? 0.42 + 0.16 * breathe : 0.5;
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
    // Soft luminance breathe under 2 Hz — not a hard strobe.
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
    // Soft lattice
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

  function drawDreamachine(now) {
    // ~10 Hz rhythmic full-field pulse (research peak). Closed-eye use.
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
    // Soft pulse target ≈ 1.4 Hz (under seizure flash guidance for default modes).
    const breathe = Math.sin((now - t0) * 0.001 * Math.PI * 2 * 1.4);
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // Each level draws only what it needs (plus lower sensory layers 2–5).
    if (level === 6) {
      drawDreamachine(now);
      return;
    }
    if (level >= 2) drawGanzfeld(now, breathe);
    if (level >= 3) drawPulseVeil(breathe);
    if (level >= 4) drawPatterns(now, breathe);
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
