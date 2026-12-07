/* Streamlit player. The catalog picks a picture and a song in Python.
   This frame plays them and keeps the overlay running across reruns. */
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

  const picture = document.getElementById("picture");
  const music = document.createElement("audio");
  music.id = "music";
  music.preload = "auto";
  document.body.appendChild(music);
  const spotify = document.getElementById("spotify");
  const veil = document.getElementById("veil");
  const loading = document.getElementById("loading");
  const tap = document.getElementById("tap");
  const generated = document.getElementById("generated");
  const pictureLine = document.getElementById("picture-line");
  const musicLine = document.getElementById("music-line");
  const statusLine = document.getElementById("status-line");

  let args = {};
  let unlocked = false;
  let videoId = "";
  let audioId = "";
  let clipEnd = Infinity;
  let pending = false;
  let lastSeq = -1;
  let spotifyOn = false;
  let spotifyAnchor = performance.now();

  function send(action, reason) {
    if (pending) return;
    pending = true;
    loading.hidden = false;
    Streamlit.setComponentValue({
      action: action,
      reason: reason || "click",
      tick: Date.now(),
    });
  }

  function showTap() {
    tap.hidden = false;
  }

  function playEl(el) {
    if (!el || !el.src) return;
    const attempt = el.play();
    if (attempt && typeof attempt.catch === "function") {
      attempt.catch(function () { showTap(); });
    }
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

  function applyVideo(video) {
    const useGenerated = (args.pictureMode || "") === "generated" || (video && video.playback === "generated");
    generated.hidden = !useGenerated;
    picture.style.visibility = useGenerated ? "hidden" : "visible";
    if (useGenerated) {
      if (videoId !== (video && video.id)) {
        videoId = (video && video.id) || "generated";
        picture.removeAttribute("src");
        picture.load();
        if (window.Generated) {
          Generated.attach();
          Generated.reseed();
          Generated.start();
        }
      } else if (window.Generated) {
        Generated.start();
      }
      return;
    }
    if (window.Generated) Generated.stop();
    if (!video || !video.stream_url || video.id === videoId) return;
    videoId = video.id;
    clipEnd = Infinity;
    picture.src = video.stream_url;
    if (unlocked) playEl(picture);
  }

  function applyAudio(audio) {
    const embed = audio && (audio.playback === "spotify" || audio.playback === "spotify-playlist") && audio.spotify_id;
    if (embed) {
      music.pause();
      const kind = audio.playback === "spotify-playlist" ? "playlist" : "track";
      const src = "https://open.spotify.com/embed/" + kind + "/" + encodeURIComponent(audio.spotify_id) + "?utm_source=generator&theme=0";
      if (audio.id !== audioId) {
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
        music.removeAttribute("src");
        audioId = "";
      }
      return;
    }
    if (audio.id === audioId) return;
    audioId = audio.id;
    music.src = audio.stream_url;
    if (unlocked) playEl(music);
  }

  function applyVolumes() {
    const hearMovie = args.soundtrack === "movie";
    const pictureVolume = hearMovie ? 1 : Number(args.pictureVolume);
    const level = Number.isFinite(pictureVolume) ? Math.max(0, Math.min(1, pictureVolume)) : 0;
    picture.volume = level;
    picture.muted = level <= 0.001;
    const musicVolume = Number(args.musicVolume);
    music.volume = Number.isFinite(musicVolume) ? Math.max(0, Math.min(1, musicVolume)) : 0.85;
  }

  function startPlayback() {
    if (window.Visuals) Visuals.wake();
    if (picture.style.visibility !== "hidden") playEl(picture);
    if (!spotifyOn) playEl(music);
    if ((args.pictureMode || "") === "generated" && window.Generated) {
      Generated.attach();
      Generated.start();
    }
  }

  function render(next) {
    args = next || {};
    if (Number(args.seq) !== lastSeq) {
      lastSeq = Number(args.seq) || 0;
      pending = false;
      loading.hidden = true;
    }
    if (window.Visuals) {
      Visuals.setMode(args.visual || "off");
      Visuals.setAmount(args.visualAmount == null ? 0.4 : args.visualAmount);
    }
    if (window.Trip) {
      Trip.setMode(args.trip || "off");
      Trip.setSpeed(args.tripSpeed == null ? 0.4 : args.tripSpeed);
    }
    applyVolumes();
    applyVideo(args.video || null);
    applyAudio(args.audio || null);
    line(pictureLine, "Picture", args.video);
    line(musicLine, "Music", args.soundtrack === "movie" ? { title: "The picture's own audio", source_label: "Movie audio" } : args.audio);
    statusLine.textContent = pending ? "" : (args.error || "");
    if (unlocked && (pictureReady() || soundReady())) veil.hidden = true;
  }

  picture.addEventListener("loadedmetadata", function () {
    const clip = Number(args.clip) || 0;
    const dur = picture.duration;
    if (clip > 0 && isFinite(dur) && dur > clip + 12) {
      const start = 5 + Math.random() * Math.max(0, dur - clip - 10);
      clipEnd = start + clip;
      try { picture.currentTime = start; } catch (error) { clipEnd = start + clip; }
    } else {
      clipEnd = Infinity;
    }
  });

  picture.addEventListener("timeupdate", function () {
    if (picture.currentTime < clipEnd - 0.25) return;
    clipEnd = Infinity;
    if (args.autoVideo) send("next-video", "ended");
    else picture.pause();
  });

  picture.addEventListener("ended", function () {
    if (args.autoVideo) send("next-video", "ended");
  });

  picture.addEventListener("error", function () {
    if (!videoId || videoId.indexOf("generated") === 0) return;
    send("next-video", "error");
  });

  music.addEventListener("ended", function () {
    if (args.autoAudio && (args.soundtrack || "free") === "free") send("next-audio", "ended");
  });

  music.addEventListener("error", function () {
    if (!audioId || spotifyOn) return;
    send("next-audio", "error");
  });

  document.getElementById("start").addEventListener("click", function () {
    unlocked = true;
    veil.hidden = true;
    tap.hidden = true;
    if (!pictureReady() || !soundReady()) send("start", "click");
    startPlayback();
  });

  document.getElementById("tap-play").addEventListener("click", function () {
    unlocked = true;
    tap.hidden = true;
    startPlayback();
  });

  document.getElementById("keep").addEventListener("click", function () {
    clipEnd = Infinity;
  });
  document.getElementById("next-picture").addEventListener("click", function () { send("next-video", "click"); });
  document.getElementById("next-song").addEventListener("click", function () { send("next-audio", "click"); });
  document.getElementById("new-pair").addEventListener("click", function () { send("new-pair", "click"); });
  document.getElementById("go-full").addEventListener("click", function () {
    const stage = document.getElementById("stage");
    if (document.fullscreenElement) document.exitFullscreen();
    else stage.requestFullscreen();
  });

  window.addEventListener("keydown", function (event) {
    const tag = event.target && event.target.tagName;
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    if (event.code === "Space") {
      event.preventDefault();
      if (picture.paused && music.paused) startPlayback();
      else { picture.pause(); music.pause(); }
    } else if (event.key === "ArrowRight") send("next-video", "click");
    else if (event.key === "ArrowDown") send("next-audio", "click");
    else if (event.key === "r" || event.key === "R") send("new-pair", "click");
    else if (event.key === "f" || event.key === "F") document.getElementById("go-full").click();
  });

  function pump() {
    if (window.Visuals) {
      if (!music.paused && !music.ended && music.src) {
        Visuals.notePlayback({ position: music.currentTime * 1000, paused: false, spotify: false });
      } else if (spotifyOn) {
        Visuals.notePlayback({ position: performance.now() - spotifyAnchor, paused: false, spotify: true });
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
