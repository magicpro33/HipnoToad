/* Live color and warp on the movie. CSS filters stay on the graphics chip. */
(function () {
  const MODES = ["off", "hue", "melt", "warp", "trip", "neon", "invert", "prism", "kaleido", "bloom"];
  let mode = "off";
  let speed = 0.4;
  let phase = 0;
  let last = 0;
  let timer = 0;

  function node(id) {
    return document.getElementById(id);
  }

  function videos() {
    return [node("picture"), node("standby")].filter(Boolean);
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
      parts.push("hue-rotate(" + hue.toFixed(1) + "deg)");
      parts.push("saturate(" + sat.toFixed(2) + ")");
      parts.push("contrast(" + contrast.toFixed(2) + ")");
      parts.push("brightness(" + bright.toFixed(2) + ")");
    }
    const transform = turn || skew || scale !== 1
      ? "scale(" + scale.toFixed(3) + ") rotate(" + turn.toFixed(2) + "deg) skewX(" + skew.toFixed(2) + "deg)"
      : "";
    return { filter: parts.join(" "), transform: transform };
  }

  function isWebm(video) {
    const src = (video.currentSrc || video.getAttribute("src") || "").split("?")[0].toLowerCase();
    return src.endsWith(".webm");
  }

  function paint() {
    const style = mode === "off" ? { filter: "", transform: "" } : look(phase);
    const generated = node("generated");
    const targets = videos();
    if (generated) targets.push(generated);
    for (const video of targets) {
      const hiddenGenerated = video === generated && generated.hidden;
      if (mode === "off" || hiddenGenerated || isWebm(video) || (video.classList && video.classList.contains("back"))) {
        clear(video);
        continue;
      }
      video.style.filter = style.filter;
      video.style.transform = style.transform;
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
  };
})();
