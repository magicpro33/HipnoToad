/* Streamlit player. The catalog picks a picture and a song in Python.
   The next picture and the next song are already loading, so Next swaps immediately. */
(function () {
  function sendBack(type, data) {
    window.parent.postMessage(Object.assign({ isStreamlitMessage: true, type: type }, data || {}), "*");
  }

  const Streamlit = {
    API_VERSION: 1,
    RENDER_EVENT: "streamlit:render",
    events: new EventTarget(),
    setComponentReady() {
      window.addEventListener("message", onMessage);
      sendBack("streamlit:componentReady", { apiVersion: 1 });
    },
    setFrameHeight(height) {
      sendBack("streamlit:setFrameHeight", { height: height });
    },
    setComponentValue(value) {
      sendBack("streamlit:setComponentValue", { value: value, dataType: "json" });
    },
  };

  function onMessage(event) {
    const data = event.data || {};
    if (data.type !== Streamlit.RENDER_EVENT) return;
    const detail = { args: data.args || {}, disabled: Boolean(data.disabled) };
    Streamlit.events.dispatchEvent(new CustomEvent(Streamlit.RENDER_EVENT, { detail: detail }));
  }

  let front = document.getElementById("picture");
  let back = document.getElementById("standby");
  let later = document.getElementById("later");
  let music = document.createElement("audio");
  let musicNext = document.createElement("audio");
  let musicLater = document.createElement("audio");
  music.id = "music";
  music.preload = "auto";
  musicNext.id = "music-next";
  musicNext.preload = "auto";
  musicNext.muted = true;
  musicLater.id = "music-later";
  musicLater.preload = "auto";
  musicLater.muted = true;
  document.body.appendChild(music);
  document.body.appendChild(musicNext);
  document.body.appendChild(musicLater);
  let videoQueue = [];
  let audioQueue = [];
  let shownVideo = null;
  let shownAudio = null;
  const spotify = document.getElementById("spotify");
  const veil = document.getElementById("veil");
  const loading = document.getElementById("loading");
  const generated = document.getElementById("generated");
  const pictureLine = document.getElementById("picture-line");
  const musicLine = document.getElementById("music-line");
  const statusLine = document.getElementById("status-line");
  const poster = document.getElementById("poster");

  let args = {};
  let unlocked = false;
  let videoId = "";
  let audioId = "";
  let pending = false;
  let lastSeq = -1;
  let spotifyOn = false;
  let spotifyAnchor = performance.now();
  let held = false;
  let playedAhead = false;
  let playedAudioAhead = false;
  let vibeSync = false;
  let leftVideoId = "";
  let leftAudioId = "";
  let revealToken = 0;
  let stagingId = "";
  let stageFails = 0;
  const failedVideo = {};
  let pendingNote = "";
  let pendingTimer = 0;
  let localVolume = null;
  let seenVolume = null;
  let localPictureOpacity = null;
  let seenPictureOpacity = null;
  const volumeBox = document.getElementById("volume-pick");
  const volumeInput = document.getElementById("volume");
  const volumeValue = document.getElementById("volume-value");
  const pictureFadeBox = document.getElementById("picture-fade");
  const pictureFadeInput = document.getElementById("picture-opacity");
  const pictureFadeValue = document.getElementById("picture-fade-value");
  const pausedLabel = document.getElementById("paused");
  const riskGate = document.getElementById("risk-gate");
  const riskYes = document.getElementById("risk-yes");
  const riskNo = document.getElementById("risk-no");
  let riskOk = false;

  function paintRisk() {
    if (!riskGate) return;
    riskGate.hidden = Boolean(riskOk);
  }

  function closeApp() {
    try {
      if (window.top && window.top !== window) window.top.close();
      else window.close();
    } catch (error) { /* ignore */ }
    try {
      const root = window.top || window;
      root.location.replace("about:blank");
    } catch (error) {
      try { window.location.replace("about:blank"); } catch (err) { /* ignore */ }
    }
  }

  function send(action, reason) {
    if (pending) return;
    pending = true;
    pendingNote = "Finding another…";
    statusLine.textContent = pendingNote;
    clearTimeout(pendingTimer);
    pendingTimer = setTimeout(function () {
      pending = false;
      pendingNote = "";
      loading.hidden = true;
      if (statusLine.textContent === "Finding another…") statusLine.textContent = "";
    }, 12000);
    Streamlit.setComponentValue({
      action: action,
      reason: reason || "click",
      tick: Date.now(),
    });
  }

  function sendQuiet(action, item) {
    Streamlit.setComponentValue({
      action: action,
      reason: "buffer",
      item: item || null,
      tick: Date.now(),
    });
  }

  function playEl(el) {
    if (!el || !el.getAttribute("src")) return;
    const token = el._hipnoToken || 0;
    const attempt = el.play();
    if (!attempt || typeof attempt.catch !== "function") return;
    attempt.catch(function (error) {
      if ((el._hipnoToken || 0) !== token || !unlocked || held) return;
      if (!error || error.name !== "NotAllowedError") return;
      if (el === music || el === musicNext || el === musicLater) return;
      el.muted = true;
      const retry = el.play();
      if (retry && typeof retry.catch === "function") retry.catch(function () {});
    });
  }

  function gestureUnlock(el) {
    if (!el || !el.getAttribute("src")) return;
    const token = el._hipnoToken || 0;
    const at = el.currentTime || 0;
    el.muted = true;
    const attempt = el.play();
    const settle = function () {
      if ((el._hipnoToken || 0) !== token) return;
      el.pause();
      el.muted = true;
      try { if (at) el.currentTime = at; } catch (error) { /* not seekable yet */ }
    };
    if (attempt && typeof attempt.then === "function") attempt.then(settle).catch(settle);
    else settle();
  }

  function line(node, label, item) {
    const title = item && item.title ? item.title : "Waiting";
    const meta = [item && item.creator, item && item.source_label].filter(Boolean).join(" · ");
    node.replaceChildren();
    const name = document.createElement("strong");
    name.textContent = label + "  " + title;
    node.append(name);
    if (meta) node.append(document.createTextNode("  ·  " + meta));
  }

  function soundReady() {
    const mode = args.soundtrack || "free";
    if (mode === "none" || mode === "movie") return true;
    return Boolean(args.audio && (args.audio.stream_url || args.audio.spotify_id));
  }

  function pictureReady() {
    if ((args.pictureMode || "mix") === "generated") return true;
    return Boolean(args.video && (args.video.stream_url || args.video.playback === "generated"));
  }

  function hasFrame(el) {
    if (!el || el.style.visibility === "hidden" || el.error) return false;
    if (!(el.currentSrc || el.getAttribute("src"))) return false;
    if (el.videoWidth <= 0) return false;
    return el.readyState >= 2 || !el.paused || el.currentTime > 0;
  }

  function paintPoster() {
    const generatedOn = generated && !generated.hidden;
    const live = hasFrame(front);
    const show = unlocked && veil.hidden && !generatedOn && !live;
    if (poster) poster.hidden = !show;
    front.classList.toggle("nofeed", show);
  }

  function stamp(el) {
    el._hipnoToken = (el._hipnoToken || 0) + 1;
  }

  function release(el) {
    stamp(el);
    el.pause();
    el.dataset.id = "";
    el.dataset.clipEnd = "";
    el.dataset.blank = "";
    el.removeAttribute("src");
    try { el.load(); } catch (error) { /* element released */ }
  }

  function musicLevelNow() {
    const fromApp = Number(args.musicVolume);
    const appLevel = Number.isFinite(fromApp) ? Math.max(0, Math.min(1, fromApp)) : 0.85;
    if (seenVolume !== null && Math.abs(appLevel - seenVolume) > 0.0001) localVolume = null;
    seenVolume = appLevel;
    const base = localVolume === null ? appLevel : localVolume;
    const duck = window.Sensory && typeof Sensory.musicScale === "function" ? Sensory.musicScale() : 1;
    return Math.max(0, Math.min(1, base * duck));
  }

  function pictureOpacityNow() {
    const fromApp = Number(args.sensoryVideoOpacity);
    const appLevel = Number.isFinite(fromApp) ? Math.max(0, Math.min(1, fromApp)) : 1;
    if (seenPictureOpacity !== null && Math.abs(appLevel - seenPictureOpacity) > 0.0001) {
      localPictureOpacity = null;
    }
    seenPictureOpacity = appLevel;
    if (!args.sensoryShowVideo) return 1;
    return localPictureOpacity === null ? appLevel : localPictureOpacity;
  }

  function applyPictureOpacity() {
    const opacity = pictureOpacityNow();
    document.documentElement.style.setProperty("--picture-opacity", String(opacity));
    if (!pictureFadeBox || !pictureFadeInput) return;
    const show = Boolean(args.sensoryShowVideo);
    pictureFadeBox.hidden = !show;
    if (!show) return;
    if (document.activeElement !== pictureFadeInput) {
      const percent = String(Math.round(opacity * 100));
      pictureFadeInput.value = percent;
      if (pictureFadeValue) pictureFadeValue.textContent = percent;
    }
  }

  function paintVolume() {
    if (!volumeInput) return;
    const level = musicLevelNow();
    const free = (args.soundtrack || "free") === "free" && !spotifyOn;
    volumeInput.disabled = !free;
    volumeBox.classList.toggle("off", !free);
    volumeBox.title = free ? "" : "Volume applies to the music this app plays. Use the Spotify bar for Spotify.";
    if (document.activeElement !== volumeInput) {
      const percent = String(Math.round(level * 100));
      volumeInput.value = percent;
      volumeValue.textContent = percent;
    }
  }

  function applyVolumes() {
    const hearMovie = args.soundtrack === "movie";
    const pictureVolume = hearMovie ? 1 : Number(args.pictureVolume);
    const level = Number.isFinite(pictureVolume) ? Math.max(0, Math.min(1, pictureVolume)) : 0;
    front.volume = level;
    front.muted = level <= 0.001;
    back.volume = 0;
    back.muted = true;
    const musicLevel = musicLevelNow();
    music.volume = musicLevel;
    music.muted = musicLevel <= 0.001;
    musicNext.volume = musicLevel;
    musicNext.muted = true;
    musicLater.volume = musicLevel;
    musicLater.muted = true;
  }

  function frameShown(el) {
    return Boolean(el && el.videoWidth > 0 && !el.error && (el.readyState >= 3 || el.currentTime > 0.2));
  }

  function videoBuffers() {
    return [back, later].filter(function (el) { return el && el !== front; });
  }

  function elementHoldingVideo(item) {
    if (!item || !item.id) return null;
    const buffers = videoBuffers();
    for (let i = 0; i < buffers.length; i += 1) {
      const el = buffers[i];
      if (el.getAttribute("src") && String(el.dataset.id) === String(item.id) && el.dataset.blank !== String(item.id)) {
        return el;
      }
    }
    return null;
  }

  function promoteVideo(item, fromServer, incomingEl, deferPlay) {
    stagingId = "";
    const outgoing = front;
    const incoming = incomingEl || elementHoldingVideo(item) || back;
    revealToken += 1;
    const token = revealToken;
    if (!fromServer) leftVideoId = String(videoId || "");
    front = incoming;
    if (back === incoming) back = outgoing;
    else if (later === incoming) later = outgoing;
    else back = outgoing;
    videoId = item.id;
    shownVideo = item;
    playedAhead = !fromServer;
    incoming.dataset.id = String(item.id);
    incoming.classList.remove("back", "nofeed", "trip-mirror", "hold");
    incoming.classList.add("pending-pic");
    incoming.style.visibility = "visible";
    incoming.style.filter = "";
    incoming.style.transform = "";
    incoming.style.zIndex = "1";
    const keepOld = Boolean(
      outgoing && outgoing !== incoming && outgoing.getAttribute("src") && !outgoing.error && outgoing.videoWidth > 0
    );
    if (keepOld) {
      outgoing.classList.remove("back", "nofeed", "trip-mirror");
      outgoing.classList.add("hold");
      outgoing.style.visibility = "visible";
      outgoing.style.zIndex = "3";
    } else if (outgoing && outgoing !== incoming) {
      outgoing.classList.remove("hold");
      outgoing.classList.add("back");
      release(outgoing);
    }
    applyVolumes();
    if (!deferPlay && unlocked && !held) playEl(incoming);
    else incoming.pause();
    line(pictureLine, "Picture", item);
    paintPoster();
    if (!keepOld) {
      incoming.classList.remove("pending-pic");
      return;
    }
    let settled = false;
    const stopWait = function () {
      incoming.removeEventListener("timeupdate", onTime);
      incoming.removeEventListener("error", onError);
    };
    const succeed = function () {
      if (settled || token !== revealToken) return;
      settled = true;
      stopWait();
      incoming.classList.remove("pending-pic");
      outgoing.classList.remove("hold");
      outgoing.style.zIndex = "";
      outgoing.classList.add("back");
      if (outgoing !== front) release(outgoing);
      paintPoster();
    };
    const fail = function () {
      if (settled || token !== revealToken) return;
      settled = true;
      stopWait();
      failedVideo[String(item.id)] = true;
      incoming.classList.remove("pending-pic");
      incoming.classList.add("back");
      incoming.style.zIndex = "";
      outgoing.classList.remove("hold");
      outgoing.style.zIndex = "";
      outgoing.classList.remove("back");
      front = outgoing;
      back = incoming;
      videoId = outgoing.dataset.id || videoId;
      playedAhead = false;
      release(incoming);
      applyVolumes();
      if (unlocked && !held && outgoing.getAttribute("src")) playEl(outgoing);
      paintPoster();
      Streamlit.setComponentValue({
        action: "drop-video",
        reason: "error",
        item: { id: String(item.id) },
        tick: Date.now(),
      });
    };
    const onTime = function () { if (frameShown(incoming)) succeed(); };
    const onError = function () { fail(); };
    incoming.addEventListener("timeupdate", onTime);
    incoming.addEventListener("error", onError);
    if (incoming.requestVideoFrameCallback) {
      try {
        incoming.requestVideoFrameCallback(function () {
          if (incoming.videoWidth > 0 && !incoming.error) succeed();
        });
      } catch (error) { /* this browser has no frame callback */ }
    }
    const limit = incoming.readyState >= 2 && incoming.videoWidth > 0 ? 2500 : 7000;
    setTimeout(function () {
      if (frameShown(incoming)) succeed();
      else fail();
    }, limit);
  }

  function pointVideo(el, item) {
    const url = item && item.stream_url ? item.stream_url : "";
    if (url.indexOf("/local-clip?") >= 0) el.crossOrigin = "anonymous";
    else el.removeAttribute("crossorigin");
    el.src = url;
  }

  function loadFront(video) {
    playedAhead = false;
    leftVideoId = "";
    videoId = video.id;
    shownVideo = video;
    stamp(front);
    front.dataset.id = String(video.id);
    front.dataset.clipEnd = "Infinity";
    front.classList.remove("back", "nofeed", "trip-mirror", "pending-pic", "hold");
    back.classList.add("back");
    front.style.visibility = "visible";
    front.style.filter = "";
    front.style.transform = "";
    front.style.zIndex = "";
    pointVideo(front, video);
    paintPoster();
    if (unlocked && !held) playEl(front);
  }

  function applyVideo(video) {
    const useGenerated = (args.pictureMode || "") === "generated" || (video && video.playback === "generated");
    generated.hidden = !useGenerated;
    if (useGenerated) {
      front.style.visibility = "hidden";
      back.style.visibility = "hidden";
      if (!video || String(videoId) !== String(video.id || "generated")) {
        videoId = (video && video.id) || "generated";
        playedAhead = false;
        leftVideoId = "";
        release(front);
        if (window.Generated) {
          Generated.attach();
          Generated.reseed();
          Generated.start();
        }
      } else if (window.Generated && !held) {
        Generated.start();
      }
      return;
    }
    front.style.visibility = "visible";
    back.style.visibility = "visible";
    if (window.Generated) Generated.stop();
    if (!video || !video.stream_url) return;
    if (failedVideo[String(video.id)]) return;
    if (String(video.id) === String(videoId)) {
      playedAhead = false;
      leftVideoId = "";
      shownVideo = video;
      if (unlocked && !held && !vibeSync && front.paused && front.getAttribute("src") && !front.error) playEl(front);
      return;
    }
    if (playedAhead && leftVideoId && String(video.id) === String(leftVideoId)) return;
    const readyEl = elementHoldingVideo(video);
    if (readyEl && readyEl.readyState >= 2 && !readyEl.error) {
      stagingId = "";
      promoteVideo(video, true, readyEl);
      return;
    }
    // Keep the current frame up until the new file has a picture of its own.
    if (front.getAttribute("src") && !front.error) {
      stagingId = String(video.id);
      primeVideo(video);
      return;
    }
    stagingId = "";
    loadFront(video);
  }

  function audioBuffers() {
    return [musicNext, musicLater].filter(function (el) { return el && el !== music; });
  }

  function elementHoldingAudio(item) {
    if (!item || !item.id) return null;
    const buffers = audioBuffers();
    for (let i = 0; i < buffers.length; i += 1) {
      const el = buffers[i];
      if (el.getAttribute("src") && String(el.dataset.id) === String(item.id)) return el;
    }
    return null;
  }

  function promoteAudio(item, fromServer, deferPlay) {
    if (!fromServer) leftAudioId = String(audioId || "");
    music.pause();
    const previous = music;
    const incoming = elementHoldingAudio(item) || musicNext;
    music = incoming;
    if (musicNext === incoming) musicNext = previous;
    else if (musicLater === incoming) musicLater = previous;
    else musicNext = previous;
    audioId = item.id;
    shownAudio = item;
    music.dataset.id = String(item.id);
    playedAudioAhead = !fromServer;
    release(previous);
    applyVolumes();
    if (!deferPlay && unlocked && !held) playEl(music);
    else music.pause();
    line(musicLine, "Music", item);
    if (window.Visuals) Visuals.tap(music);
  }

  function applyAudio(audio, force) {
    if (!force && playedAudioAhead && audio && leftAudioId && String(audio.id) === String(leftAudioId)) return;
    if (!force && audio && String(audio.id) === String(audioId)) {
      playedAudioAhead = false;
      leftAudioId = "";
    }
    const embed = audio && (audio.playback === "spotify" || audio.playback === "spotify-playlist") && audio.spotify_id;
    if (embed) {
      music.pause();
      musicNext.pause();
      const kind = audio.playback === "spotify-playlist" ? "playlist" : "track";
      const src = "https://open.spotify.com/embed/" + kind + "/" + encodeURIComponent(audio.spotify_id) + "?utm_source=generator&theme=0";
      if (force || String(audio.id) !== String(audioId)) {
        audioId = audio.id;
        spotify.src = src;
        spotifyAnchor = performance.now();
      }
      spotify.hidden = false;
      spotifyOn = true;
      document.body.classList.add("spotify-on");
      return;
    }
    if (spotifyOn) {
      spotify.hidden = true;
      spotify.removeAttribute("src");
      spotifyOn = false;
      document.body.classList.remove("spotify-on");
    }
    if (!audio || !audio.stream_url) {
      if (audioId) {
        music.pause();
        release(music);
        audioId = "";
        playedAudioAhead = false;
        leftAudioId = "";
      }
      return;
    }
    if (!force && String(audio.id) === String(audioId)) {
      shownAudio = audio;
      if (unlocked && !held && !vibeSync && !spotifyOn && music.paused && music.getAttribute("src")) playEl(music);
      return;
    }
    const audioReady = [musicNext, musicLater].find(function (el) {
      return el.getAttribute("src") && String(el.dataset.id) === String(audio.id);
    });
    if (audioReady) {
      if (audioReady === musicLater) {
        const swap = musicNext;
        musicNext = musicLater;
        musicLater = swap;
      }
      promoteAudio(audio, true);
      return;
    }
    playedAudioAhead = false;
    leftAudioId = "";
    audioId = audio.id;
    shownAudio = audio;
    stamp(music);
    music.dataset.id = String(audio.id);
    music.src = audio.stream_url;
    if (unlocked && !held) playEl(music);
  }

  function loadVideoBuffer(el, item) {
    if (!el || !item || !item.stream_url) return;
    if (el.getAttribute("src") && String(el.dataset.id) === String(item.id)) return;
    stamp(el);
    el.dataset.id = String(item.id);
    el.muted = true;
    el.preload = "auto";
    pointVideo(el, item);
    try { el.load(); } catch (error) { /* buffering */ }
  }

  function syncQueues() {
    videoQueue = [args.upcomingVideo, args.upcomingVideo2].filter(function (item) {
      return item && item.id && (args.vibePlay || String(item.id) !== String(videoId));
    });
    audioQueue = [args.upcomingAudio, args.upcomingAudio2].filter(function (item) {
      return item && item.id && (args.vibePlay || String(item.id) !== String(audioId));
    });
  }

  function primeVideo(item) {
    if (stagingId && item) {
      const slot = videoBuffers().find(function (el) { return !el.getAttribute("src"); }) || back;
      loadVideoBuffer(slot, item);
      return;
    }
    const wanted = videoQueue.filter(function (row) {
      return row && row.stream_url && (args.pictureMode || "") !== "generated";
    });
    wanted.forEach(function (row) {
      if (elementHoldingVideo(row)) return;
      const slot = videoBuffers().find(function (el) {
        const id = String(el.dataset.id || "");
        return !id || !wanted.some(function (keep) { return String(keep.id) === id; });
      });
      if (slot) loadVideoBuffer(slot, row);
    });
  }

  function primeAudio(item) {
    const wanted = (item ? [item] : audioQueue).filter(function (row) {
      return row && row.stream_url && row.playback !== "spotify" && row.playback !== "spotify-playlist"
        && (args.vibePlay || String(row.id) !== String(audioId));
    });
    if (!item) {
      audioQueue.forEach(function (row) {
        if (!row || !row.stream_url || row.playback === "spotify" || row.playback === "spotify-playlist") return;
        if (elementHoldingAudio(row)) return;
        const slot = audioBuffers().find(function (el) {
          const id = String(el.dataset.id || "");
          return !id || !audioQueue.some(function (keep) { return keep && String(keep.id) === id; });
        });
        if (!slot) return;
        stamp(slot);
        slot.dataset.id = String(row.id);
        slot.muted = true;
        slot.preload = "auto";
        slot.src = row.stream_url;
        try { slot.load(); } catch (error) { /* buffering */ }
      });
      return;
    }
    if (!wanted.length) return;
    const row = wanted[0];
    if (elementHoldingAudio(row)) return;
    const slot = audioBuffers()[0] || musicNext;
    stamp(slot);
    slot.dataset.id = String(row.id);
    slot.muted = true;
    slot.src = row.stream_url;
    try { slot.load(); } catch (error) { /* buffering */ }
  }

  function bufferedVideo(item) {
    return Boolean(item && item.stream_url && elementHoldingVideo(item));
  }

  let vibeWait = 0;
  let vibeStartedSeq = 0;

  function vibeVideoElement(item) {
    if (!item || !item.id) return null;
    if (String(front.dataset.id || "") === String(item.id) && front.getAttribute("src") && !front.error) return front;
    return elementHoldingVideo(item);
  }

  function vibeAudioElement(item) {
    if (!item || !item.id) return null;
    if (String(music.dataset.id || audioId || "") === String(item.id) && music.getAttribute("src") && !music.error) return music;
    return elementHoldingAudio(item);
  }

  function vibeVideoReady(item) {
    const el = vibeVideoElement(item);
    if (!el || el.error || el.readyState < 3 || !(el.videoWidth > 0) || el.seeking) return false;
    const start = Number(item.video_start);
    if (Number.isFinite(start) && start > 0.15 && Math.abs(el.currentTime - start) > 0.6) {
      try { el.currentTime = start; } catch (error) { /* seek when the clip can */ }
      return false;
    }
    return true;
  }

  function vibeAudioReady(item) {
    if (!item || !item.id) return true;
    if (item.playback === "spotify" || item.playback === "spotify-playlist") return true;
    if (!item.stream_url) return true;
    const el = vibeAudioElement(item);
    return Boolean(el && !el.error && el.readyState >= 3);
  }

  function playVibeTogether(videoEl, audioEl) {
    let started = false;
    const ready = function () {
      const videoOk = !videoEl || (!videoEl.error && videoEl.readyState >= 3 && !videoEl.seeking);
      const audioOk = !audioEl || (!audioEl.error && audioEl.readyState >= 3);
      return videoOk && audioOk;
    };
    const start = function () {
      if (started || held || !ready()) return;
      started = true;
      vibeSync = false;
      if (audioEl) {
        try { audioEl.currentTime = 0; } catch (error) { /* start the song from the beginning */ }
      }
      if (videoEl) playEl(videoEl);
      if (audioEl) playEl(audioEl);
      applyVolumes();
    };
    if (videoEl) videoEl.addEventListener("canplay", start);
    if (audioEl) audioEl.addEventListener("canplay", start);
    start();
    const retry = setInterval(function () {
      if (started) {
        clearInterval(retry);
        return;
      }
      start();
    }, 80);
    setTimeout(function () { clearInterval(retry); }, 12000);
  }

  function beginBufferedVibe(video, audio, action) {
    const videoEl = vibeVideoElement(video);
    if (!videoEl) return false;
    const audioElReady = audio && audio.stream_url ? vibeAudioElement(audio) : null;
    if (audio && audio.stream_url && audio.playback !== "spotify" && audio.playback !== "spotify-playlist" && !audioElReady) {
      return false;
    }
    held = false;
    vibeSync = true;
    if (videoEl !== front) promoteVideo(video, false, videoEl, true);
    else {
      videoId = video.id;
      shownVideo = video;
      playedAhead = true;
      leftVideoId = String(video.id);
    }
    const saved = Number(video.video_start);
    if (Number.isFinite(saved) && saved >= 0) {
      try { front.currentTime = saved; } catch (error) { /* seek when the clip can */ }
      front.dataset.clipStart = String(saved);
    }
    let audioEl = null;
    if (audio && audio.stream_url) {
      if (audioElReady && audioElReady !== music) promoteAudio(audio, false, true);
      else {
        audioId = audio.id;
        shownAudio = audio;
        music.dataset.id = String(audio.id);
        playedAudioAhead = true;
        leftAudioId = String(audio.id);
        music.pause();
      }
      audioEl = music;
    } else if (audio && (audio.playback === "spotify" || audio.playback === "spotify-playlist")) {
      leftAudioId = String(audioId || "");
      applyAudio(audio, true);
      playedAudioAhead = true;
      line(musicLine, "Music", audio);
    }
    playVibeTogether(front, audioEl);
    vibeStartedSeq = (Number(args.seq) || 0) + 1;
    sendQuiet(action || "next-video", video);
    return true;
  }

  function goNextVibe() {
    if (pending || vibeWait) return;
    const video = args.upcomingVideo;
    const audio = args.upcomingAudio;
    if (!video || !video.id) {
      send("next-video", "click");
      return;
    }
    const tryStart = function () {
      if (!vibeVideoReady(video) || !vibeAudioReady(audio)) return false;
      if (vibeWait) {
        clearInterval(vibeWait);
        vibeWait = 0;
      }
      statusLine.textContent = "";
      return beginBufferedVibe(video, audio);
    };
    if (tryStart()) return;
    statusLine.textContent = "Buffering the next vibe…";
    primeVideo(null);
    primeAudio(null);
    vibeWait = setInterval(function () {
      if (tryStart()) return;
    }, 120);
    setTimeout(function () {
      if (!vibeWait) return;
      if (vibeVideoReady(video) && vibeAudioReady(audio) && beginBufferedVibe(video, audio)) {
        clearInterval(vibeWait);
        vibeWait = 0;
        statusLine.textContent = "";
        return;
      }
      statusLine.textContent = "Still buffering the next vibe…";
    }, 10000);
    setTimeout(function () {
      if (!vibeWait) return;
      clearInterval(vibeWait);
      vibeWait = 0;
      if (vibeVideoReady(video) && vibeAudioReady(audio) && beginBufferedVibe(video, audio)) {
        statusLine.textContent = "";
        return;
      }
      send("next-video", "click");
    }, 16000);
  }

  function goNextVideo(reason) {
    if (reason === "click") {
      held = false;
      thaw();
    }
    if ((args.pictureMode || "") === "generated" && !args.vibePlay) {
      send("next-video", reason);
      return;
    }
    const upcoming = videoQueue[0] || args.upcomingVideo;
    const slot = elementHoldingVideo(upcoming);
    if (upcoming && slot) {
      promoteVideo(upcoming, false, slot);
      videoQueue.shift();
      primeVideo(null);
      sendQuiet("refill-video", upcoming);
      return;
    }
    send("next-video", reason);
  }

  function goNewPair() {
    if (pending) return;
    held = false;
    thaw();
    stageFails = 0;
    const mode = args.soundtrack || "free";
    const video = args.upcomingVideo;
    const audio = args.upcomingAudio;
    const primed = bufferedVideo(video);
    const ready = primed && back.readyState >= 2 && !back.error && back.videoWidth > 0;
    let haveAudio = false;
    if (mode !== "playlist" && mode !== "none" && mode !== "movie" && audio) {
      const audioReady = Boolean(
        audio.stream_url && musicNext.getAttribute("src")
        && String(musicNext.dataset.id) === String(audio.id)
        && musicNext.readyState >= 2 && !musicNext.error
      );
      if (audioReady) {
        promoteAudio(audio, false);
        haveAudio = true;
      } else if (audio.spotify_id) {
        leftAudioId = String(audioId || "");
        applyAudio(audio, true);
        playedAudioAhead = true;
        line(musicLine, "Music", audio);
        haveAudio = true;
      }
    }
    if (ready) promoteVideo(video, false);
    else if (primed) stagingId = String(video.id);
    const haveVideo = ready || primed;
    const quiet = haveVideo || haveAudio || mode === "playlist" || mode === "none" || mode === "movie";
    const payload = {
      video: haveVideo ? video : null,
      audio: haveAudio ? audio : null,
    };
    if (quiet && (haveVideo || (args.pictureMode || "") === "generated")) {
      sendQuiet("new-pair", payload);
      return;
    }
    if (quiet && haveAudio && front.getAttribute("src")) {
      sendQuiet("new-pair", payload);
      return;
    }
    send("new-pair", "click");
  }

  function goNextAudio(reason) {
    const mode = args.soundtrack || "free";
    if (reason === "click") {
      held = false;
      thaw();
    }
    if (mode === "playlist" || mode === "none" || mode === "movie") {
      send("next-audio", reason);
      return;
    }
    const upcoming = audioQueue[0] || args.upcomingAudio;
    if (upcoming && upcoming.stream_url && elementHoldingAudio(upcoming)) {
      promoteAudio(upcoming, false);
      audioQueue.shift();
      primeAudio(null);
      sendQuiet("refill-audio", upcoming);
      return;
    }
    if (upcoming && upcoming.spotify_id) {
      leftAudioId = String(audioId || "");
      applyAudio(upcoming, true);
      playedAudioAhead = true;
      line(musicLine, "Music", upcoming);
      sendQuiet("refill-audio", upcoming);
      return;
    }
    send("next-audio", reason);
  }

  function tripSpeed() {
    return args.tripSpeed == null ? 0.4 : Number(args.tripSpeed);
  }

  function spotifyCommand(command) {
    if (!spotifyOn || !spotify.contentWindow) return;
    try { spotify.contentWindow.postMessage({ command: command }, "*"); } catch (error) { return; }
  }

  function freeze() {
    if (window.Visuals) {
      const position = ((music.currentTime || front.currentTime || 0) * 1000);
      Visuals.notePlayback({ position: position, paused: true, spotify: spotifyOn });
      Visuals.setFrozen(true);
    }
    if (window.Trip) Trip.setSpeed(0);
    if (window.Sensory) Sensory.setFrozen(true);
    if (window.Generated) Generated.stop();
    if (pausedLabel) pausedLabel.hidden = false;
  }

  function sensoryLevelNow() {
    return Math.max(1, Math.min(6, Math.round(Number(args.sensoryLevel == null ? 1 : args.sensoryLevel) || 1)));
  }

  function sensoryBlocksFx() {
    // Last level (closed-eye flicker) keeps a dedicated look; earlier levels allow Winamp + trip.
    return sensoryLevelNow() >= 6;
  }

  function sensoryHidesPicture() {
    return sensoryLevelNow() >= 2 && !args.sensoryShowVideo;
  }

  function thaw() {
    if (pausedLabel) pausedLabel.hidden = true;
    if (window.Visuals) Visuals.setFrozen(false);
    if (window.Trip) Trip.setSpeed(held || sensoryBlocksFx() ? 0 : tripSpeed());
    if (window.Sensory) Sensory.setFrozen(false);
    if ((args.pictureMode || "") === "generated" && window.Generated && !sensoryHidesPicture()) {
      Generated.attach();
      Generated.start();
    }
  }

  function pauseAll() {
    held = true;
    front.pause();
    back.pause();
    music.pause();
    musicNext.pause();
    spotifyCommand("pause");
    freeze();
  }

  function resumeAll() {
    held = false;
    thaw();
    startPlayback();
    spotifyCommand("play");
  }

  function startPlayback() {
    if (window.Visuals) {
      Visuals.wake();
      Visuals.setFrozen(false);
    }
    if (window.Sensory) {
      Sensory.wake();
      Sensory.setFrozen(false);
    }
    if (front.style.visibility !== "hidden") playEl(front);
    if (!spotifyOn) playEl(music);
    if ((args.pictureMode || "") === "generated" && window.Generated) {
      Generated.attach();
      Generated.start();
    }
  }

  function render(next) {
    const previous = args;
    args = next || {};
    if (Number(args.seq) !== lastSeq) {
      lastSeq = Number(args.seq) || 0;
      pending = false;
      pendingNote = "";
      clearTimeout(pendingTimer);
      loading.hidden = true;
    }
    const sensoryLevel = Math.max(1, Math.min(6, Math.round(Number(args.sensoryLevel == null ? 1 : args.sensoryLevel) || 1)));
    const blockFx = sensoryLevel >= 6;
    const showVideo = Boolean(args.sensoryShowVideo);
    applyPictureOpacity();
    if (window.Visuals) {
      Visuals.setMode(blockFx ? "off" : (args.visual || "off"));
      Visuals.setAmount(args.visualAmount == null ? 0.4 : args.visualAmount);
    }
    if (window.Trip) {
      Trip.setMode(blockFx ? "off" : (args.trip || "off"));
      Trip.setSpeed(held || blockFx ? 0 : tripSpeed());
      if (typeof Trip.setColorizeBw === "function") {
        Trip.setColorizeBw(args.tripColorizeBw !== false);
      }
    }
    if (window.Sensory) {
      Sensory.setShowVideo(showVideo);
      Sensory.setLevel(sensoryLevel);
      Sensory.setFrozen(held);
    }
    if (args.riskAccepted) riskOk = true;
    paintRisk();
    applyVolumes();
    applyVideo(args.video || null);
    applyAudio(args.audio || null);
    if (args.vibePlay && Number(args.seq) !== Number(previous.seq)) syncVibePair(args.video || null, args.audio || null);
    syncQueues();
    if (stagingId) primeVideo(args.video || null);
    else primeVideo(null);
    primeAudio(null);
    const pictureItem = playingPicture() || args.video;
    let musicItem = playingSong() || args.audio;
    if ((args.soundtrack || "") === "movie") {
      musicItem = { title: "The picture's own audio", source_label: "Movie audio" };
    }
    line(pictureLine, "Picture", pictureItem);
    line(musicLine, "Music", musicItem);
    paintPick("sensory-pick", args.sensoryMenu || {});
    paintPick("music-pick", args.musicMenu || {});
    paintVolume();
    applyPictureOpacity();
    statusLine.textContent = pending ? pendingNote : (vibeWait ? "Buffering the next vibe…" : (args.error || ""));
    if (unlocked && (pictureReady() || soundReady())) veil.hidden = true;
    const showing = Boolean(front.getAttribute("src") && !front.error);
    if (unlocked && !pictureReady() && !showing) loading.hidden = false;
    else if (!pending && (pictureReady() || showing)) loading.hidden = true;
    paintPoster();
    paintFullscreen();
    paintVibeButtons();
  }

  function startFrom(row, id) {
    if (!row || String(row.id) !== id) return undefined;
    const start = Number(row.video_start);
    return Number.isFinite(start) && start >= 0 ? start : null;
  }

  function savedVideoStart(el) {
    const id = String((el && el.dataset.id) || "");
    if (!id) return null;
    const rows = el === front
      ? [shownVideo, args.video, args.upcomingVideo, args.upcomingVideo2]
      : [args.upcomingVideo, args.upcomingVideo2, args.video];
    for (let i = 0; i < rows.length; i += 1) {
      const start = startFrom(rows[i], id);
      if (start !== undefined) return start;
    }
    return null;
  }

  function armVideo(el) {
    el.addEventListener("loadedmetadata", function () {
      if (el.videoWidth === 0) {
        const id = String(el.dataset.id || (el === front ? videoId : ""));
        if (!id || id.indexOf("generated") === 0 || el.dataset.blank === id) return;
        el.dataset.blank = id;
        if (el === back) {
          if (stagingId && String(el.dataset.id) === stagingId) failStaged(id);
          else {
            Streamlit.setComponentValue({
              action: "drop-video",
              reason: "error",
              item: { id: id },
              tick: Date.now(),
            });
          }
          return;
        }
        if (el !== front) return;
        paintPoster();
        Streamlit.setComponentValue({
          action: "drop-video",
          reason: "error",
          item: { id: id },
          tick: Date.now(),
        });
        return;
      }
      const clip = Number(args.clip) || 0;
      const dur = el.duration;
      let end = Infinity;
      let start = 0;
      const saved = savedVideoStart(el);
      if (saved !== null && isFinite(dur) && dur > 0) {
        start = Math.max(0, Math.min(saved, Math.max(0, dur - 0.25)));
        end = clip > 0 ? Math.min(dur, start + clip) : dur;
        try { el.currentTime = start; } catch (error) { /* seek when the clip can */ }
      } else if (clip > 0 && isFinite(dur) && dur > clip + 12) {
        start = 5 + Math.random() * Math.max(0, dur - clip - 10);
        end = start + clip;
        try { el.currentTime = start; } catch (error) { end = start + clip; }
      }
      el.dataset.clipStart = String(start);
      el.dataset.clipEnd = String(end);
      if (el === front) paintPoster();
    });
    el.addEventListener("timeupdate", function () {
      if (el !== front) return;
      const end = Number(el.dataset.clipEnd);
      if (!isFinite(end)) return;
      if (el.currentTime < end - 0.25) return;
      el.dataset.clipEnd = "Infinity";
      if (args.vibePlay && !held) goNextVibe();
      else if (args.autoVideo && !held) goNextVideo("ended");
      else el.pause();
    });
    el.addEventListener("loadeddata", function () {
      if (el === front) paintPoster();
    });
    el.addEventListener("playing", function () {
      if (el === front) paintPoster();
    });
    el.addEventListener("canplay", function () {
      if (el === back && stagingId && String(el.dataset.id) === stagingId && !el.error && el.videoWidth > 0) {
        const item = args.video;
        if (item && String(item.id) === stagingId) {
          stagingId = "";
          stageFails = 0;
          promoteVideo(item, true);
        }
      }
      paintPoster();
      if (!unlocked || held || vibeSync || el !== front || !front.paused) return;
      playEl(front);
    });
    el.addEventListener("waiting", function () {
      if (el === front) paintPoster();
    });
    el.addEventListener("emptied", function () {
      if (el === front) paintPoster();
    });
    el.addEventListener("ended", function () {
      if (el !== front) return;
      if (args.vibePlay && !held) goNextVibe();
      else if (args.autoVideo && !held) goNextVideo("ended");
    });
    el.addEventListener("error", function () {
      const token = el._hipnoToken || 0;
      const wasFront = el === front;
      queueMicrotask(function () {
        if ((el._hipnoToken || 0) !== token) return;
        if (wasFront) paintPoster();
        if (!wasFront) {
          if (!el.getAttribute("src")) return;
          if (stagingId && String(el.dataset.id) === stagingId) {
            const bad = String(el.dataset.id);
            release(el);
            failStaged(bad);
            return;
          }
          release(el);
          return;
        }
        if (!el.getAttribute("src")) return;
        if (!videoId || String(videoId).indexOf("generated") === 0) return;
        if (stageFails > 4) return;
        if (args.vibePlay) goNextVibe();
        else goNextVideo("error");
      });
    });
  }

  function armMusic(el) {
    el.addEventListener("ended", function () {
      if (el !== music) return;
      if (args.vibePlay) return;
      if (args.autoAudio && (args.soundtrack || "free") === "free") goNextAudio("ended");
    });
    el.addEventListener("error", function () {
      const token = el._hipnoToken || 0;
      const wasMusic = el === music;
      queueMicrotask(function () {
        if ((el._hipnoToken || 0) !== token) return;
        if (!wasMusic) {
          if (!el.getAttribute("src")) return;
          release(el);
          return;
        }
        if (!el.getAttribute("src")) return;
        if (!audioId || spotifyOn) return;
        if (args.vibePlay) return;
        goNextAudio("error");
      });
    });
    el.addEventListener("canplay", function () {
      if (!unlocked || held || vibeSync || el !== music || !music.paused || spotifyOn) return;
      playEl(music);
    });
    el.addEventListener("playing", function () {
      if (el === music && window.Visuals) Visuals.tap(el);
    });
  }

  armVideo(front);
  armVideo(back);
  armVideo(later);
  armMusic(music);
  armMusic(musicNext);
  armMusic(musicLater);

  document.getElementById("start").addEventListener("click", function () {
    if (!riskOk) return;
    unlocked = true;
    held = false;
    veil.hidden = true;
    thaw();
    startPlayback();
    gestureUnlock(back);
    gestureUnlock(later);
    gestureUnlock(musicNext);
    gestureUnlock(musicLater);
    if (!args.started) sendQuiet("arm");
  });

  if (riskYes) {
    riskYes.addEventListener("click", function () {
      riskOk = true;
      paintRisk();
      Streamlit.setComponentValue({
        action: "risk-accept",
        reason: "click",
        tick: Date.now(),
      });
    });
  }
  if (riskNo) {
    riskNo.addEventListener("click", function () {
      Streamlit.setComponentValue({
        action: "risk-decline",
        reason: "click",
        tick: Date.now(),
      });
      closeApp();
    });
  }

  document.getElementById("remove-vibe").addEventListener("click", function () {
    removeCurrentVibe();
  });
  document.getElementById("save-vibe").addEventListener("click", function () {
    Streamlit.setComponentValue({
      action: "save-vibe",
      reason: "click",
      video: playingPicture(),
      audio: playingSong(),
      videoStart: Number(front.dataset.clipStart || front.currentTime || 0),
      videoEnd: front.dataset.clipEnd || "",
      tick: Date.now(),
    });
  });
  function paintVibeButtons() {
    const playing = Boolean(args.vibePlay);
    document.getElementById("next-picture").textContent = playing ? "Next vibe" : "Next picture";
    document.getElementById("next-song").textContent = playing ? "Previous vibe" : "Next song";
    document.getElementById("new-pair").textContent = playing ? "Stop Vibe" : "New pair";
    document.getElementById("save-vibe").hidden = playing;
    document.getElementById("remove-vibe").hidden = !playing;
    if (playing) {
      const musicPick = document.getElementById("music-pick");
      musicPick.hidden = true;
      closePick(musicPick);
    }
  }

  function vibePairMatches(video, audio) {
    const pictureId = String((video && video.id) || "");
    const songId = String((audio && audio.id) || "");
    if (!pictureId || String(front.dataset.id || "") !== pictureId || !front.getAttribute("src")) return false;
    if (songId && String(music.dataset.id || audioId || "") !== songId) return false;
    const start = Number(video && video.video_start);
    if (Number.isFinite(start) && start >= 0 && Math.abs((front.currentTime || 0) - start) > 0.6) return false;
    return true;
  }

  function syncVibePair(video, audio) {
    const seq = Number(args.seq) || 0;
    if (vibeStartedSeq === seq && vibePairMatches(video, audio)) return;
    vibeStartedSeq = seq;
    vibeSync = true;
    if (video && video.stream_url) {
      const pictureId = String(video.id || "");
      if (String(front.dataset.id || "") !== pictureId || !front.getAttribute("src")) {
        const slot = elementHoldingVideo(video);
        if (slot && slot.readyState >= 2) promoteVideo(video, true, slot, true);
        else loadFront(video);
      } else {
        videoId = video.id;
        shownVideo = video;
      }
      const saved = Number(video.video_start);
      if (Number.isFinite(saved) && saved >= 0) {
        try { front.currentTime = saved; } catch (error) { /* seek when the clip can */ }
        front.dataset.clipStart = String(saved);
      }
    }
    if (audio && audio.stream_url) {
      const slot = elementHoldingAudio(audio);
      if (slot) {
        if (slot === musicLater) {
          const swap = musicNext;
          musicNext = musicLater;
          musicLater = swap;
        }
        promoteAudio(audio, true, true);
      } else {
        applyAudio(audio, true);
      }
      try { music.currentTime = 0; } catch (error) { /* start the song with the vibe */ }
    } else if (!audio || !audio.id) {
      applyAudio(null, true);
    }
    playVibeTogether(front, audio && audio.stream_url ? music : null);
  }

  function playingPicture() {
    const id = String((front && front.dataset.id) || videoId || "");
    const rows = [shownVideo, args.video, args.upcomingVideo, args.upcomingVideo2];
    for (let i = 0; i < rows.length; i += 1) {
      if (rows[i] && String(rows[i].id) === id) return rows[i];
    }
    return shownVideo || args.video || null;
  }

  function playingSong() {
    const id = String((music && music.dataset.id) || audioId || "");
    const rows = [shownAudio, args.audio, args.upcomingAudio, args.upcomingAudio2];
    for (let i = 0; i < rows.length; i += 1) {
      if (rows[i] && String(rows[i].id) === id) return rows[i];
    }
    return shownAudio || args.audio || null;
  }

  function removeCurrentVibe() {
    if (!args.vibePlay || pending || vibeWait) return;
    Streamlit.setComponentValue({
      action: "remove-vibe",
      reason: "click",
      video: playingPicture(),
      audio: playingSong(),
      tick: Date.now(),
    });
  }

  document.getElementById("next-picture").addEventListener("click", function () {
    if (args.vibePlay) {
      goNextVibe();
      return;
    }
    goNextVideo("click");
  });
  document.getElementById("next-song").addEventListener("click", function () {
    if (args.vibePlay) {
      send("previous-vibe", "click");
      return;
    }
    goNextAudio("click");
  });
  function failStaged(id) {
    stagingId = "";
    stageFails += 1;
    pending = false;
    loading.hidden = true;
    if (id) failedVideo[String(id)] = true;
    if (back.getAttribute("src") && (String(back.dataset.id) === String(id) || back.dataset.blank === String(id))) {
      release(back);
    }
    if (!id || stageFails > 4) {
      statusLine.textContent = "Couldn't open the next picture.";
      return;
    }
    Streamlit.setComponentValue({
      action: "drop-video",
      reason: "error",
      item: { id: id },
      tick: Date.now(),
    });
  }

  document.getElementById("new-pair").addEventListener("click", function () {
    if (args.vibePlay) {
      send("stop-vibe", "click");
      return;
    }
    goNewPair();
  });
  let chromeTimer = 0;
  let peekTimer = 0;
  let chromeQuietUntil = 0;
  let lastTouchAt = 0;

  function fullscreenOn() {
    return Boolean(document.fullscreenElement || document.webkitFullscreenElement);
  }

  function hideChrome() {
    if (!fullscreenOn()) return;
    const bar = document.getElementById("nowbar");
    if (bar && bar.matches(":hover")) {
      chromeTimer = setTimeout(hideChrome, 3000);
      return;
    }
    document.documentElement.classList.remove("chrome");
    document.documentElement.classList.remove("chrome-peek");
    closeMusicMenus();
  }

  function revealChrome(fromTouch) {
    if (!fullscreenOn()) return;
    if (performance.now() < chromeQuietUntil) return;
    document.documentElement.classList.add("chrome");
    document.documentElement.classList.toggle("chrome-peek", Boolean(fromTouch));
    clearTimeout(chromeTimer);
    clearTimeout(peekTimer);
    if (fromTouch) {
      peekTimer = setTimeout(function () {
        document.documentElement.classList.remove("chrome-peek");
      }, 450);
    }
    chromeTimer = setTimeout(hideChrome, 3000);
  }

  function paintFullscreen() {
    const button = document.getElementById("go-full");
    const on = fullscreenOn();
    if (button) button.textContent = on ? "Exit full screen" : "Full screen";
    document.documentElement.classList.toggle("fs", on);
    if (!on) {
      document.documentElement.classList.remove("chrome");
      document.documentElement.classList.remove("chrome-peek");
      clearTimeout(chromeTimer);
      clearTimeout(peekTimer);
      return;
    }
    chromeQuietUntil = performance.now() + 600;
    document.documentElement.classList.remove("chrome");
    document.documentElement.classList.remove("chrome-peek");
  }

  document.getElementById("go-full").addEventListener("click", function () {
    const stage = document.getElementById("stage");
    if (document.fullscreenElement || document.webkitFullscreenElement) {
      if (document.exitFullscreen) document.exitFullscreen();
      else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
    } else if (stage.requestFullscreen) {
      stage.requestFullscreen();
    } else if (stage.webkitRequestFullscreen) {
      stage.webkitRequestFullscreen();
    }
    paintFullscreen();
  });
  document.addEventListener("fullscreenchange", paintFullscreen);
  document.addEventListener("webkitfullscreenchange", paintFullscreen);
  document.addEventListener("mousemove", function () {
    if (performance.now() - lastTouchAt < 800) return;
    revealChrome(false);
  });
  document.addEventListener("touchstart", function (event) {
    lastTouchAt = performance.now();
    const onBar = event.target && event.target.closest && event.target.closest("#nowbar");
    revealChrome(!onBar);
  }, { passive: true });
  document.addEventListener("touchmove", function () {
    lastTouchAt = performance.now();
    revealChrome(true);
  }, { passive: true });

  function closePick(pick) {
    if (!pick) return;
    const menu = pick.querySelector(".music-pick-menu");
    const button = pick.querySelector(".music-pick-button");
    if (!menu || !button) return;
    menu.hidden = true;
    button.setAttribute("aria-expanded", "false");
  }

  function closeMusicMenus(except) {
    Array.prototype.forEach.call(document.querySelectorAll(".music-pick"), function (pick) {
      if (pick !== except) closePick(pick);
    });
  }

  function paintPick(rootId, spec) {
    const pick = document.getElementById(rootId);
    if (!pick) return;
    const menu = pick.querySelector(".music-pick-menu");
    const label = pick.querySelector(".music-pick-label");
    const value = pick.querySelector(".music-pick-value");
    const button = pick.querySelector(".music-pick-button");
    const options = Array.isArray(spec.options) ? spec.options : [];
    if (!menu || !button) return;
    if (!spec.kind || !options.length) {
      pick.hidden = true;
      closePick(pick);
      return;
    }
    pick.hidden = false;
    const title = spec.label || "Music";
    label.textContent = title;
    button.title = title;
    const current = options.find(function (row) { return row.id === spec.value; }) || options[0];
    value.textContent = current ? current.label : title;
    const signature = spec.kind + "|" + options.map(function (row) { return row.id; }).join("|");
    if (menu.dataset.signature === signature) {
      Array.prototype.forEach.call(menu.children, function (node) {
        node.setAttribute("aria-selected", node.getAttribute("data-id") === spec.value ? "true" : "false");
      });
      return;
    }
    menu.replaceChildren();
    options.forEach(function (row) {
      const choice = document.createElement("button");
      choice.type = "button";
      choice.setAttribute("role", "option");
      choice.setAttribute("data-id", row.id);
      choice.setAttribute("aria-selected", row.id === spec.value ? "true" : "false");
      choice.textContent = row.label;
      menu.appendChild(choice);
    });
    menu.dataset.signature = signature;
  }

  document.querySelector("#nowbar .actions").addEventListener("click", function (event) {
    const opener = event.target.closest(".music-pick-button");
    if (opener) {
      const pick = opener.closest(".music-pick");
      const menu = pick.querySelector(".music-pick-menu");
      const willOpen = menu.hidden;
      closeMusicMenus(willOpen ? pick : null);
      menu.hidden = !willOpen;
      opener.setAttribute("aria-expanded", willOpen ? "true" : "false");
      return;
    }
    const choice = event.target.closest(".music-pick-menu [data-id]");
    if (!choice) return;
    const pick = choice.closest(".music-pick");
    const sensoryPick = pick && pick.id === "sensory-pick";
    const spec = sensoryPick ? (args.sensoryMenu || {}) : (args.musicMenu || {});
    const picked = choice.getAttribute("data-id") || "";
    closePick(pick);
    if (!picked || !spec.kind || spec.kind === "locked" || picked === String(spec.value)) return;
    const shown = pick.querySelector(".music-pick-value");
    if (shown) shown.textContent = choice.textContent;
    if (sensoryPick) {
      Streamlit.setComponentValue({
        action: "sensory-menu",
        reason: "click",
        value: Number(picked),
        tick: Date.now(),
      });
      return;
    }
    Streamlit.setComponentValue({
      action: "music-menu",
      reason: "click",
      kind: spec.kind,
      value: picked,
      tick: Date.now(),
    });
  });

  if (pictureFadeInput) {
    pictureFadeInput.addEventListener("input", function () {
      localPictureOpacity = Math.max(0, Math.min(1, Number(pictureFadeInput.value) / 100));
      if (pictureFadeValue) pictureFadeValue.textContent = String(Math.round(localPictureOpacity * 100));
      applyPictureOpacity();
    });
    pictureFadeInput.addEventListener("change", function () {
      if (localPictureOpacity === null) return;
      Streamlit.setComponentValue({
        action: "picture-opacity",
        reason: "click",
        value: localPictureOpacity,
        tick: Date.now(),
      });
    });
  }

  volumeInput.addEventListener("input", function () {
    localVolume = Math.max(0, Math.min(1, Number(volumeInput.value) / 100));
    volumeValue.textContent = String(Math.round(localVolume * 100));
    applyVolumes();
  });
  volumeInput.addEventListener("change", function () {
    if (localVolume === null) return;
    Streamlit.setComponentValue({
      action: "music-volume",
      reason: "click",
      value: localVolume,
      tick: Date.now(),
    });
  });

  document.getElementById("stage").addEventListener("click", function (event) {
    if (!event.target.closest(".music-pick")) closeMusicMenus();
    if (event.target.closest("#nowbar, #veil, button, a, input, select, label")) return;
    if (!unlocked) return;
    if (held) resumeAll();
    else pauseAll();
  });

  window.addEventListener("keydown", function (event) {
    const tag = event.target && event.target.tagName;
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    if (event.target.closest && event.target.closest(".music-pick")) return;
    if (event.code === "Space") {
      event.preventDefault();
      if (!unlocked) return;
      if (held) resumeAll();
      else pauseAll();
    } else if (event.key === "ArrowRight") goNextVideo("click");
    else if (event.key === "ArrowDown") goNextAudio("click");
    else if (event.key === "r" || event.key === "R") goNewPair();
    else if (event.key === "f" || event.key === "F") document.getElementById("go-full").click();
  });

  function pump() {
    const mode = args.soundtrack || "free";
    if (!held && args.autoAudio && mode === "free" && music.getAttribute("src") && music.ended) {
      goNextAudio("ended");
    }
    if ((poster && !poster.hidden) || front.classList.contains("nofeed")) paintPoster();
    if (window.Visuals && !held) {
      if (music.getAttribute("src") && !music.paused && !music.ended) {
        Visuals.notePlayback({ position: music.currentTime * 1000, paused: false, spotify: false });
      } else if (args.soundtrack === "movie" && front.getAttribute("src") && !front.paused && !front.ended) {
        Visuals.notePlayback({ position: front.currentTime * 1000, paused: false, spotify: false });
      } else if (spotifyOn) {
        Visuals.notePlayback({ position: performance.now() - spotifyAnchor, paused: false, spotify: true });
      } else if (front.getAttribute("src") && !front.paused && !front.ended) {
        Visuals.notePlayback({ position: performance.now(), paused: false, spotify: false });
      }
    }
    requestAnimationFrame(pump);
  }

  if (window.Visuals) {
    Visuals.attach(music);
    Visuals.start();
  }
  pump();

  Streamlit.events.addEventListener(Streamlit.RENDER_EVENT, function (event) {
    render(event.detail.args);
    Streamlit.setFrameHeight(920);
  });
  Streamlit.setComponentReady();
  Streamlit.setFrameHeight(920);
})();
