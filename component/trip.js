/* Live color and warp on the movie. CSS filters stay on the graphics chip. */
(function () {
  const MODES = ["off", "hue", "melt", "warp", "trip", "neon", "invert", "prism", "kaleido", "bloom"];
  let mode = "off";
  let speed = 0.4;
  let colorizeBw = true;
  let phase = 0;
  let last = 0;
  let timer = 0;

  function node(id) {
    return document.getElementById(id);
  }

  function videos() {
    return [node("picture"), node("standby"), node("later")].filter(Boolean);
  }

  function clear(video) {
    video.style.filter = "";
    video.style.transform = "";
  }

  function look(t) {
    const wave = Math.sin(t * Math.PI * 2);
    const wave2 = Math.sin(t * Math.PI * 2 * 0.37 + 1.3);
    let hue = 0;
    let sat = 1;
    let contrast = 1;
    let bright = 1;
    let invert = 0;
    let turn = 0;
    let skew = 0;
    let scale = 1;
    const colored = mode === "hue" || mode === "melt" || mode === "trip" || mode === "neon" || mode === "prism" || mode === "kaleido" || mode === "bloom";
    if (colored) hue = (t * (mode === "prism" ? 720 : 360)) % 360;
    if (mode === "invert") {
      hue = (t * 180) % 360;
      invert = 0.35 + (wave * 0.5 + 0.5) * 0.65;
    }
    if (mode === "melt" || mode === "trip" || mode === "neon" || mode === "prism") sat = mode === "neon" ? 3 : 2.2 + wave * 0.7;
    else if (mode === "hue" || mode === "kaleido" || mode === "bloom") sat = mode === "bloom" ? 1.8 + wave * 0.8 : 1.6;
    if (mode === "melt" || mode === "trip" || mode === "neon") contrast = mode === "neon" ? 1.45 : 1.15 + wave2 * 0.2;
    if (mode === "melt" || mode === "trip" || mode === "bloom" || mode === "neon") {
      bright = mode === "bloom" ? 1.15 + (wave * 0.5 + 0.5) * 0.45 : (mode === "neon" ? 1.2 : 1.05 + wave * 0.12);
    }
    if (mode === "warp" || mode === "trip" || mode === "kaleido") {
      const wild = mode === "kaleido" ? 2.2 : 1;
      turn = wave2 * (mode === "trip" ? 2.4 : 3.2) * wild;
      skew = wave * (mode === "trip" ? 2.2 : 3.4) * (mode === "kaleido" ? 1.4 : 1);
      scale = 1.06 + (wave * 0.5 + 0.5) * (mode === "kaleido" ? 0.18 : (mode === "trip" ? 0.06 : 0.08));
    }
    const parts = [];
    if (invert) parts.push("invert(" + invert.toFixed(2) + ")");
    if (colored || mode === "invert") {
      // Black-and-white film has no chroma, so hue-rotate alone does nothing.
      // Optional sepia injects color first; hue-rotate then sweeps it.
      if (colorizeBw) {
        if (mode === "trip" || mode === "neon" || mode === "prism" || mode === "melt") {
          parts.push("sepia(1)");
        } else if (mode === "hue" || mode === "kaleido" || mode === "bloom" || mode === "invert") {
          parts.push("sepia(0.7)");
        }
        parts.push("saturate(" + Math.max(sat, mode === "trip" ? 2.8 : sat).toFixed(2) + ")");
      } else {
        parts.push("saturate(" + sat.toFixed(2) + ")");
      }
      parts.push("hue-rotate(" + hue.toFixed(1) + "deg)");
      parts.push("contrast(" + contrast.toFixed(2) + ")");
      parts.push("brightness(" + bright.toFixed(2) + ")");
    }
    const transform = turn || skew || scale !== 1
      ? "scale(" + scale.toFixed(3) + ") rotate(" + turn.toFixed(2) + "deg) skewX(" + skew.toFixed(2) + "deg)"
      : "";
    return { filter: parts.join(" "), transform: transform };
  }

  function isWebm(video) {
    const src = (video.currentSrc || video.getAttribute("src") || "").split("#")[0].split("?")[0].toLowerCase();
    return src.endsWith(".webm");
  }

  function screen() {
    return node("trip-screen");
  }

  function phoneScreen() {
    const coarse = window.matchMedia && window.matchMedia("(hover: none) and (pointer: coarse)").matches;
    return Boolean(coarse || /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || ""));
  }

  function visible() {
    const held = videos().find(function (video) { return video.classList.contains("hold"); });
    if (held) return held;
    return videos().find(function (video) {
      return video.style.visibility !== "hidden"
        && !video.classList.contains("back")
        && !video.classList.contains("nofeed")
        && !video.classList.contains("pending-pic");
    }) || null;
  }

  let raf = 0;
  let mirrorVideo = null;

  function stopMirror() {
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    mirrorVideo = null;
    const canvas = screen();
    if (canvas) {
      canvas.hidden = true;
      canvas.style.filter = "";
      canvas.style.transform = "";
    }
    videos().forEach(function (video) { video.classList.remove("trip-mirror"); });
  }

  function blit() {
    const canvas = screen();
    const video = mirrorVideo;
    if (!canvas || canvas.hidden || !video || video.readyState < 2 || video.videoWidth < 1) return;
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (w < 2 || h < 2) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const bw = Math.round(w * dpr);
    const bh = Math.round(h * dpr);
    if (canvas.width !== bw || canvas.height !== bh) {
      canvas.width = bw;
      canvas.height = bh;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, w, h);
    const scale = Math.min(w / video.videoWidth, h / video.videoHeight);
    const dw = video.videoWidth * scale;
    const dh = video.videoHeight * scale;
    try {
      ctx.drawImage(video, (w - dw) / 2, (h - dh) / 2, dw, dh);
    } catch (error) {
      video.dataset.mirrorFail = "1";
      stopMirror();
    }
  }

  function posterUp() {
    const poster = node("poster");
    return Boolean(poster && !poster.hidden);
  }

  function loop() {
    const show = visible();
    if (mode === "off" || posterUp() || !show || !isWebm(show) || show.dataset.mirrorFail === "1") {
      stopMirror();
      return;
    }
    mirrorVideo = show;
    show.classList.add("trip-mirror");
    show.style.filter = "";
    show.style.transform = "";
    blit();
    raf = requestAnimationFrame(loop);
  }

  function startMirror(video, style) {
    const canvas = screen();
    if (!canvas || video.dataset.mirrorFail === "1") return;
    videos().forEach(function (item) {
      if (item !== video) item.classList.remove("trip-mirror");
    });
    video.classList.add("trip-mirror");
    video.style.filter = "";
    video.style.transform = "";
    canvas.hidden = false;
    canvas.style.filter = style.filter;
    canvas.style.transform = style.transform;
    mirrorVideo = video;
    if (!raf) raf = requestAnimationFrame(loop);
  }

  function paint() {
    const style = mode === "off" ? { filter: "", transform: "" } : look(phase);
    const generated = node("generated");
    const show = visible();
    // Phones get the effect on the video element. The copied frame is only for desktop WebM.
    const useMirror = Boolean(
      show && mode !== "off" && !phoneScreen() && !posterUp() && isWebm(show) && show.dataset.mirrorFail !== "1"
    );
    if (useMirror) startMirror(show, style);
    else stopMirror();
    for (const video of videos()) {
      const hidden = video.classList.contains("back") || video.classList.contains("nofeed") || video.classList.contains("pending-pic") || video.style.visibility === "hidden";
      if (useMirror || mode === "off" || hidden || (isWebm(video) && !phoneScreen())) clear(video);
      else {
        video.style.filter = style.filter;
        video.style.transform = style.transform;
      }
    }
    if (!generated) return;
    if (mode === "off" || generated.hidden) clear(generated);
    else {
      generated.style.filter = style.filter;
      generated.style.transform = style.transform;
    }
  }

  function stop() {
    if (timer) clearTimeout(timer);
    timer = 0;
  }

  function tick() {
    timer = 0;
    if (mode === "off" || document.hidden || speed <= 0) return;
    const now = performance.now();
    const dt = last ? Math.min(0.12, (now - last) / 1000) : 0;
    last = now;
    phase += dt * (0.04 + speed * 1.7);
    paint();
    timer = setTimeout(tick, 90);
  }

  function apply() {
    stop();
    if (!document.hidden) paint();
    else {
      for (const video of videos()) clear(video);
    }
    if (mode !== "off" && speed > 0 && !document.hidden) {
      last = 0;
      timer = setTimeout(tick, 90);
    }
  }

  document.addEventListener("visibilitychange", apply);

  window.Trip = {
    setMode(value) {
      mode = MODES.indexOf(value) >= 0 ? value : "off";
      apply();
    },
    setSpeed(value) {
      const next = Math.max(0, Math.min(1, Number(value) || 0));
      const wasStill = speed <= 0;
      speed = next;
      if (mode !== "off" && wasStill && speed > 0) apply();
    },
    setColorizeBw(value) {
      const next = Boolean(value);
      if (next === colorizeBw) return;
      colorizeBw = next;
      apply();
    },
  };
})();
