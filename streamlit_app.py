"""HipnoToad — a picture with a separate soundtrack, hosted on Streamlit.

Run locally:  streamlit run streamlit_app.py
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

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
    ("corona", "Supernova"),
    ("spiral", "Helix"),
    ("dots", "Dot plane"),
    ("grid", "Floor grid"),
    ("warp", "Star warp"),
    ("cubes", "Cube field"),
    ("rings", "Orbit rings"),
]
TRIPS = [
    ("off", "Picture clean"),
    ("hue", "Hue drift"),
    ("melt", "Color melt"),
    ("warp", "Liquid warp"),
    ("trip", "Psychedelic"),
    ("neon", "Neon"),
    ("invert", "Invert pulse"),
    ("prism", "Prism"),
    ("kaleido", "Kaleidoscope"),
    ("bloom", "Bloom"),
]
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
    if "video_sources" not in st.session_state:
        st.session_state.video_sources = [
            row["id"] for row in sources if row["kind"] == "video" and row["default_on"]
        ]
    if "audio_sources" not in st.session_state:
        st.session_state.audio_sources = [
            row["id"] for row in sources if row["kind"] == "audio" and row["default_on"]
        ]
    defaults = {
        "genre": "electronic",
        "custom": "",
        "picture_mode": "mix",
        "clip": 60,
        "soundtrack": "free",
        "visual": "corona",
        "visual_amount": 100,
        "trip": "trip",
        "trip_speed": 44,
        "music_volume": 85,
        "picture_volume": 0,
        "auto_video": True,
        "auto_audio": True,
        "video": None,
        "audio": None,
        "video_error": "",
        "audio_error": "",
        "status": "",
        "recent": [],
        "seq": 0,
        "handled_tick": 0,
        "error_strikes": 0,
        "playlists": [],
        "oauth_note": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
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


def take(kind: str, audio_sources: list[str] | None = None) -> None:
    chosen = list(st.session_state.audio_sources if audio_sources is None else audio_sources)
    query = pick_query(kind, chosen)
    try:
        status, payload = catalog.do_pick(query)
    except Exception as exc:
        status, payload = 502, {"error": str(exc)}
    item = payload.get(kind)
    error_key = "video_error" if kind == "video" else "audio_error"
    state_key = "video" if kind == "video" else "audio"
    if status == 200 and item:
        if kind == "audio" and item.get("playback") == "spotify":
            uri = str(item.get("spotify_uri") or item.get("id") or "")
            item = dict(item)
            item["spotify_id"] = uri.split(":")[-1]
        st.session_state[state_key] = item
        st.session_state[error_key] = ""
        remember(item)
        return
    st.session_state[error_key] = payload.get("error") or payload.get(error_key) or "Nothing playable came back."


def fetch(kind: str) -> None:
    st.session_state.seq = int(st.session_state.seq or 0) + 1
    soundtrack = st.session_state.soundtrack
    if kind in ("video", "both"):
        if st.session_state.picture_mode == "generated":
            st.session_state.video = generated_item()
            st.session_state.video_error = ""
        else:
            with st.spinner("Finding a picture…"):
                take("video")
    if kind in ("audio", "both"):
        if soundtrack in ("none", "movie"):
            st.session_state.audio = None
            st.session_state.audio_error = ""
        elif soundtrack == "playlist":
            playlist_item()
        elif soundtrack == "spotify-random":
            with st.spinner("Finding a Spotify song…"):
                take("audio", ["spotify"])
        else:
            free = [row for row in st.session_state.audio_sources if row != "spotify"]
            with st.spinner("Finding a song…"):
                take("audio", free or list(st.session_state.audio_sources))
    notes = [st.session_state.video_error, st.session_state.audio_error]
    st.session_state.status = " · ".join(note for note in notes if note)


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
            st.session_state.seq = int(st.session_state.seq or 0) + 1
            st.rerun()
    else:
        st.session_state.error_strikes = 0
    if action == "start":
        fetch("both")
    elif action == "next-video":
        fetch("video")
    elif action == "next-audio":
        if st.session_state.soundtrack == "playlist":
            st.session_state.seq = int(st.session_state.seq or 0) + 1
            st.session_state.status = "Skip from the Spotify bar. The playlist keeps playing under the picture."
        elif st.session_state.soundtrack in ("none", "movie"):
            st.session_state.seq = int(st.session_state.seq or 0) + 1
        else:
            fetch("audio")
    elif action == "new-pair":
        fetch("both")
    st.rerun()


def for_player(item):
    if not item:
        return None
    keep = (
        "id", "title", "creator", "source_label", "license", "page",
        "stream_url", "playback", "spotify_id",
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
          a.donate-logo img { width: 100%; border-radius: 10px; display: block; }
          a.donate-logo:hover img { outline: 2px solid #e2a04a; outline-offset: 2px; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    ensure_state()
    apply_secrets()
    catalog.set_base_url(app_url())
    handle_spotify_return()
    if st.session_state.pop("want_playlist", False):
        st.session_state.soundtrack = "playlist"
        playlist_item()
    if "pending_playlist" in st.session_state:
        st.session_state.form_playlist = st.session_state.pop("pending_playlist")

    genres = dict(catalog.GENRES)
    pictures = [row for row in catalog.PICTURES if row[0] != "folder"]
    picture_names = {row[0]: row[1] for row in pictures}
    picture_blurbs = {row[0]: row[2] for row in pictures}
    sources = catalog.SOURCES
    source_label = {row["id"]: row["label"] for row in sources}
    video_ids = [row["id"] for row in sources if row["kind"] == "video" and row["selectable"]]
    audio_ids = [row["id"] for row in sources if row["kind"] == "audio" and row["selectable"]]

    with st.sidebar:
        mark, name = st.columns([1, 3], vertical_alignment="center")
        mark.image(str(TOAD_PATH), width=84)
        name.markdown("## HipnoToad")
        st.caption("The picture and the song are chosen separately. The overlay sits on the picture.")
        logo = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
        st.markdown(
            f'<a class="donate-logo" href="{DONATE_URL}" target="_blank" rel="noopener noreferrer">'
            f'<img src="data:image/jpeg;base64,{logo}" alt="AI Upscale"></a>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        if c1.button("Find a reel", type="primary", use_container_width=True):
            fetch("both")
        if c2.button("New pair", use_container_width=True):
            fetch("both")
        n1, n2 = st.columns(2)
        if n1.button("Next picture", use_container_width=True):
            fetch("video")
        if n2.button("Next song", use_container_width=True):
            fetch("audio")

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

        st.selectbox("Music style", list(genres), format_func=lambda item: genres[item], key="genre")
        st.text_input("Or type one", max_chars=40, placeholder="klezmer, piano…", key="custom")
        st.selectbox("Soundtrack", list(dict(SOUNDTRACKS)), format_func=lambda item: dict(SOUNDTRACKS)[item], key="soundtrack")
        st.selectbox("Picture", list(picture_names), format_func=lambda item: picture_names[item], key="picture_mode")
        st.caption(picture_blurbs.get(st.session_state.picture_mode, ""))
        st.selectbox("Length", [row[0] for row in CLIPS], format_func=lambda item: dict(CLIPS)[item], key="clip")
        st.selectbox("Winamp overlay", list(dict(VISUALS)), format_func=lambda item: dict(VISUALS)[item], key="visual")
        st.slider("Overlay strength", 0, 100, key="visual_amount")
        st.selectbox("Picture effect", list(dict(TRIPS)), format_func=lambda item: dict(TRIPS)[item], key="trip")
        st.slider("Effect speed", 0, 100, key="trip_speed")
        st.slider("Music", 0, 100, key="music_volume")
        st.slider("Picture sound", 0, 100, key="picture_volume")
        st.checkbox("Next picture when the clip ends", key="auto_video")
        st.checkbox("Next song when the track ends", key="auto_audio")

        with st.expander("Sources"):
            st.multiselect(
                "Picture sources",
                video_ids,
                format_func=lambda item: source_label.get(item, item),
                key="video_sources",
            )
            st.multiselect(
                "Music sources",
                audio_ids,
                format_func=lambda item: source_label.get(item, item),
                key="audio_sources",
            )
            st.caption("Pexels, Pixabay, and Jamendo stay quiet until a free key is saved. Amazon Music has no playback API for outside apps.")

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

        with st.expander("Host this app"):
            st.markdown(
                "1. Push this folder to GitHub.\n"
                "2. At [share.streamlit.io](https://share.streamlit.io), deploy `streamlit_app.py`.\n"
                "3. Put API keys in the app's Secrets using `.streamlit/secrets.toml.example`.\n"
                "4. Copy the app address into the Spotify dashboard as the redirect URI, then Sync Spotify.\n\n"
                "Pictures come from Prelinger, the Internet Archive, NASA, the Library of Congress, "
                "Wikimedia, and the other sources you leave on. Songs come from netlabels, early records, "
                "Audius, ccMixter, and Wikimedia. Local movie folders stay on the desktop player."
            )

    event = PLAYER(
        video=for_player(st.session_state.video),
        audio=for_player(st.session_state.audio),
        pictureMode=st.session_state.picture_mode,
        soundtrack=st.session_state.soundtrack,
        clip=int(st.session_state.clip or 0),
        visual=st.session_state.visual,
        visualAmount=float(st.session_state.visual_amount) / 100.0,
        trip=st.session_state.trip,
        tripSpeed=float(st.session_state.trip_speed) / 100.0,
        musicVolume=float(st.session_state.music_volume) / 100.0,
        pictureVolume=float(st.session_state.picture_volume) / 100.0,
        autoVideo=bool(st.session_state.auto_video),
        autoAudio=bool(st.session_state.auto_audio),
        error=st.session_state.status or "",
        seq=int(st.session_state.seq or 0),
        key="hipnotoad_player",
        default=None,
    )
    handle_player(event)


main()
