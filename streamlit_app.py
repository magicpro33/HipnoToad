"""HipnoToad — a picture with a separate soundtrack, hosted on Streamlit.

Run locally:  streamlit run streamlit_app.py
"""

from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import streamlit as st
import streamlit.components.v1 as components

import catalog

ROOT = Path(__file__).resolve().parent
PLAYER = components.declare_component("hipnotoad", path=str(ROOT / "component"))
DONATE_URL = "https://aiupscalellc.netlify.app/donate"
TOAD_PATH = ROOT / "assets" / "hipnotoad.jpg"
LOGO_PATH = ROOT / "assets" / "ai-upscale.jpg"

VISUALS = [
    ("off", "Overlay off"),
    ("milk", "Milkdrop"),
    ("spectrum", "Spectrum"),
    ("peaks", "Peak bars"),
    ("mirror", "Center bars"),
    ("fire", "Inferno"),
    ("scope", "Oscilloscope"),
    ("lissajous", "Lissajous"),
    ("tunnel", "Geiss tunnel"),
    ("corona", "★ Supernova"),
    ("spiral", "Helix"),
    ("dots", "Dot plane"),
    ("grid", "Floor grid"),
    ("warp", "Star warp"),
    ("rings", "Orbit rings"),
]
TRIPS = [
    ("off", "Picture clean"),
    ("hue", "Hue drift"),
    ("melt", "Color melt"),
    ("warp", "Liquid warp"),
    ("trip", "★ Psychedelic"),
    ("neon", "Neon"),
    ("invert", "Invert pulse"),
    ("prism", "Prism"),
    ("kaleido", "Kaleidoscope"),
    ("bloom", "Bloom"),
]
SENSORY = [
    (1, "Level 1 — Current vibe"),
    (2, "Level 2 — Fractals"),
    (3, "Level 3 — Phosphenes"),
    (4, "Level 4 — Timewarp"),
    (5, "Level 5 — Pareidolic sound"),
    (6, "Level 6 — Closed-eye flicker"),
]
# Winamp overlay and picture effect restored whenever that sensory level is selected.
SENSORY_PRESETS = {
    1: {"visual": "corona", "trip": "trip", "opacity": 100, "show_video": False},
    2: {"visual": "off", "trip": "prism", "opacity": 50, "show_video": True},
    3: {"visual": "off", "trip": "invert", "opacity": 50, "show_video": True},
    4: {"visual": "off", "trip": "trip", "opacity": 50, "show_video": True},
    5: {"visual": "off", "trip": "trip", "opacity": 50, "show_video": True},
    6: {"visual": "off", "trip": "off", "opacity": 100, "show_video": False},
}
SENSORY_LEVELS_VERSION = 7
# Older builds used 6 levels (soft field / soft pulse). Map them onto the 4-level set.
SENSORY_LEVEL_REMAP = {1: 1, 2: 2, 3: 2, 4: 2, 5: 3, 6: 4}
# After the 4-level set, insert smoke/fractals as level 2 and shift later levels up.
SENSORY_LEVEL_SHIFT = {1: 1, 2: 3, 3: 4, 4: 5}
# Split Fractals and Smoke: keep level 2, insert Smoke as 3, shift later levels up.
SENSORY_LEVEL_SMOKE = {1: 1, 2: 2, 3: 4, 4: 5, 5: 6}
# Insert Timewarp as level 3 and shift every later level up by one.
SENSORY_LEVEL_TIMEWARP = {1: 1, 2: 2, 3: 4, 4: 5, 5: 6, 6: 7}
# Swap Phosphenes and Timewarp so Phosphenes is level 3 and Timewarp is level 4.
SENSORY_LEVEL_SWAP = {1: 1, 2: 2, 3: 4, 4: 3, 5: 5, 6: 6, 7: 7}
# Remove Pattern morph and shift Pareidolic sound and Closed-eye flicker down.
SENSORY_LEVEL_DROP = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 5, 7: 6}
CLIPS = [
    (60, "1 min clips"),
    (180, "3 min clips"),
    (480, "8 min clips"),
    (0, "Whole video"),
]
SOUNDTRACKS = [
    ("free", "Free libraries"),
    ("playlist", "Spotify playlist"),
    ("spotify-random", "Random Spotify songs"),
    ("movie", "Movie audio"),
    ("none", "No audio"),
]


def app_url() -> str:
    ctx = getattr(st, "context", None)
    url = str(getattr(ctx, "url", "") or "") if ctx is not None else ""
    if not url:
        url = os.environ.get("HIPNOTOAD_URL", "")
    return url or "http://localhost:8501/"


def ensure_state() -> None:
    sources = catalog.SOURCES
    generation = int(st.session_state.get("catalog_generation") or 0)
    if (
        "video_sources" not in st.session_state
        or "audio_sources" not in st.session_state
        or generation < catalog.VIDEO_CATALOG
    ):
        # Rebuild from current defaults so sources turned off by default
        # (like NASA) leave existing sessions too. Still selectable in Sources.
        videos = []
        audios = []
        for row in sources:
            if not row.get("default_on"):
                continue
            bucket = videos if row["kind"] == "video" else audios
            if row["id"] not in bucket:
                bucket.append(row["id"])
        st.session_state.video_sources = videos
        st.session_state.audio_sources = audios
        st.session_state.catalog_generation = catalog.VIDEO_CATALOG
    defaults = {
        "genre": "anything",
        "custom": "",
        "picture_mode": "mix",
        "clip": 180,
        "soundtrack": "free",
        "visual": "corona",
        "visual_amount": 100,
        "trip": "trip",
        "trip_speed": 44,
        "trip_colorize_bw": True,
        "sensory_level": 1,
        "sensory_show_video": False,
        "sensory_video_opacity_saved": 100,
        "risk_accepted": False,
        "risk_declined": False,
        "music_volume": 85,
        "picture_volume": 0,
        "auto_video": True,
        "auto_audio": True,
        "video": None,
        "audio": None,
        "next_video": None,
        "next2_video": None,
        "next_audio": None,
        "next2_audio": None,
        "vibe_playing": False,
        "vibe_index": 0,
        "vibe_entries": [],
        "video_error": "",
        "audio_error": "",
        "status": "",
        "recent": [],
        "seq": 0,
        "started": False,
        "handled_tick": 0,
        "error_strikes": 0,
        "playlists": [],
        "oauth_note": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
    try:
        level = int(st.session_state.get("sensory_level") or 1)
    except (TypeError, ValueError):
        level = 1
    # One-time migrate from the old 6-level menu. Do not remap every run —
    # that forced new Levels 3–4 back onto Level 2.
    if not st.session_state.get("sensory_levels_v2"):
        level = SENSORY_LEVEL_REMAP.get(level, 1)
        st.session_state.sensory_levels_v2 = True
    if not st.session_state.get("sensory_levels_v3"):
        level = SENSORY_LEVEL_SHIFT.get(level, 1)
        st.session_state.sensory_levels_v3 = True
    if not st.session_state.get("sensory_levels_v4"):
        level = SENSORY_LEVEL_SMOKE.get(level, 1)
        st.session_state.sensory_levels_v4 = True
    if not st.session_state.get("sensory_levels_v5"):
        level = SENSORY_LEVEL_TIMEWARP.get(level, level if level in dict(SENSORY) else 1)
        st.session_state.sensory_levels_v5 = True
    if not st.session_state.get("sensory_levels_v6"):
        level = SENSORY_LEVEL_SWAP.get(level, level if level in dict(SENSORY) else 1)
        st.session_state.sensory_levels_v6 = True
    if not st.session_state.get("sensory_levels_v7"):
        level = SENSORY_LEVEL_DROP.get(level, level if level in dict(SENSORY) else 1)
        st.session_state.sensory_levels_v7 = True
    if level not in dict(SENSORY):
        level = 1
    st.session_state.sensory_level = level
    if not st.session_state.get("trip_default_v2"):
        # Psychedelic is the default for Levels 1–3 after the sensory menu shrink.
        if st.session_state.get("trip") in (None, "", "off"):
            st.session_state.trip = "trip"
        st.session_state.trip_default_v2 = True
    if not st.session_state.get("visual_default_corona"):
        # Level 1 default Winamp overlay is Supernova.
        if st.session_state.get("visual") in (None, "", "off"):
            st.session_state.visual = "corona"
        st.session_state.visual_default_corona = True
    if st.session_state.get("visual") not in dict(VISUALS):
        # Cube field was removed. A saved selection falls back to Supernova.
        st.session_state.visual = "corona"
    if "accounts_ready" not in st.session_state:
        cfg = catalog.load_config()
        st.session_state.form_pexels = cfg.get("pexels_key") or ""
        st.session_state.form_pixabay = cfg.get("pixabay_key") or ""
        st.session_state.form_jamendo = cfg.get("jamendo_id") or ""
        st.session_state.form_spotify = cfg.get("spotify_client_id") or ""
        st.session_state.form_playlist = cfg.get("spotify_playlist_id") or ""
        st.session_state.accounts_ready = True


def _secret(bag, key: str) -> str:
    try:
        if key not in bag or not bag[key]:
            return ""
        return str(bag[key]).strip()
    except Exception:
        return ""


def apply_secrets() -> None:
    if st.session_state.get("secrets_applied"):
        return
    st.session_state.secrets_applied = True
    try:
        bag = st.secrets
        # Touch the file once. A missing secrets.toml raises here, and the app still runs.
        bag.keys()
    except Exception:
        return
    body = {}
    for key in ("pexels_key", "pixabay_key", "jamendo_id", "spotify_client_id"):
        value = _secret(bag, key)
        if value:
            body[key] = value
    if body:
        try:
            catalog.update_settings(body)
        except catalog.ProviderError as exc:
            st.session_state.status = str(exc)
    refresh = _secret(bag, "spotify_refresh")
    if refresh:
        cfg = catalog.load_config()
        cfg["spotify_refresh"] = refresh
        catalog.save_config(cfg)
    playlist = _secret(bag, "spotify_playlist_id")
    if playlist:
        try:
            catalog.update_settings({
                "spotify_playlist_id": playlist,
                "spotify_playlist_name": _secret(bag, "spotify_playlist_name"),
            })
        except catalog.ProviderError as exc:
            st.session_state.status = str(exc)


def handle_spotify_return() -> None:
    params = st.query_params
    if "code" not in params and "error" not in params:
        return
    catalog.set_base_url(app_url())
    def one(key: str) -> str:
        value = params.get(key) or ""
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ""
        return str(value)

    message = catalog.spotify_finish({
        "code": one("code"),
        "state": one("state"),
        "error": one("error"),
    })
    st.session_state.oauth_note = message or "Spotify is connected."
    try:
        st.query_params.clear()
    except Exception:
        for key in ("code", "state", "error"):
            if key in st.query_params:
                del st.query_params[key]
    st.rerun()


def remember(item) -> None:
    if not item or not item.get("id"):
        return
    ident = str(item["id"])
    st.session_state.recent = [ident] + [row for row in st.session_state.recent if row != ident]
    st.session_state.recent = st.session_state.recent[:16]


LOCAL_VIDEO_EXTS = {".mp4", ".webm", ".m4v", ".mov", ".mkv"}
_local_lock = threading.Lock()
_local_files: dict[str, Path] = {}
_local_server: ThreadingHTTPServer | None = None
_local_port = 0


def movie_folder() -> Path | None:
    raw = str(catalog.load_config().get("movie_folder") or "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser()
    return path if path.is_dir() else None


def save_movie_folder(folder: str) -> None:
    cfg = catalog.load_config()
    cfg["movie_folder"] = str(folder or "").strip()
    catalog.save_config(cfg)


def local_clip_id(path: Path, root: Path) -> str:
    relative = path.resolve().relative_to(root.resolve()).as_posix()
    digest = hashlib.sha1(relative.encode("utf-8")).hexdigest()[:16]
    return "local:" + digest


def list_local_clips() -> list[Path]:
    root = movie_folder()
    if root is None:
        return []
    found = []
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in LOCAL_VIDEO_EXTS:
            found.append(path)
    found.sort(key=lambda item: str(item).lower())
    return found


class LocalClipHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/local-clip":
            self.send_error(404)
            return
        clip_id = (parse_qs(parsed.query).get("id") or [""])[0]
        with _local_lock:
            path = _local_files.get(clip_id)
        root = movie_folder()
        if path is None or root is None or not path.is_file():
            self.send_error(404)
            return
        try:
            path.resolve().relative_to(root.resolve())
        except ValueError:
            self.send_error(403)
            return
        size = path.stat().st_size
        start = 0
        end = size - 1
        status = 200
        header = self.headers.get("Range") or ""
        if header.startswith("bytes=") and size:
            span = header.split("=", 1)[1].split(",")[0]
            left, _, right = span.partition("-")
            try:
                if left:
                    start = max(0, int(left))
                if right:
                    end = min(size - 1, int(right))
            except ValueError:
                start, end = 0, size - 1
            if start > end or start >= size:
                self.send_error(416)
                return
            status = 206
        length = max(0, end - start + 1)
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Access-Control-Allow-Origin", "*")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(1024 * 256, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_HEAD(self) -> None:
        self.do_GET()


def ensure_local_server() -> int:
    global _local_server, _local_port
    with _local_lock:
        if _local_server is not None:
            return _local_port
        server = ThreadingHTTPServer(("127.0.0.1", 0), LocalClipHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        _local_server = server
        _local_port = int(server.server_address[1])
        return _local_port


def local_item(path: Path, root: Path) -> dict:
    clip_id = local_clip_id(path, root)
    with _local_lock:
        _local_files[clip_id] = path
    port = ensure_local_server()
    return {
        "id": clip_id,
        "title": path.stem,
        "creator": path.parent.name,
        "source_label": "Local folder",
        "license": "Local file",
        "page": "",
        "stream_url": f"http://127.0.0.1:{port}/local-clip?id={clip_id}",
        "playback": "stream",
    }


def pick_local_video(exclude: str = "") -> dict:
    root = movie_folder()
    if root is None:
        raise catalog.ProviderError("Choose a folder of video clips.")
    clips = list_local_clips()
    if not clips:
        raise catalog.ProviderError("That folder has no video clips.")
    banned = {part.strip() for part in str(exclude or "").split(",") if part.strip()}
    choices = [path for path in clips if local_clip_id(path, root) not in banned] or clips
    import random

    return local_item(random.choice(choices), root)


def refresh_local_picture(picture: dict | None) -> dict | None:
    if not isinstance(picture, dict):
        return picture
    clip_id = str(picture.get("id") or "")
    if not clip_id.startswith("local:"):
        return picture
    root = movie_folder()
    if root is None:
        return picture
    for path in list_local_clips():
        if local_clip_id(path, root) == clip_id:
            fresh = local_item(path, root)
            picture = dict(picture)
            picture["stream_url"] = fresh["stream_url"]
            return picture
    return picture


def choose_movie_folder() -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return ""
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    chosen = filedialog.askdirectory(title="Choose a folder of video clips")
    root.destroy()
    return str(chosen or "")


def generated_item() -> dict:
    return {
        "id": "generated:" + str(st.session_state.seq),
        "playback": "generated",
        "title": "Generated visuals",
        "creator": "HipnoToad",
        "source_label": "Drawn in the player",
        "license": "Generated",
        "stream_url": "",
    }


def music_menu() -> dict:
    """Choices for the full-screen bar. The list follows the soundtrack in use."""
    mode = st.session_state.soundtrack
    if mode == "playlist":
        options = playlist_options()
        current = str(catalog.load_config().get("spotify_playlist_id") or "")
        if not options:
            return {
                "label": "Playlist",
                "kind": "locked",
                "value": "none",
                "options": [{"id": "none", "label": "Add a playlist under Accounts"}],
            }
        return {"label": "Playlist", "kind": "playlist", "value": current, "options": options}
    if mode in ("free", "spotify-random"):
        options = [{"id": key, "label": label} for key, label in catalog.GENRES]
        return {
            "label": "Music style",
            "kind": "genre",
            "value": st.session_state.genre,
            "options": options,
        }
    if mode == "movie":
        return {
            "label": "Movie audio",
            "kind": "locked",
            "value": "movie",
            "options": [{"id": "movie", "label": "The picture's own sound"}],
        }
    return {
        "label": "No audio",
        "kind": "locked",
        "value": "none",
        "options": [{"id": "none", "label": "Sound is off"}],
    }


def sensory_menu() -> dict:
    """Sensory level choices for the full-screen bar."""
    current = int(st.session_state.sensory_level or 1)
    return {
        "label": "Sensory",
        "kind": "sensory",
        "value": str(current),
        "options": [{"id": str(level), "label": label} for level, label in SENSORY],
    }


def ensure_playlist_choices() -> list[dict]:
    if st.session_state.get("playlists_loaded"):
        return list(st.session_state.playlists or [])
    cfg = catalog.load_config()
    if not cfg.get("spotify_refresh"):
        st.session_state.playlists_loaded = True
        return list(st.session_state.playlists or [])
    try:
        with st.spinner("Loading Spotify playlists…"):
            st.session_state.playlists = catalog.spotify_playlists()
    except catalog.ProviderError as exc:
        st.session_state.status = str(exc)
        st.session_state.playlists = list(st.session_state.playlists or [])
    st.session_state.playlists_loaded = True
    return list(st.session_state.playlists or [])


def playlist_options() -> list[dict]:
    rows = []
    seen: set[str] = set()
    for row in ensure_playlist_choices():
        playlist_id = str(row.get("id") or "")
        if not playlist_id or playlist_id in seen:
            continue
        seen.add(playlist_id)
        name = str(row.get("name") or "Untitled playlist")
        tracks = row.get("tracks") or 0
        label = f"{name} ({tracks})" if tracks else name
        rows.append({"id": playlist_id, "label": label})
    cfg = catalog.load_config()
    current = str(cfg.get("spotify_playlist_id") or "")
    if current and current not in seen:
        rows.insert(0, {
            "id": current,
            "label": cfg.get("spotify_playlist_name") or "Current playlist",
        })
    return rows


def apply_sensory_presets() -> None:
    """Load the selected level's Winamp and picture-effect defaults.

    Runs only when the sensory level changes, so a later tweak on the same
    level stays until the user picks another level.
    """
    try:
        level = int(st.session_state.get("sensory_level") or 1)
    except (TypeError, ValueError):
        level = 1
    if not st.session_state.get("sensory_level3_invert"):
        # One-time reload so Phosphenes picks up Invert pulse without remapping levels.
        st.session_state.sensory_level3_invert = True
        if level == 3:
            st.session_state.sensory_preset_level = None
    if not st.session_state.get("sensory_fade_prism_v1"):
        # One-time reload so Levels 2–6 pick up the new transparency and Prism defaults.
        st.session_state.sensory_fade_prism_v1 = True
        if level in (2, 3, 4, 5, 6):
            st.session_state.sensory_preset_level = None
    if not st.session_state.get("sensory_show_video_v1"):
        # One-time reload so Levels 2–6 start with the picture showing.
        st.session_state.sensory_show_video_v1 = True
        if level in (2, 3, 4, 5, 6):
            st.session_state.sensory_preset_level = None
    if not st.session_state.get("sensory_timewarp_trip_v1"):
        # One-time reload so Timewarp starts with Psychedelic.
        st.session_state.sensory_timewarp_trip_v1 = True
        if level == 4:
            st.session_state.sensory_preset_level = None
    if not st.session_state.get("picture_volume_zero_v1"):
        # Picture sound starts at 0 on every level.
        st.session_state.picture_volume_zero_v1 = True
        st.session_state.picture_volume = 0
        st.session_state.sensory_preset_level = None
    if st.session_state.get("sensory_preset_level") == level:
        return
    preset = SENSORY_PRESETS.get(level, SENSORY_PRESETS[1])
    st.session_state.visual = preset["visual"]
    st.session_state.trip = preset["trip"]
    st.session_state.sensory_show_video = bool(preset.get("show_video"))
    st.session_state.picture_volume = 0
    opacity = int(preset.get("opacity", 100))
    st.session_state.sensory_video_opacity_saved = opacity
    # Widget keys can be set only before the transparency slider is created.
    st.session_state.sensory_video_opacity = opacity
    st.session_state.sensory_preset_level = level


def sensory_opacity_now() -> int:
    """Keep the last video transparency when the slider is hidden."""
    if not st.session_state.get("sensory_opacity_slider_on"):
        raw = st.session_state.get("sensory_video_opacity_saved", 50)
    else:
        raw = st.session_state.get("sensory_video_opacity", st.session_state.get("sensory_video_opacity_saved", 50))
    try:
        return max(0, min(100, int(raw)))
    except (TypeError, ValueError):
        return 50


def take_pending_music() -> None:
    genre = str(st.session_state.pop("pending_genre", "") or "")
    playlist_id = str(st.session_state.pop("pending_menu_playlist", "") or "")
    volume = st.session_state.pop("pending_music_volume", None)
    sensory = st.session_state.pop("pending_sensory_level", None)
    picture_fade = st.session_state.pop("pending_sensory_video_opacity", None)
    if genre and genre in dict(catalog.GENRES) and genre != st.session_state.genre:
        if st.session_state.soundtrack in ("free", "spotify-random"):
            st.session_state.genre = genre
            st.session_state.want_style_song = True
    if volume is not None:
        try:
            st.session_state.music_volume = max(0, min(100, int(round(float(volume) * 100))))
        except (TypeError, ValueError):
            pass
    if sensory is not None:
        try:
            level = int(sensory)
        except (TypeError, ValueError):
            level = 0
        if level in dict(SENSORY):
            st.session_state.sensory_level = level
    if picture_fade is not None:
        try:
            fade_pct = max(0, min(100, int(round(float(picture_fade) * 100))))
        except (TypeError, ValueError):
            fade_pct = None
        if fade_pct is not None:
            st.session_state.sensory_video_opacity_saved = fade_pct
            # Widget keys can be set only before the slider is created.
            if st.session_state.get("sensory_show_video"):
                st.session_state.sensory_video_opacity = fade_pct
    pending_vibe = st.session_state.pop("pending_vibe_settings", None)
    if isinstance(pending_vibe, dict):
        apply_vibe_settings(pending_vibe)
    else:
        apply_sensory_presets()
    try:
        level_now = int(st.session_state.get("sensory_level") or 1)
    except (TypeError, ValueError):
        level_now = 1
    if level_now >= 6:
        # Closed-eye flicker stays without the picture, including after a saved vibe.
        st.session_state.sensory_show_video = False
    if playlist_id and st.session_state.soundtrack == "playlist":
        apply_menu_playlist(playlist_id)


def apply_menu_playlist(playlist_id: str) -> None:
    rows = {str(row.get("id") or ""): row for row in (st.session_state.playlists or [])}
    name = str((rows.get(playlist_id) or {}).get("name") or "")
    try:
        catalog.update_settings({
            "spotify_playlist_id": playlist_id,
            "spotify_playlist_name": name,
        })
    except catalog.ProviderError as exc:
        st.session_state.status = str(exc)
        return
    st.session_state.form_playlist = playlist_id
    playlist_item()
    st.session_state.seq = int(st.session_state.seq or 0) + 1


def playlist_item() -> None:
    cfg = catalog.load_config()
    playlist_id = str(cfg.get("spotify_playlist_id") or "")
    if not playlist_id:
        st.session_state.audio = None
        st.session_state.audio_error = "Paste a Spotify playlist link under Accounts."
        return
    st.session_state.audio = {
        "id": "playlist:" + playlist_id,
        "playback": "spotify-playlist",
        "spotify_id": playlist_id,
        "title": cfg.get("spotify_playlist_name") or "Spotify playlist",
        "creator": cfg.get("spotify_name") or "Spotify",
        "source_label": "Spotify",
        "license": "Spotify catalog",
        "stream_url": "",
    }
    st.session_state.audio_error = ""


def pick_query(kind: str, audio_sources: list[str]) -> dict:
    return {
        "kind": kind,
        "genre": st.session_state.genre,
        "custom": (st.session_state.custom or "").strip(),
        "picture": st.session_state.picture_mode,
        "exclude": ",".join(st.session_state.recent),
        "video_sources": ",".join(st.session_state.video_sources),
        "audio_sources": ",".join(audio_sources),
    }


_buffer_lock = threading.Lock()
_buffer_ready: dict[str, dict[str, dict | None]] = {}
_buffer_inflight: dict[str, dict[str, bool]] = {}
_buffer_generation: dict[str, dict[str, int]] = {}
_buffer_started: dict[str, dict[str, float]] = {}
_buffer_retry_after: dict[str, dict[str, float]] = {}


def session_key() -> str:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        ctx = get_script_run_ctx()
        sid = getattr(ctx, "session_id", None) if ctx is not None else None
        if sid:
            return str(sid)
    except Exception:
        pass
    return "local"


BUFFER_SLOTS = ("next_video", "next2_video", "next_audio", "next2_audio")


def slot_kind(slot: str) -> str:
    return "video" if "video" in slot else "audio"


def first_slot(kind: str) -> str:
    return "next_video" if kind == "video" else "next_audio"


def second_slot(kind: str) -> str:
    return "next2_video" if kind == "video" else "next2_audio"


def _buffer_tables(sid: str) -> tuple[dict, dict, dict]:
    ready = _buffer_ready.setdefault(sid, {})
    inflight = _buffer_inflight.setdefault(sid, {})
    generation = _buffer_generation.setdefault(sid, {})
    for slot in BUFFER_SLOTS:
        ready.setdefault(slot, None)
        inflight.setdefault(slot, False)
        generation.setdefault(slot, 0)
    return ready, inflight, generation


def audio_choice() -> list[str] | None:
    soundtrack = st.session_state.soundtrack
    if soundtrack in ("none", "movie", "playlist"):
        return None
    if soundtrack == "spotify-random":
        return ["spotify"]
    free = [row for row in st.session_state.audio_sources if row != "spotify"]
    return free or list(st.session_state.audio_sources)


def query_for(kind: str, audio_sources: list[str], extra_exclude: list[str] | None = None) -> dict:
    query = pick_query(kind, audio_sources)
    extra = [str(row) for row in (extra_exclude or []) if row]
    if extra:
        current = [part for part in str(query.get("exclude") or "").split(",") if part]
        query["exclude"] = ",".join(current + extra)
    return query


def normalize_item(kind: str, item: dict) -> dict:
    if kind == "audio" and item.get("playback") == "spotify":
        item = dict(item)
        uri = str(item.get("spotify_uri") or item.get("id") or "")
        item["spotify_id"] = uri.split(":")[-1]
    return item


def run_pick(query: dict) -> tuple[int, dict]:
    if str(query.get("kind") or "") == "video" and str(query.get("picture") or "") == "folder":
        try:
            return 200, {"video": pick_local_video(str(query.get("exclude") or ""))}
        except Exception as exc:
            return 502, {"error": str(exc)}
    try:
        return catalog.do_pick(query)
    except Exception as exc:
        return 502, {"error": str(exc)}


def parallel_picks(jobs: dict[str, dict]) -> dict[str, tuple[int, dict]]:
    if not jobs:
        return {}
    if len(jobs) == 1:
        name, query = next(iter(jobs.items()))
        return {name: run_pick(query)}
    found: dict[str, tuple[int, dict]] = {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {pool.submit(run_pick, query): name for name, query in jobs.items()}
        for future, name in futures.items():
            found[name] = future.result()
    return found


def store_pick(slot: str, kind: str, status: int, payload: dict) -> None:
    item = payload.get(kind) if isinstance(payload, dict) else None
    if status == 200 and item:
        item = normalize_item(kind, item)
        if slot.startswith("next"):
            current_key = "video" if kind == "video" else "audio"
            current = st.session_state.get(current_key) or {}
            sibling = st.session_state.get(second_slot(kind) if slot == first_slot(kind) else first_slot(kind)) or {}
            taken = {str(current.get("id") or ""), str(sibling.get("id") or "")}
            if str(item.get("id") or "") in taken:
                item = None
        if item:
            st.session_state[slot] = item
            if slot in ("video", "audio"):
                st.session_state["video_error" if kind == "video" else "audio_error"] = ""
            remember(item)
            return
    if slot in ("video", "audio"):
        st.session_state["video_error" if kind == "video" else "audio_error"] = (
            (payload or {}).get("error") or "Nothing playable came back."
        )
    else:
        st.session_state[slot] = None


def invalidate_slot(slot: str) -> None:
    with _buffer_lock:
        _ready, inflight, generation = _buffer_tables(session_key())
        generation[slot] = int(generation.get(slot) or 0) + 1
        _ready[slot] = None
        inflight[slot] = False


def invalidate_buffers() -> None:
    for slot in BUFFER_SLOTS:
        invalidate_slot(slot)


def clear_buffer_slots() -> None:
    for slot in BUFFER_SLOTS:
        st.session_state[slot] = None
    invalidate_buffers()


def queued_ids(kind: str) -> list[str]:
    ids = []
    current = st.session_state.get(kind) or {}
    if current.get("id"):
        ids.append(str(current.get("id")))
    for slot in (first_slot(kind), second_slot(kind)):
        item = st.session_state.get(slot) or {}
        if item.get("id"):
            ids.append(str(item.get("id")))
    return ids


def kick_buffer(slot: str) -> None:
    if st.session_state.get("vibe_playing"):
        return
    kind = slot_kind(slot)
    if "video" in slot and st.session_state.picture_mode == "generated":
        return
    if "audio" in slot and audio_choice() is None:
        return
    if slot == second_slot(kind) and not st.session_state.get(first_slot(kind)):
        return
    if st.session_state.get(slot):
        return
    extra = queued_ids(kind)
    sources = [] if kind == "video" else (audio_choice() or [])
    query = query_for(kind, sources, extra)
    banned = {str(row) for row in st.session_state.recent if row}
    banned.update(row for row in extra if row)
    sid = session_key()
    now = time.monotonic()
    with _buffer_lock:
        ready, inflight, generation = _buffer_tables(sid)
        started = _buffer_started.setdefault(sid, {})
        retry_after = _buffer_retry_after.setdefault(sid, {})
        if now < float(retry_after.get(slot) or 0):
            return
        if ready.get(slot):
            return
        if inflight.get(slot) and now - float(started.get(slot) or now) < 20:
            return
        if inflight.get(slot):
            generation[slot] = int(generation.get(slot) or 0) + 1
        inflight[slot] = True
        started[slot] = now
        generation_token = int(generation.get(slot) or 0)

    def work() -> None:
        status, payload = run_pick(query)
        item = payload.get(kind) if status == 200 and isinstance(payload, dict) else None
        if item:
            item = normalize_item(kind, item)
        if item and str(item.get("id") or "") in banned:
            item = None
        with _buffer_lock:
            ready_box, inflight_box, generation_box = _buffer_tables(sid)
            if int(generation_box.get(slot) or 0) != generation_token:
                return
            inflight_box[slot] = False
            if item:
                ready_box[slot] = item
            else:
                _buffer_retry_after.setdefault(sid, {})[slot] = time.monotonic() + 4

    threading.Thread(target=work, daemon=True).start()


def adopt_buffers() -> bool:
    sid = session_key()
    adopted: list[tuple[str, dict]] = []
    with _buffer_lock:
        ready, _inflight, _generation = _buffer_tables(sid)
        for slot in BUFFER_SLOTS:
            item = ready.get(slot)
            if not item or st.session_state.get(slot):
                continue
            kind = slot_kind(slot)
            current = st.session_state.get(kind) or {}
            sibling = st.session_state.get(second_slot(kind) if slot == first_slot(kind) else first_slot(kind)) or {}
            taken = {str(current.get("id") or ""), str(sibling.get("id") or "")}
            if str(item.get("id") or "") in taken:
                ready[slot] = None
                _buffer_retry_after.setdefault(sid, {})[slot] = time.monotonic() + 1
                continue
            st.session_state[slot] = item
            ready[slot] = None
            adopted.append((slot, item))
    for _slot, item in adopted:
        remember(item)
    return bool(adopted)


def ensure_buffers() -> None:
    if st.session_state.get("vibe_playing"):
        return
    if st.session_state.get("video") and st.session_state.picture_mode != "generated":
        kick_buffer("next_video")
        kick_buffer("next2_video")
    if st.session_state.get("audio") and audio_choice() is not None:
        kick_buffer("next_audio")
        kick_buffer("next2_audio")


_opening_ready: dict[str, dict[str, dict | None]] = {}
_opening_inflight: dict[str, dict[str, bool]] = {}
_opening_generation: dict[str, dict[str, int]] = {}
_opening_retry: dict[str, dict[str, float]] = {}


def _opening_tables(sid: str) -> tuple[dict, dict, dict]:
    ready = _opening_ready.setdefault(sid, {"video": None, "audio": None})
    inflight = _opening_inflight.setdefault(sid, {"video": False, "audio": False})
    generation = _opening_generation.setdefault(sid, {"video": 0, "audio": 0})
    return ready, inflight, generation


def invalidate_opening() -> None:
    with _buffer_lock:
        ready, _inflight, generation = _opening_tables(session_key())
        retry = _opening_retry.setdefault(session_key(), {})
        for kind in ("video", "audio"):
            generation[kind] = int(generation.get(kind) or 0) + 1
            ready[kind] = None
            retry[kind] = 0


def opening_in_flight() -> bool:
    with _buffer_lock:
        _ready, inflight, _generation = _opening_tables(session_key())
        return any(bool(inflight.get(kind)) for kind in ("video", "audio"))


def kick_opening(kind: str) -> None:
    if kind == "video":
        if st.session_state.picture_mode == "generated" or st.session_state.get("video"):
            return
    elif audio_choice() is None or st.session_state.get("audio"):
        return
    sources = [] if kind == "video" else (audio_choice() or [])
    query = query_for(kind, sources)
    sid = session_key()
    now = time.monotonic()
    with _buffer_lock:
        ready, inflight, generation = _opening_tables(sid)
        retry = _opening_retry.setdefault(sid, {})
        if now < float(retry.get(kind) or 0):
            return
        if ready.get(kind) or inflight.get(kind):
            return
        inflight[kind] = True
        token = int(generation.get(kind) or 0)

    def work() -> None:
        status, payload = run_pick(query)
        item = payload.get(kind) if status == 200 and isinstance(payload, dict) else None
        if item:
            item = normalize_item(kind, item)
        with _buffer_lock:
            ready_box, inflight_box, generation_box = _opening_tables(sid)
            if int(generation_box.get(kind) or 0) != token:
                return
            inflight_box[kind] = False
            if item:
                ready_box[kind] = item
            else:
                _opening_retry.setdefault(sid, {})[kind] = time.monotonic() + 4

    threading.Thread(target=work, daemon=True).start()


def adopt_opening() -> bool:
    sid = session_key()
    adopted: list[dict] = []
    with _buffer_lock:
        ready, _inflight, _generation = _opening_tables(sid)
        for kind in ("video", "audio"):
            item = ready.get(kind)
            if not item or st.session_state.get(kind):
                continue
            st.session_state[kind] = item
            ready[kind] = None
            st.session_state["video_error" if kind == "video" else "audio_error"] = ""
            adopted.append(item)
    for item in adopted:
        remember(item)
    return bool(adopted)


def ensure_opening() -> None:
    """Find the first picture and song before Start is clicked."""
    if st.session_state.picture_mode == "generated":
        if not st.session_state.get("video"):
            st.session_state.video = generated_item()
            st.session_state.video_error = ""
    elif not st.session_state.get("video"):
        kick_opening("video")
    soundtrack = st.session_state.soundtrack
    if soundtrack == "playlist":
        if not st.session_state.get("audio"):
            playlist_item()
    elif soundtrack in ("none", "movie"):
        return
    elif not st.session_state.get("audio"):
        kick_opening("audio")


def missing_media() -> str | None:
    need_video = st.session_state.picture_mode != "generated" and not st.session_state.get("video")
    if st.session_state.soundtrack == "playlist":
        need_audio = not st.session_state.get("audio")
    else:
        need_audio = audio_choice() is not None and not st.session_state.get("audio")
    if need_video and need_audio:
        return "both"
    if need_video:
        return "video"
    if need_audio:
        return "audio"
    return None


def playback_signature() -> tuple:
    return (
        st.session_state.genre,
        (st.session_state.custom or "").strip(),
        st.session_state.picture_mode,
        st.session_state.soundtrack,
        tuple(st.session_state.video_sources),
        tuple(st.session_state.audio_sources),
        str(catalog.load_config().get("movie_folder") or ""),
    )


def sync_buffer_signature() -> None:
    signature = playback_signature()
    previous = st.session_state.get("buffer_sig")
    st.session_state.buffer_sig = signature
    if previous is None or previous == signature:
        return
    # A saved vibe restores its own music and picture settings. Those changes
    # must not clear the vibe queue or stop the rest of the saved clips.
    if st.session_state.get("vibe_playing"):
        return
    music_changed = (
        previous[0] != signature[0]
        or previous[1] != signature[1]
        or previous[3] != signature[3]
        or previous[5] != signature[5]
    )
    clear_buffer_slots()
    if not st.session_state.get("started"):
        st.session_state.video = None
        st.session_state.audio = None
        st.session_state.video_error = ""
        st.session_state.audio_error = ""
        invalidate_opening()
        ensure_opening()
        return
    if st.session_state.video and st.session_state.picture_mode != "generated":
        kick_buffer("next_video")
        kick_buffer("next2_video")
    soundtrack = st.session_state.soundtrack
    if music_changed and soundtrack == "playlist":
        playlist_item()
    elif music_changed and soundtrack in ("none", "movie"):
        st.session_state.audio = None
        st.session_state.audio_error = ""
    elif music_changed and soundtrack in ("free", "spotify-random"):
        st.session_state.want_style_song = True
    elif st.session_state.audio and audio_choice() is not None:
        kick_buffer("next_audio")
        kick_buffer("next2_audio")


def fetch(kind: str) -> None:
    st.session_state.vibe_playing = False
    st.session_state.seq = int(st.session_state.seq or 0) + 1
    soundtrack = st.session_state.soundtrack
    jobs: dict[str, dict] = {}
    if kind in ("video", "both"):
        st.session_state.next_video = None
        st.session_state.next2_video = None
        invalidate_slot("next_video")
        invalidate_slot("next2_video")
        if st.session_state.picture_mode == "generated":
            st.session_state.video = generated_item()
            st.session_state.video_error = ""
        else:
            jobs["video"] = query_for("video", [])
    if kind in ("audio", "both"):
        st.session_state.next_audio = None
        st.session_state.next2_audio = None
        invalidate_slot("next_audio")
        invalidate_slot("next2_audio")
        if soundtrack in ("none", "movie"):
            st.session_state.audio = None
            st.session_state.audio_error = ""
        elif soundtrack == "playlist":
            playlist_item()
        else:
            jobs["audio"] = query_for("audio", audio_choice() or [])
            jobs["audio"]["race"] = "1"
    buffer_jobs: dict[str, dict] = {}
    if jobs:
        if len(jobs) > 1:
            label = "Finding a picture and a song…"
        elif "video" in jobs:
            label = "Finding a picture…"
        else:
            label = "Finding a song…"
        with st.spinner(label):
            if jobs:
                for slot, outcome in parallel_picks(jobs).items():
                    store_pick(slot, "video" if "video" in slot else "audio", outcome[0], outcome[1])
            if kind in ("video", "both") and st.session_state.picture_mode != "generated" and st.session_state.video:
                extra = [str((st.session_state.video or {}).get("id") or "")]
                buffer_jobs["next_video"] = query_for("video", [], extra)
            if kind == "both" and audio_choice() is not None and st.session_state.audio:
                extra = [str((st.session_state.audio or {}).get("id") or "")]
                buffer_jobs["next_audio"] = query_for("audio", audio_choice() or [], extra)
            if buffer_jobs:
                for slot, outcome in parallel_picks(buffer_jobs).items():
                    store_pick(slot, "video" if "video" in slot else "audio", outcome[0], outcome[1])
            if kind in ("video", "both") and st.session_state.next_video:
                kick_buffer("next2_video")
            if kind == "both" and st.session_state.next_audio:
                kick_buffer("next2_audio")
    if kind == "audio" and audio_choice() is not None and st.session_state.audio:
        kick_buffer("next_audio")
        kick_buffer("next2_audio")
    notes = [st.session_state.video_error, st.session_state.audio_error]
    st.session_state.status = " · ".join(note for note in notes if note)


def vibe_file() -> Path:
    return ROOT / "data" / "vibes.json"


def migrate_vibe_levels(entries: list[dict], version: int) -> tuple[list[dict], bool]:
    """Shift saved sensory levels once for Timewarp, the level 3/4 swap, then the level 5 removal."""
    if version >= SENSORY_LEVELS_VERSION:
        return entries, False
    for entry in entries:
        settings = entry.get("settings")
        if not isinstance(settings, dict) or "sensory_level" not in settings:
            continue
        try:
            level = int(settings.get("sensory_level"))
        except (TypeError, ValueError):
            continue
        if version < 5:
            level = SENSORY_LEVEL_TIMEWARP.get(level, level)
        if version < 6:
            level = SENSORY_LEVEL_SWAP.get(level, level)
        settings["sensory_level"] = SENSORY_LEVEL_DROP.get(level, level)
    return entries, True


def load_vibe_entries(raw: bytes | str | None = None) -> list[dict]:
    local = raw is None
    if local:
        path = vibe_file()
        if not path.exists():
            return []
        text = path.read_text(encoding="utf-8")
    elif isinstance(raw, bytes):
        text = raw.decode("utf-8")
    else:
        text = raw
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("That vibe file is not valid JSON.") from exc
    entries = payload.get("entries") if isinstance(payload, dict) else payload
    if not isinstance(entries, list):
        raise ValueError("That vibe file has no saved entries.")
    clean = []
    for row in entries:
        if isinstance(row, dict) and isinstance(row.get("picture"), dict):
            clean.append(json.loads(json.dumps(row)))
    version = 0
    if isinstance(payload, dict):
        try:
            version = int(payload.get("sensory_levels") or 0)
        except (TypeError, ValueError):
            version = 0
    clean, migrated = migrate_vibe_levels(clean, version)
    if local and migrated:
        write_vibe_entries(clean)
    return clean


def write_vibe_entries(entries: list[dict]) -> None:
    path = vibe_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"kind": "hipnotoad-vibes", "sensory_levels": SENSORY_LEVELS_VERSION, "entries": entries},
            indent=2,
        ),
        encoding="utf-8",
    )


def share_vibe_file() -> Path:
    """Copy the local vibe file to Downloads so it can be sent to someone else."""
    source = vibe_file()
    if not source.exists():
        raise ValueError("No vibe file yet. Press Save vibe while a picture is playing.")
    entries = load_vibe_entries()
    if not entries:
        raise ValueError("The vibe file has no saved entries yet.")
    downloads = Path.home() / "Downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    target = downloads / "HipnoToad-vibes.json"
    target.write_bytes(source.read_bytes())
    return target


def vibe_settings() -> dict:
    """Audio, visual, and sensory choices to store with a saved vibe."""
    opacity = st.session_state.get("sensory_video_opacity", st.session_state.get("sensory_video_opacity_saved", 100))
    return {
        "sensory_level": int(st.session_state.get("sensory_level") or 1),
        "sensory_show_video": bool(st.session_state.get("sensory_show_video")),
        "sensory_video_opacity": int(opacity or 0),
        "picture_mode": str(st.session_state.get("picture_mode") or "mix"),
        "movie_folder": str(catalog.load_config().get("movie_folder") or ""),
        "clip": int(st.session_state.get("clip") or 0),
        "visual": str(st.session_state.get("visual") or "off"),
        "visual_amount": int(st.session_state.get("visual_amount") or 0),
        "trip": str(st.session_state.get("trip") or "off"),
        "trip_speed": int(st.session_state.get("trip_speed") or 0),
        "trip_colorize_bw": bool(st.session_state.get("trip_colorize_bw")),
        "picture_volume": int(st.session_state.get("picture_volume") or 0),
        "auto_video": bool(st.session_state.get("auto_video")),
        "video_sources": list(st.session_state.get("video_sources") or []),
        "genre": str(st.session_state.get("genre") or "anything"),
        "custom": str(st.session_state.get("custom") or ""),
        "soundtrack": str(st.session_state.get("soundtrack") or "free"),
        "music_volume": int(st.session_state.get("music_volume") or 0),
        "auto_audio": bool(st.session_state.get("auto_audio")),
        "audio_sources": list(st.session_state.get("audio_sources") or []),
    }


def apply_vibe_settings(settings: dict) -> None:
    """Restore a saved vibe's settings before the menus are drawn."""
    if not isinstance(settings, dict):
        return

    def whole(name: str, low: int, high: int) -> int | None:
        if name not in settings:
            return None
        try:
            return max(low, min(high, int(round(float(settings.get(name))))))
        except (TypeError, ValueError):
            return None

    level = whole("sensory_level", 1, 6)
    if level in dict(SENSORY):
        st.session_state.sensory_level = level
        # Keep the saved overlay and picture effect. Do not replace them with the level defaults.
        st.session_state.sensory_preset_level = level
    if "sensory_show_video" in settings:
        st.session_state.sensory_show_video = bool(settings.get("sensory_show_video"))
    opacity = whole("sensory_video_opacity", 0, 100)
    if opacity is not None:
        st.session_state.sensory_video_opacity_saved = opacity
        st.session_state.sensory_video_opacity = opacity
    pictures = {row[0] for row in catalog.PICTURES}
    picture_mode = str(settings.get("picture_mode") or "")
    if picture_mode in pictures:
        st.session_state.picture_mode = picture_mode
    if "movie_folder" in settings:
        save_movie_folder(str(settings.get("movie_folder") or ""))
    clip = whole("clip", 0, 100000)
    if clip in {row[0] for row in CLIPS}:
        st.session_state.clip = clip
    visual = str(settings.get("visual") or "")
    if visual in dict(VISUALS):
        st.session_state.visual = visual
    visual_amount = whole("visual_amount", 0, 100)
    if visual_amount is not None:
        st.session_state.visual_amount = visual_amount
    trip = str(settings.get("trip") or "")
    if trip in dict(TRIPS):
        st.session_state.trip = trip
    trip_speed = whole("trip_speed", 0, 100)
    if trip_speed is not None:
        st.session_state.trip_speed = trip_speed
    if "trip_colorize_bw" in settings:
        st.session_state.trip_colorize_bw = bool(settings.get("trip_colorize_bw"))
    picture_volume = whole("picture_volume", 0, 100)
    if picture_volume is not None:
        st.session_state.picture_volume = picture_volume
    if "auto_video" in settings:
        st.session_state.auto_video = bool(settings.get("auto_video"))
    video_ids = {row["id"] for row in catalog.SOURCES if row["kind"] == "video" and row["selectable"]}
    if isinstance(settings.get("video_sources"), list):
        st.session_state.video_sources = [item for item in settings["video_sources"] if item in video_ids]
    genre = str(settings.get("genre") or "")
    if genre in dict(catalog.GENRES):
        st.session_state.genre = genre
    if "custom" in settings:
        st.session_state.custom = str(settings.get("custom") or "")[:40]
    soundtrack = str(settings.get("soundtrack") or "")
    if soundtrack in dict(SOUNDTRACKS):
        st.session_state.soundtrack = soundtrack
    music_volume = whole("music_volume", 0, 100)
    if music_volume is not None:
        st.session_state.music_volume = music_volume
    if "auto_audio" in settings:
        st.session_state.auto_audio = bool(settings.get("auto_audio"))
    audio_ids = {row["id"] for row in catalog.SOURCES if row["kind"] == "audio" and row["selectable"]}
    if isinstance(settings.get("audio_sources"), list):
        st.session_state.audio_sources = [item for item in settings["audio_sources"] if item in audio_ids]


def clip_time(value) -> float | None:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    if seconds != seconds or seconds < 0 or seconds == float("inf"):
        return None
    return round(seconds, 3)


def picture_with_start(entry: dict) -> dict | None:
    picture = entry.get("picture") if isinstance(entry.get("picture"), dict) else None
    if not picture:
        return None
    picture = dict(picture)
    picture = refresh_local_picture(picture) or picture
    start = clip_time(entry.get("video_start"))
    end = clip_time(entry.get("video_end"))
    if start is not None:
        picture["video_start"] = start
    if end is not None:
        picture["video_end"] = end
    return picture


def append_vibe(
    picture: dict | None,
    music: dict | None,
    video_start=None,
    video_end=None,
) -> int:
    entries = load_vibe_entries()
    entry = {
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "picture": dict(picture or {}),
        "music": dict(music or {}),
        "clip": int(st.session_state.get("clip") or 0),
        "settings": vibe_settings(),
    }
    start = clip_time(video_start)
    end = clip_time(video_end)
    if start is not None:
        entry["video_start"] = start
    if end is not None:
        entry["video_end"] = end
    entries.append(entry)
    write_vibe_entries(entries)
    return len(entries)


def apply_vibe_queue() -> None:
    entries = list(st.session_state.get("vibe_entries") or [])
    index = int(st.session_state.get("vibe_index") or 0)
    if index >= len(entries):
        st.session_state.vibe_playing = False
        st.session_state.status = "Vibes finished."
        st.session_state.next_video = None
        st.session_state.next2_video = None
        st.session_state.next_audio = None
        st.session_state.next2_audio = None
        return
    entry = entries[index]
    picture = picture_with_start(entry)
    music = entry.get("music") if isinstance(entry.get("music"), dict) else None
    st.session_state.video = picture
    st.session_state.audio = dict(music) if music and music.get("id") else None
    following = entries[index + 1] if index + 1 < len(entries) else {}
    later = entries[index + 2] if index + 2 < len(entries) else {}
    st.session_state.next_video = picture_with_start(following)
    st.session_state.next2_video = picture_with_start(later)
    following_music = following.get("music") if isinstance(following.get("music"), dict) else None
    later_music = later.get("music") if isinstance(later.get("music"), dict) else None
    st.session_state.next_audio = dict(following_music) if following_music and following_music.get("id") else None
    st.session_state.next2_audio = dict(later_music) if later_music and later_music.get("id") else None
    st.session_state.video_error = ""
    st.session_state.audio_error = ""
    st.session_state.seq = int(st.session_state.seq or 0) + 1
    settings = entry.get("settings") if isinstance(entry.get("settings"), dict) else None
    if settings:
        st.session_state.pending_vibe_settings = settings
    st.session_state.status = f"Playing vibe {index + 1} of {len(entries)}."


def start_vibes() -> None:
    try:
        entries = load_vibe_entries()
    except ValueError as exc:
        st.session_state.status = str(exc)
        return
    if not entries:
        st.session_state.status = "No saved vibes yet."
        return
    st.session_state.vibe_entries = entries
    st.session_state.vibe_index = 0
    st.session_state.vibe_playing = True
    st.session_state.started = True
    apply_vibe_queue()


def advance_vibe() -> None:
    if not st.session_state.get("vibe_playing"):
        return
    st.session_state.vibe_index = int(st.session_state.get("vibe_index") or 0) + 1
    apply_vibe_queue()


def previous_vibe() -> None:
    if not st.session_state.get("vibe_playing"):
        return
    index = int(st.session_state.get("vibe_index") or 0)
    if index <= 0:
        st.session_state.status = "This is the first vibe."
        return
    st.session_state.vibe_index = index - 1
    apply_vibe_queue()


def _vibe_pair_matches(entry: dict, picture_id: str, music_id: str) -> bool:
    picture = entry.get("picture") if isinstance(entry.get("picture"), dict) else {}
    music = entry.get("music") if isinstance(entry.get("music"), dict) else {}
    if picture_id and str(picture.get("id") or "") != picture_id:
        return False
    if music_id and str(music.get("id") or "") != music_id:
        return False
    return bool(picture_id or music_id)


def remove_current_vibe(event: dict | None = None) -> None:
    if not st.session_state.get("vibe_playing"):
        return
    try:
        entries = load_vibe_entries()
    except ValueError:
        entries = [json.loads(json.dumps(row)) for row in (st.session_state.get("vibe_entries") or []) if isinstance(row, dict)]
    index = int(st.session_state.get("vibe_index") or 0)
    if index < 0 or index >= len(entries):
        stop_vibe()
        return
    reported = event if isinstance(event, dict) else {}
    picture = reported.get("video") if isinstance(reported.get("video"), dict) else {}
    music = reported.get("audio") if isinstance(reported.get("audio"), dict) else {}
    picture_id = str(picture.get("id") or "")
    music_id = str(music.get("id") or "")
    if picture_id or music_id:
        if not _vibe_pair_matches(entries[index], picture_id, music_id):
            matched = [
                offset
                for offset, entry in enumerate(entries)
                if _vibe_pair_matches(entry, picture_id, music_id)
            ]
            if not matched:
                st.session_state.status = "That vibe is no longer in the file."
                return
            ahead = [offset for offset in matched if offset >= index]
            index = ahead[0] if ahead else matched[-1]
            st.session_state.vibe_index = index
    del entries[index]
    write_vibe_entries(entries)
    st.session_state.vibe_entries = entries
    if not entries or index >= len(entries):
        st.session_state.vibe_playing = False
        st.session_state.vibe_entries = []
        st.session_state.vibe_index = 0
        st.session_state.next_video = None
        st.session_state.next2_video = None
        st.session_state.next_audio = None
        st.session_state.next2_audio = None
        st.session_state.status = "Removed the last vibe."
        st.session_state.seq = int(st.session_state.seq or 0) + 1
        return
    apply_vibe_queue()
    st.session_state.status = f"Removed that vibe. Playing vibe {index + 1} of {len(entries)}."


def stop_vibe() -> None:
    st.session_state.vibe_playing = False
    st.session_state.vibe_entries = []
    st.session_state.vibe_index = 0
    st.session_state.next_video = None
    st.session_state.next2_video = None
    st.session_state.next_audio = None
    st.session_state.next2_audio = None
    st.session_state.status = "Vibe playback stopped."


def shift_queue(kind: str) -> None:
    first = first_slot(kind)
    second = second_slot(kind)
    st.session_state[first] = st.session_state.get(second)
    st.session_state[second] = None


def consume_queue(kind: str, chosen_id: str) -> None:
    first = st.session_state.get(first_slot(kind)) or {}
    second = st.session_state.get(second_slot(kind)) or {}
    if str(first.get("id") or "") == chosen_id:
        shift_queue(kind)
    elif str(second.get("id") or "") == chosen_id:
        st.session_state[first_slot(kind)] = None
        st.session_state[second_slot(kind)] = None
    else:
        shift_queue(kind)


def take_buffered(kind: str, event: dict | None, *, allow_fetch: bool) -> None:
    if st.session_state.get("vibe_playing"):
        advance_vibe()
        return
    slot = first_slot(kind)
    current_key = "video" if kind == "video" else "audio"
    if kind == "video" and st.session_state.picture_mode == "generated":
        st.session_state.seq = int(st.session_state.seq or 0) + 1
        st.session_state.video = generated_item()
        st.session_state.video_error = ""
        return
    if kind == "audio" and st.session_state.soundtrack == "playlist":
        st.session_state.seq = int(st.session_state.seq or 0) + 1
        st.session_state.status = "Skip from the Spotify bar. The playlist keeps playing under the picture."
        return
    if kind == "audio" and st.session_state.soundtrack in ("none", "movie"):
        st.session_state.seq = int(st.session_state.seq or 0) + 1
        return
    reported = event.get("item") if isinstance(event, dict) else None
    if not isinstance(reported, dict):
        reported = None
    nxt = st.session_state.get(slot)
    chosen = None
    if reported and reported.get("id"):
        if nxt and str(nxt.get("id") or "") == str(reported.get("id") or ""):
            chosen = nxt
        else:
            chosen = reported
    elif nxt:
        chosen = nxt
    if chosen:
        st.session_state[current_key] = chosen
        consume_queue(kind, str(chosen.get("id") or ""))
        remember(chosen)
        st.session_state["video_error" if kind == "video" else "audio_error"] = ""
        st.session_state.seq = int(st.session_state.seq or 0) + 1
        kick_buffer(first_slot(kind))
        kick_buffer(second_slot(kind))
        return
    if allow_fetch:
        fetch(kind)
        return
    kick_buffer(slot)
    kick_buffer(second_slot(kind))
    st.session_state.seq = int(st.session_state.seq or 0) + 1


def _adopt_reported(kind: str, reported) -> bool:
    if not isinstance(reported, dict) or not reported.get("id"):
        return False
    slot = first_slot(kind)
    current_key = "video" if kind == "video" else "audio"
    nxt = st.session_state.get(slot)
    if nxt and str(nxt.get("id") or "") == str(reported.get("id") or ""):
        chosen = nxt
    else:
        chosen = reported
    st.session_state[current_key] = chosen
    consume_queue(kind, str(chosen.get("id") or ""))
    remember(chosen)
    st.session_state["video_error" if kind == "video" else "audio_error"] = ""
    return True


def apply_new_pair(event) -> None:
    """Swap in a picture and song that are already buffered, then refill."""
    reported = event.get("item") if isinstance(event, dict) else None
    if not isinstance(reported, dict):
        reported = {}
    got_video = False
    got_audio = False
    if st.session_state.picture_mode != "generated":
        got_video = _adopt_reported("video", reported.get("video"))
    soundtrack = st.session_state.soundtrack
    if soundtrack == "playlist":
        if not st.session_state.get("audio"):
            playlist_item()
        got_audio = bool(st.session_state.get("audio"))
    elif soundtrack in ("none", "movie"):
        st.session_state.audio = None
        st.session_state.audio_error = ""
        got_audio = True
    elif audio_choice() is not None:
        got_audio = _adopt_reported("audio", reported.get("audio"))
    need_video = st.session_state.picture_mode == "generated" or not got_video
    need_audio = audio_choice() is not None and not got_audio and soundtrack not in ("none", "movie", "playlist")
    if need_video and need_audio:
        fetch("both")
        return
    if need_video:
        fetch("video")
        return
    if need_audio:
        fetch("audio")
        return
    st.session_state.seq = int(st.session_state.seq or 0) + 1
    st.session_state.status = ""
    if st.session_state.picture_mode != "generated":
        kick_buffer("next_video")
        kick_buffer("next2_video")
    if audio_choice() is not None:
        kick_buffer("next_audio")
        kick_buffer("next2_audio")


def handle_player(event) -> None:
    if not isinstance(event, dict):
        return
    tick = int(event.get("tick") or 0)
    if not tick or tick == st.session_state.handled_tick:
        return
    st.session_state.handled_tick = tick
    action = event.get("action") or ""
    reason = event.get("reason") or "click"
    if reason == "error":
        st.session_state.error_strikes = int(st.session_state.error_strikes or 0) + 1
        if st.session_state.error_strikes > 5:
            st.session_state.status = "Several files failed to play. Try another picture type or music style."
    else:
        st.session_state.error_strikes = 0
    if action in ("start", "arm"):
        st.session_state.started = True
        needed = missing_media()
        if needed and not opening_in_flight():
            if st.session_state.soundtrack == "playlist" and not st.session_state.get("audio"):
                playlist_item()
                needed = missing_media()
            if needed:
                fetch(needed)
    elif action == "drop-video":
        reported = event.get("item") if isinstance(event, dict) else None
        bad_id = str((reported or {}).get("id") or "")
        if bad_id and int(st.session_state.error_strikes or 0) <= 5:
            remember({"id": bad_id})
            current = st.session_state.get("video") or {}
            nxt = st.session_state.get("next_video") or {}
            nxt2 = st.session_state.get("next2_video") or {}
            if str(nxt.get("id") or "") == bad_id:
                shift_queue("video")
                invalidate_slot("next_video")
                invalidate_slot("next2_video")
            elif str(nxt2.get("id") or "") == bad_id:
                st.session_state.next2_video = None
                invalidate_slot("next2_video")
            if str(current.get("id") or "") == bad_id:
                if st.session_state.get("vibe_playing"):
                    advance_vibe()
                else:
                    replacement = st.session_state.get("next_video")
                    if replacement:
                        take_buffered("video", None, allow_fetch=True)
                    else:
                        fetch("video")
            else:
                kick_buffer("next_video")
                kick_buffer("next2_video")
    elif action == "new-pair":
        apply_new_pair(event)
    elif action == "next-video":
        take_buffered("video", event, allow_fetch=True)
    elif action == "refill-video":
        take_buffered("video", event, allow_fetch=False)
    elif action == "previous-vibe":
        previous_vibe()
    elif action == "stop-vibe":
        stop_vibe()
    elif action == "remove-vibe":
        remove_current_vibe(event)
    elif action == "next-audio":
        take_buffered("audio", event, allow_fetch=True)
    elif action == "refill-audio":
        take_buffered("audio", event, allow_fetch=False)
    elif action == "music-volume":
        st.session_state.pending_music_volume = event.get("value")
    elif action == "picture-opacity":
        st.session_state.pending_sensory_video_opacity = event.get("value")
    elif action == "sensory-menu":
        st.session_state.pending_sensory_level = event.get("value")
    elif action == "risk-accept":
        st.session_state.risk_accepted = True
        st.session_state.risk_declined = False
    elif action == "risk-decline":
        st.session_state.risk_declined = True
        st.session_state.risk_accepted = False
    elif action == "save-vibe":
        picture = event.get("video") if isinstance(event.get("video"), dict) else None
        music = event.get("audio") if isinstance(event.get("audio"), dict) else None
        if not picture or not picture.get("id"):
            picture = st.session_state.get("video")
        # Keep the song that was playing with that picture. Do not fill in a newer song.
        if music is None:
            music = st.session_state.get("audio")
        if not picture or not picture.get("id"):
            st.session_state.status = "Nothing is playing to save."
        else:
            count = append_vibe(
                picture,
                music if isinstance(music, dict) else None,
                event.get("videoStart"),
                event.get("videoEnd"),
            )
            st.session_state.status = f"Saved vibe {count} to {vibe_file()}."
    elif action == "music-menu":
        kind = str(event.get("kind") or "")
        value = str(event.get("value") or "")
        if kind == "genre" and value:
            st.session_state.pending_genre = value
        elif kind == "playlist" and value:
            st.session_state.pending_menu_playlist = value
    st.rerun()


def for_player(item):
    if not item:
        return None
    keep = (
        "id", "title", "creator", "source_label", "license", "page",
        "stream_url", "playback", "spotify_id", "video_start", "video_end",
    )
    out = {}
    for key in keep:
        value = item.get(key)
        if value not in (None, ""):
            out[key] = value
    out["id"] = str(item.get("id") or "")
    out["stream_url"] = item.get("stream_url") or ""
    out["playback"] = item.get("playback") or "stream"
    out["title"] = item.get("title") or "Untitled"
    return out


def upcoming_item(slot: str, current):
    item = st.session_state.get(slot)
    if not item:
        return None
    # A later vibe can reuse the same picture or song. Still send it so that
    # vibe can buffer and restart that file when it begins.
    if (
        current
        and str(item.get("id") or "") == str(current.get("id") or "")
        and not st.session_state.get("vibe_playing")
    ):
        return None
    if "video" in slot and st.session_state.picture_mode == "generated" and not st.session_state.get("vibe_playing"):
        return None
    if slot.startswith("next2") and not st.session_state.get("vibe_playing"):
        kind = slot_kind(slot)
        first = st.session_state.get(first_slot(kind)) or {}
        if first and str(item.get("id") or "") == str(first.get("id") or ""):
            return None
    return for_player(item)


@st.fragment(run_every=1.0)
def watch_prefetch() -> None:
    changed = adopt_opening() or adopt_buffers()
    ensure_opening()
    ensure_buffers()
    if changed:
        st.rerun()


def save_accounts() -> None:
    try:
        catalog.update_settings({
            "pexels_key": st.session_state.form_pexels,
            "pixabay_key": st.session_state.form_pixabay,
            "jamendo_id": st.session_state.form_jamendo,
            "spotify_client_id": st.session_state.form_spotify,
        })
        st.session_state.status = "Keys saved in this app's data folder."
    except catalog.ProviderError as exc:
        st.session_state.status = str(exc)


def save_playlist() -> None:
    try:
        catalog.update_settings({
            "spotify_playlist_id": st.session_state.form_playlist,
            "spotify_playlist_name": "",
        })
        cfg = catalog.load_config()
        st.session_state.pending_playlist = cfg.get("spotify_playlist_id") or ""
        st.session_state.status = "Playlist saved."
        st.session_state.want_playlist = True
        st.rerun()
    except catalog.ProviderError as exc:
        st.session_state.status = str(exc)


def main() -> None:
    st.set_page_config(page_title="HipnoToad", page_icon="🐸", layout="wide", initial_sidebar_state="expanded")
    st.markdown(
        """
        <style>
          .block-container { max-width: 100%; padding-top: 1.1rem; padding-bottom: 0.6rem; }
          [data-testid="stHeader"] { background: transparent; }
          iframe { border: 0; border-radius: 12px; }
          a.donate-logo img { width: 75%; margin: 0 auto; border-radius: 10px; display: block; }
          a.donate-logo:hover img { outline: 2px solid #e2a04a; outline-offset: 2px; }
          .toad-brand { text-align: center; margin: 0.15rem 0 0.7rem; }
          .toad-brand img { width: 84px; height: auto; display: block; margin: 0 auto 0.4rem; border-radius: 10px; }
          .toad-brand h2 { text-align: center; margin: 0; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    ensure_state()
    try:
        if vibe_file().exists():
            load_vibe_entries()
    except ValueError:
        pass
    if st.session_state.risk_declined:
        st.markdown("## HipnoToad")
        st.info("Closed. You can close this tab.")
        st.stop()
    player_slot = st.container()
    take_pending_music()
    sync_buffer_signature()
    if st.session_state.pop("want_style_song", False) and not st.session_state.get("vibe_playing"):
        fetch("audio")
    adopt_opening()
    adopt_buffers()
    ensure_opening()
    apply_secrets()
    catalog.set_base_url(app_url())
    handle_spotify_return()
    if st.session_state.pop("want_playlist", False):
        st.session_state.soundtrack = "playlist"
        playlist_item()
    if "pending_playlist" in st.session_state:
        st.session_state.form_playlist = st.session_state.pop("pending_playlist")

    genres = dict(catalog.GENRES)
    pictures = list(catalog.PICTURES)
    picture_names = {row[0]: row[1] for row in pictures}
    picture_blurbs = {row[0]: row[2] for row in pictures}
    sources = catalog.SOURCES
    source_label = {row["id"]: row["label"] for row in sources}
    video_ids = [row["id"] for row in sources if row["kind"] == "video" and row["selectable"]]
    audio_ids = [row["id"] for row in sources if row["kind"] == "audio" and row["selectable"]]

    with st.sidebar:
        toad = base64.b64encode(TOAD_PATH.read_bytes()).decode("ascii")
        st.markdown(
            f'<div class="toad-brand"><img src="data:image/jpeg;base64,{toad}" alt="HipnoToad"><h2>HipnoToad</h2></div>',
            unsafe_allow_html=True,
        )
        logo = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
        st.markdown(
            f'<a class="donate-logo" href="{DONATE_URL}" target="_blank" rel="noopener noreferrer">'
            f'<img src="data:image/jpeg;base64,{logo}" alt="AI Upscale"></a>',
            unsafe_allow_html=True,
        )
        if st.button("Play vibes", use_container_width=True):
            start_vibes()
            st.rerun()
        with st.expander("Vibe files", expanded=False):
            vibe_path = vibe_file()
            st.caption(f"Saved vibes stay in {vibe_path}.")
            st.caption("Save vibe file copies that file to your Downloads folder so you can share it.")
            st.caption("Each saved vibe also keeps the sensory level, the audio and visual settings, and the clip start time.")
            if st.button("Save vibe file", use_container_width=True):
                try:
                    saved = share_vibe_file()
                except ValueError as exc:
                    st.session_state.status = str(exc)
                except OSError as exc:
                    st.session_state.status = f"Could not save the vibe file: {exc}"
                else:
                    st.session_state.status = f"Saved vibe file to {saved}. You can share that file."
                st.rerun()
            if vibe_path.exists():
                st.download_button(
                    "Download vibe file",
                    data=vibe_path.read_bytes(),
                    file_name="HipnoToad-vibes.json",
                    mime="application/json",
                    use_container_width=True,
                )
            else:
                st.caption("Press Save vibe while a picture is playing, then save the file to share it.")
            uploaded = st.file_uploader("Load vibe file", type=["json"], key="vibe_upload")
            if uploaded is not None and st.button("Use this vibe file", use_container_width=True):
                try:
                    entries = load_vibe_entries(uploaded.getvalue())
                except ValueError as exc:
                    st.session_state.status = str(exc)
                else:
                    write_vibe_entries(entries)
                    st.session_state.status = f"Loaded {len(entries)} vibes from {uploaded.name}."
                    st.rerun()

        video = st.session_state.video or {}
        audio = st.session_state.audio or {}
        st.markdown("**Picture**")
        st.write(video.get("title") or "Nothing yet")
        if video.get("page"):
            st.caption(f"{video.get('source_label') or ''} · [source]({video['page']})")
        st.markdown("**Music**")
        st.write(audio.get("title") or "Nothing yet")
        if audio.get("page"):
            st.caption(f"{audio.get('source_label') or ''} · [source]({audio['page']})")
        if st.session_state.status:
            st.warning(st.session_state.status)

        st.selectbox(
            "Sensory level",
            [row[0] for row in SENSORY],
            format_func=lambda item: dict(SENSORY)[item],
            key="sensory_level",
        )
        st.checkbox("Show picture with sensory", key="sensory_show_video")
        slider_was_on = bool(st.session_state.get("sensory_opacity_slider_on"))
        if st.session_state.sensory_show_video:
            # Streamlit writes 100 into the slider key when the slider comes back.
            # The saved value is the one the user last set.
            if not slider_was_on:
                st.session_state.sensory_video_opacity = int(
                    st.session_state.get("sensory_video_opacity_saved", 50)
                )
            fade_now = sensory_opacity_now()
            st.slider(
                "Video transparency",
                0,
                100,
                value=fade_now,
                key="sensory_video_opacity",
                help="Higher lets more of the picture show through the sensory effect.",
            )
            st.session_state.sensory_video_opacity_saved = sensory_opacity_now()
            st.session_state.sensory_opacity_slider_on = True
        else:
            if slider_was_on and "sensory_video_opacity" in st.session_state:
                st.session_state.sensory_video_opacity_saved = sensory_opacity_now()
            st.session_state.sensory_opacity_slider_on = False
        st.caption(
            "Each sensory level loads its own Winamp and picture-effect defaults. "
            "Level 1 starts with Supernova and Psychedelic. Level 2 starts with Prism. "
            "Level 3 starts with Invert pulse. Levels 4–5 start with Psychedelic. "
            "Levels 2–5 start with the picture showing and video transparency 50. "
            "Picture sound starts at 0. "
            "Level 6 is flicker only (~10 Hz), with the picture off."
        )

        with st.expander("Video", expanded=False):
            st.selectbox("Picture", list(picture_names), format_func=lambda item: picture_names[item], key="picture_mode")
            st.caption(picture_blurbs.get(st.session_state.picture_mode, ""))
            if st.session_state.picture_mode == "folder":
                current_folder = str(catalog.load_config().get("movie_folder") or "")
                if st.button("Choose folder", use_container_width=True):
                    chosen = choose_movie_folder()
                    if chosen:
                        save_movie_folder(chosen)
                        st.session_state.status = f"Playing clips from {chosen}."
                        st.rerun()
                typed = st.text_input("Folder path", value=current_folder)
                if typed.strip() and typed.strip() != current_folder:
                    folder = Path(typed.strip()).expanduser()
                    if folder.is_dir():
                        save_movie_folder(str(folder))
                        st.session_state.status = f"Playing clips from {folder}."
                        st.rerun()
                    else:
                        st.caption("That folder was not found.")
                elif current_folder:
                    st.caption(current_folder)
            st.selectbox("Length", [row[0] for row in CLIPS], format_func=lambda item: dict(CLIPS)[item], key="clip")
            st.selectbox("Winamp overlay", list(dict(VISUALS)), format_func=lambda item: dict(VISUALS)[item], key="visual")
            st.slider("Overlay strength", 0, 100, key="visual_amount")
            st.selectbox("Picture effect", list(dict(TRIPS)), format_func=lambda item: dict(TRIPS)[item], key="trip")
            st.slider("Effect speed", 0, 100, key="trip_speed")
            st.checkbox(
                "Colorize black-and-white clips",
                key="trip_colorize_bw",
                help="Adds a sepia base so hue effects show on grayscale film.",
            )
            st.slider("Picture sound", 0, 100, key="picture_volume")
            st.checkbox("Next picture when the clip ends", key="auto_video")
            st.multiselect(
                "Picture sources",
                video_ids,
                format_func=lambda item: source_label.get(item, item),
                key="video_sources",
            )
            st.caption(
                "Early pictures and Openverse play with no account. "
                "Pexels and Pixabay stay quiet until a free key is saved."
            )

        with st.expander("Audio", expanded=False):
            st.selectbox("Music style", list(genres), format_func=lambda item: genres[item], key="genre")
            st.text_input("Or type one", max_chars=40, placeholder="klezmer, piano…", key="custom")
            st.selectbox("Soundtrack", list(dict(SOUNDTRACKS)), format_func=lambda item: dict(SOUNDTRACKS)[item], key="soundtrack")
            st.slider("Music", 0, 100, key="music_volume")
            st.checkbox("Next song when the track ends", key="auto_audio")
            st.multiselect(
                "Music sources",
                audio_ids,
                format_func=lambda item: source_label.get(item, item),
                key="audio_sources",
            )
            st.caption(
                "The Free Music Archive and SomaFM play with no account. "
                "Jamendo stays quiet until a free key is saved. "
                "Amazon Music has no playback API for outside apps."
            )

        with st.expander("Accounts"):
            cfg = catalog.load_config()
            who = cfg.get("spotify_name") or ""
            if cfg.get("spotify_refresh"):
                st.caption("Spotify is connected" + (f" as {who}." if who else "."))
            else:
                st.caption("Spotify is not connected. A playlist link still plays in the Spotify bar.")
            if st.session_state.oauth_note:
                st.info(st.session_state.oauth_note)
            st.text_input("Pexels API key", key="form_pexels")
            st.text_input("Pixabay API key", key="form_pixabay")
            st.text_input("Jamendo client id", key="form_jamendo")
            st.text_input("Spotify Client ID", key="form_spotify", help="32 letters and numbers from developer.spotify.com/dashboard.")
            if st.button("Save keys"):
                save_accounts()
            redirect = catalog.REDIRECT_URI
            st.caption("Spotify redirect URI")
            st.code(redirect, language=None)
            st.caption("Add that address in the Spotify dashboard, then save the Client ID and sync.")
            try:
                login = catalog.spotify_login_url()
            except catalog.ProviderError as exc:
                login = ""
                st.caption(str(exc))
            if login:
                st.link_button("Sync Spotify", login)
            if cfg.get("spotify_refresh") and st.button("Disconnect Spotify"):
                catalog.update_settings({"spotify_disconnect": True})
                st.session_state.oauth_note = "Spotify is disconnected."
                st.rerun()
            st.text_input("Playlist link or id", key="form_playlist", placeholder="https://open.spotify.com/playlist/...")
            if st.button("Use this playlist"):
                save_playlist()
            if cfg.get("spotify_refresh") and st.button("Load my playlists"):
                try:
                    with st.spinner("Loading playlists…"):
                        st.session_state.playlists = catalog.spotify_playlists()
                        st.session_state.playlists_loaded = True
                except catalog.ProviderError as exc:
                    st.session_state.status = str(exc)
            playlists = st.session_state.playlists or []
            if playlists:
                by_id = {row["id"]: row for row in playlists}
                choice_id = st.selectbox(
                    "Your playlists",
                    list(by_id),
                    format_func=lambda item: f"{by_id[item]['name']} ({by_id[item]['tracks']})",
                )
                if st.button("Play this playlist"):
                    catalog.update_settings({
                        "spotify_playlist_id": choice_id,
                        "spotify_playlist_name": by_id[choice_id]["name"],
                    })
                    st.session_state.pending_playlist = choice_id
                    st.session_state.want_playlist = True
                    st.session_state.status = "Playlist saved."
                    st.rerun()

    watch_prefetch()
    with player_slot:
        event = PLAYER(
            video=for_player(st.session_state.video),
            audio=for_player(st.session_state.audio),
            upcomingVideo=upcoming_item("next_video", st.session_state.video),
            upcomingVideo2=upcoming_item("next2_video", st.session_state.video),
            upcomingAudio=upcoming_item("next_audio", st.session_state.audio),
            upcomingAudio2=upcoming_item("next2_audio", st.session_state.audio),
            vibePlay=bool(st.session_state.vibe_playing),
            pictureMode=st.session_state.picture_mode,
            soundtrack=st.session_state.soundtrack,
            clip=int(st.session_state.clip or 0),
            visual=st.session_state.visual,
            visualAmount=float(st.session_state.visual_amount) / 100.0,
            trip=st.session_state.trip,
            tripSpeed=float(st.session_state.trip_speed) / 100.0,
            tripColorizeBw=bool(st.session_state.trip_colorize_bw),
            sensoryLevel=int(st.session_state.sensory_level or 1),
            sensoryShowVideo=bool(st.session_state.sensory_show_video) and int(st.session_state.sensory_level or 1) < 6,
            sensoryVideoOpacity=sensory_opacity_now() / 100.0,
            riskAccepted=bool(st.session_state.risk_accepted),
            musicVolume=float(st.session_state.music_volume) / 100.0,
            pictureVolume=float(st.session_state.picture_volume) / 100.0,
            autoVideo=bool(st.session_state.auto_video),
            autoAudio=bool(st.session_state.auto_audio),
            error=st.session_state.status or "",
            seq=int(st.session_state.seq or 0),
            started=bool(st.session_state.started),
            musicMenu=music_menu(),
            sensoryMenu=sensory_menu(),
            key="hipnotoad_player",
            default=None,
        )
    handle_player(event)


main()
