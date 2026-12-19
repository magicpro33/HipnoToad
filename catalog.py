#!/usr/bin/env python3
"""HipnoToad catalog — finds an open picture and a separate soundtrack.

The Streamlit app calls these pickers. Pictures and songs come from
public-domain and Creative Commons catalogs. Spotify can be connected with
your own developer app. Amazon Music has no public playback API; the slot
is kept so it can be filled in later.
"""

from __future__ import annotations

import base64
import hashlib
import html
import ipaddress
import json
import os
import random
import re
import secrets
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "HipnoToad/1.0 (streamlit player; +https://archive.org/details)"
APP_DIR = Path(__file__).resolve().parent / "data"
CONFIG_PATH = APP_DIR / "config.json"
REDIRECT_URI = "http://localhost:8501/"


def set_base_url(url: str) -> None:
    """Point Spotify's redirect at this Streamlit app."""
    global REDIRECT_URI
    clean = (url or "").split("#", 1)[0].split("?", 1)[0].strip()
    if not clean:
        return
    if not clean.endswith("/"):
        clean += "/"
    REDIRECT_URI = clean
    for row in SOURCES:
        if row["id"] == "spotify":
            row["blurb"] = (
                "A Spotify playlist or random Spotify songs. Full tracks need Premium. "
                "Redirect URI: " + REDIRECT_URI
            )


SPOTIFY_SCOPES = (
    "streaming user-read-email user-read-private user-modify-playback-state "
    "user-read-playback-state playlist-read-private playlist-read-collaborative"
)

GENRES = [
    ("anything", "Anything"),
    ("70s", "70s"),
    ("80s", "80s"),
    ("90s", "90s"),
    ("2000s", "2000s"),
    ("ambient", "Ambient"),
    ("blues", "Blues"),
    ("classical", "Classical"),
    ("country", "Country"),
    ("electronic", "Electronic"),
    ("experimental", "Experimental"),
    ("folk", "Folk"),
    ("funk", "Funk & soul"),
    ("hiphop", "Hip-hop"),
    ("jazz", "Jazz"),
    ("latin", "Latin"),
    ("metal", "Metal"),
    ("pop", "Pop"),
    ("rap", "Rap"),
    ("reggae", "Reggae"),
    ("rock", "Rock"),
    ("soundtrack", "Soundtrack"),
    ("world", "World"),
]

# Release years for the decade choices. A track can also match by name,
# such as "80s" or "synthpop", when the catalog has no year.
DECADES = {
    "70s": (1970, 1979),
    "80s": (1980, 1989),
    "90s": (1990, 1999),
    "2000s": (2000, 2009),
}

TERMS = {
    "anything": [],
    "70s": ["70s", "1970s", "seventies", "disco"],
    "80s": ["80s", "1980s", "eighties", "synthpop", "synth-pop", "new wave"],
    "90s": ["90s", "1990s", "nineties", "grunge", "trip-hop", "trip hop"],
    "2000s": ["2000s", "noughties", "y2k"],
    "ambient": ["ambient", "drone"],
    "blues": ["blues"],
    "classical": ["classical"],
    "country": ["country", "americana"],
    "electronic": ["electronic", "electronica", "techno"],
    "experimental": ["experimental"],
    "folk": ["folk"],
    "funk": ["funk", "soul"],
    "hiphop": ["hip-hop", "hip hop"],
    "jazz": ["jazz"],
    "latin": ["latin"],
    "metal": ["metal"],
    "pop": ["pop"],
    "rap": ["rap", "rapper", "mc", "boom bap", "trap"],
    "reggae": ["reggae"],
    "rock": ["rock"],
    "soundtrack": ["soundtrack", "cinematic"],
    "world": ["world"],
}

AUDIUS_GENRE = {
    "ambient": "Ambient",
    "blues": "Blues",
    "classical": "Classical",
    "country": "Country",
    "electronic": "Electronic",
    "experimental": "Experimental",
    "folk": "Folk",
    "funk": "R&B/Soul",
    "hiphop": "Hip-Hop/Rap",
    "jazz": "Jazz",
    "latin": "Latin",
    "metal": "Metal",
    "pop": "Pop",
    "rap": "Hip-Hop/Rap",
    "reggae": "Reggae",
    "rock": "Rock",
    "soundtrack": "Soundtrack",
    "world": "World",
}

CC_TAGS = {
    "anything": ["instrumental", "acoustic", "electronic", "jazz", "ambient", "rock", "folk", "hip_hop"],
    "70s": ["70s", "disco", "seventies"],
    "80s": ["80s", "synthpop", "new_wave", "eighties"],
    "90s": ["90s", "grunge", "trip_hop", "nineties"],
    "2000s": ["2000s", "y2k"],
    "ambient": ["ambient"],
    "blues": ["blues"],
    "classical": ["classical"],
    "country": ["country", "acoustic"],
    "electronic": ["electronic"],
    "experimental": ["experimental"],
    "folk": ["folk"],
    "funk": ["funk"],
    "hiphop": ["hip_hop"],
    "jazz": ["jazz"],
    "latin": ["latin"],
    "metal": ["metal"],
    "pop": ["pop"],
    "rap": ["hip_hop", "rap"],
    "reggae": ["reggae"],
    "rock": ["rock"],
    "soundtrack": ["cinematic", "ambient"],
    "world": ["world"],
}

# Great 78 Project material fits these styles. Other styles skip it when a
# modern source is also turned on.
EARLY_GENRES = {"anything", "jazz", "blues", "classical", "folk", "country", "pop", "soundtrack", "world"}

PICTURES = [
    ("folder", "My movies", "Muted MP4 and MKV files from a folder on this computer."),
    ("mix", "Mixed reel", "Any picture source you have turned on."),
    ("shorts", "Shorts & clips", "Prelinger films, silent pictures, Commons clips, newsreels, and stock if you added a key."),
    ("movies", "Open movies", "Openly licensed films, government films, silent pictures, and Archive films from 1912–1965."),
    ("space", "Space & earth", "NASA public-domain footage."),
    ("generated", "Generated visuals", "A picture drawn in the player. It follows the music and is not an overlay."),
]

# Bump this when new free sources should turn on for an existing setup.
VIDEO_CATALOG = 4

SOURCES = [
    {
        "id": "prelinger",
        "kind": "video",
        "tier": "free",
        "label": "Prelinger Archives",
        "blurb": "Public-domain shorts, ads, classroom films, and home movies.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "ia_open",
        "kind": "video",
        "tier": "free",
        "label": "Open Archive films",
        "blurb": "Archive films and footage from 1912–1965 with a Creative Commons or public-domain license.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "ia_licensed",
        "kind": "video",
        "tier": "free",
        "label": "Openly licensed films",
        "blurb": "Archive films of any year that carry a Creative Commons or public-domain license. Uploads without that license are skipped.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "fedflix",
        "kind": "video",
        "tier": "free",
        "label": "US government films",
        "blurb": "Public-domain government films from the FedFlix collection.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "newsreels",
        "kind": "video",
        "tier": "free",
        "label": "Newsreels",
        "blurb": "Public-domain Universal Newsreels.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "loc",
        "kind": "video",
        "tier": "free",
        "label": "Library of Congress",
        "blurb": "Films from 1890–1930. In the US those published works are in the public domain.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "nasa",
        "kind": "video",
        "tier": "free",
        "label": "NASA",
        "blurb": "Public-domain space, earth, and aircraft footage.",
        "default_on": False,
        "selectable": True,
    },
    {
        "id": "commons_video",
        "kind": "video",
        "tier": "free",
        "label": "Wikimedia Commons",
        "blurb": "Freely licensed clips: nature, cities, dance, animation, and more.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "early_films",
        "kind": "video",
        "tier": "free",
        "label": "Early pictures",
        "blurb": "Silent films and cartoons published by 1930. In the US those published works are in the public domain. No account.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "pexels",
        "kind": "video",
        "tier": "free",
        "label": "Pexels",
        "blurb": "Free stock clips. Needs a free API key from pexels.com/api.",
        "default_on": False,
        "selectable": True,
        "setting": "pexels_key",
    },
    {
        "id": "pixabay",
        "kind": "video",
        "tier": "free",
        "label": "Pixabay",
        "blurb": "Free stock clips. Needs a free API key from pixabay.com/api/docs.",
        "default_on": False,
        "selectable": True,
        "setting": "pixabay_key",
    },
    {
        "id": "netlabels",
        "kind": "audio",
        "tier": "free",
        "label": "Netlabels",
        "blurb": "Creative Commons albums on the Internet Archive. Strongest for electronic, ambient, rock, and experimental.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "ia_78",
        "kind": "audio",
        "tier": "free",
        "label": "Early records (78s)",
        "blurb": "Public-domain singles from the Great 78 Project. Used for jazz, blues, classical, folk, country, pop, soundtrack, world, and Anything.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "audius",
        "kind": "audio",
        "tier": "free",
        "label": "Audius",
        "blurb": "Artist-uploaded music streamed through Audius's public API.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "ccmixter",
        "kind": "audio",
        "tier": "free",
        "label": "ccMixter",
        "blurb": "Creative Commons tracks and instrumentals.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "commons_audio",
        "kind": "audio",
        "tier": "free",
        "label": "Wikimedia audio",
        "blurb": "Freely licensed recordings, especially classical and traditional music.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "openverse",
        "kind": "audio",
        "tier": "free",
        "label": "Openverse",
        "blurb": "Creative Commons and public-domain tracks from Openverse, including Jamendo. No account.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "fma",
        "kind": "audio",
        "tier": "free",
        "label": "Free Music Archive",
        "blurb": "Creative Commons songs from the Free Music Archive mirror. No account.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "somafm",
        "kind": "audio",
        "tier": "free",
        "label": "SomaFM",
        "blurb": "Free genre stations from SomaFM. A station keeps playing until the next song. No account.",
        "default_on": True,
        "selectable": True,
    },
    {
        "id": "jamendo",
        "kind": "audio",
        "tier": "free",
        "label": "Jamendo",
        "blurb": "Creative Commons music with real genre search. Needs a free client id from devportal.jamendo.com.",
        "default_on": False,
        "selectable": True,
        "setting": "jamendo_id",
    },
    {
        "id": "spotify",
        "kind": "audio",
        "tier": "paid",
        "label": "Spotify",
        "blurb": "A Spotify playlist or random Spotify songs. Full tracks need Premium. Redirect URI: " + REDIRECT_URI,
        "default_on": False,
        "selectable": True,
        "setting": "spotify",
    },
    {
        "id": "amazon",
        "kind": "audio",
        "tier": "paid",
        "label": "Amazon Music",
        "blurb": "Amazon Music does not publish a playback API, so an outside app cannot stream its catalog. The slot stays here for when that changes. Use Spotify if you want a paid library.",
        "default_on": False,
        "selectable": False,
    },
]

PICTURE_POOLS = {
    "folder": [],
    "mix": None,
    "shorts": ["prelinger", "commons_video", "newsreels", "loc", "early_films", "pexels", "pixabay"],
    "movies": ["ia_open", "ia_licensed", "fedflix", "early_films"],
    "space": ["nasa"],
    "generated": [],
}

MEDICAL = re.compile(
    r"\b(surger(?:y|ies|ical)|surgeons?|operating room|operating theatre|"
    r"medical|medicine|hospitals?|clinical|clinics?|"
    r"anatom(?:y|ical)|autopsy|dissect(?:ion|ing)|"
    r"radiolog(?:y|ical)|emergency department|"
    r"appendectom\w*|amputat\w*|obstetric\w*|childbirth|"
    r"cadavers?|patholog\w*|first aid|blood transfusion|"
    r"dent(?:al|ist|istry)|venereal|syphilis)\b",
    re.I,
)
MEDICAL_Q = (
    "AND NOT (title:(surgery OR surgical OR surgeon OR medical OR medicine OR hospital "
    "OR anatomy OR autopsy OR clinical OR radiology OR amputation OR obstetric OR cadaver OR dental) "
    "OR subject:(surgery OR surgical OR medical OR medicine OR hospital OR anatomy OR autopsy))"
)
PRELINGER_Q = 'mediatype:movies AND collection:prelinger AND format:"h.264" ' + MEDICAL_Q
LICENSE_Q = (
    '(licenseurl:*creativecommons.org* OR licenseurl:*publicdomain* OR licenseurl:*public-domain*)'
)
OPEN_Q = (
    'mediatype:movies AND format:"h.264" AND downloads:[15 TO *] AND year:[1912 TO 1965] '
    f"AND {LICENSE_Q} "
    'AND NOT title:(VHS OR DVD OR "blu-ray" OR radio OR podcast OR hearing OR sermon OR Nielsen OR Season OR livestream) '
    + MEDICAL_Q
)
LICENSED_Q = (
    'mediatype:movies AND format:"h.264" AND downloads:[8 TO *] '
    f"AND {LICENSE_Q} "
    'AND NOT title:(VHS OR DVD OR "blu-ray" OR radio OR podcast OR hearing OR sermon OR Nielsen OR Season OR livestream OR newsbreak) '
    + MEDICAL_Q
)
FEDFLIX_Q = 'collection:FedFlix AND mediatype:movies AND format:"h.264" ' + MEDICAL_Q
NEWSREEL_Q = 'collection:universal_newsreels AND mediatype:movies AND format:"h.264" ' + MEDICAL_Q
LICENSED_YEARS = [
    (1890, 1929), (1930, 1945), (1946, 1959), (1960, 1972), (1973, 1985),
    (1986, 1995), (1996, 2004), (2005, 2012), (2013, 2018), (2019, 2026),
]
NETLABEL_Q = "mediatype:audio AND collection:netlabels AND format:MP3"
SEVENTY_EIGHT_Q = "mediatype:audio AND collection:georgeblood AND format:MP3"
EARLY_FILM_Q = (
    'mediatype:movies AND format:"h.264" AND year:[1890 TO 1930] '
    "AND collection:(animationandcartoons OR vintage_cartoons OR silent_films) "
    'AND NOT title:(VHS OR DVD OR radio OR podcast OR sermon OR livestream) '
    + MEDICAL_Q
)
FMA_Q = (
    "mediatype:audio AND collection:freemusicarchive AND format:MP3 "
    'AND NOT title:(podcast OR radio OR WFMU OR livestream OR sermon OR "live on" OR hearing)'
)
SOMA_HINTS = {
    "ambient": ("ambient", "drone", "space", "chill"),
    "electronic": ("electronic", "house", "techno", "ambient", "downtempo", "beat"),
    "experimental": ("experimental", "ambient", "drone"),
    "jazz": ("jazz", "lounge", "sonic"),
    "rock": ("rock", "metal", "indie", "alt"),
    "metal": ("metal",),
    "pop": ("pop", "indie"),
    "hiphop": ("hip", "hop", "beat", "urban"),
    "rap": ("rap", "hip", "hop", "beat", "urban"),
    "soundtrack": ("cinematic", "ambient", "space"),
    "world": ("world", "global", "folk"),
    "funk": ("funk", "soul", "groove"),
    "reggae": ("reggae", "dub"),
    "folk": ("folk", "acoustic"),
    "blues": ("blues", "lounge"),
    "country": ("americana", "folk", "country"),
    "latin": ("latin", "world"),
    "classical": ("classical", "symphony", "ambient"),
    "70s": ("70s", "1970", "seventies"),
    "80s": ("80s", "1980", "eighties"),
    "90s": ("90s", "1990", "nineties"),
    "2000s": ("2000s", "noughties"),
}

NASA_TOPICS = [
    "earth", "moon", "mars", "launch", "astronaut", "sun", "nebula",
    "hurricane", "aircraft", "ocean", "apollo", "galaxy", "aurora", "rover",
    "hubble", "jupiter", "saturn", "iss", "shuttle", "artemis", "webb",
    "comet", "asteroid", "eclipse", "volcano", "glacier", "lightning",
    "coral", "satellite", "orion", "voyager", "spacewalk", "landing",
    "wildfire", "ice", "cloud", "telescope", "station", "splashdown",
]
STOCK_TOPICS = ["nature", "city", "ocean", "night", "people", "aerial", "forest", "street", "desert", "rain"]
COMMONS_VIDEO_QUERIES = [
    "filetype:mp4",
    "filetype:webm",
    "filetype:video nature landscape",
    "filetype:video city street",
    "filetype:video ocean waves",
    "filetype:video dance",
    "filetype:video animals",
    "filetype:video animation",
    "filetype:video travel",
    "filetype:video concert",
    "filetype:video mountains",
    "filetype:video documentary",
    "filetype:video birds",
    "filetype:video train",
    "filetype:video airplane",
    "filetype:video underwater",
    "filetype:video snow",
    "filetype:video desert",
    "filetype:video waterfall",
    "filetype:video river",
    "filetype:video beach",
    "filetype:video sunset",
    "filetype:video night sky",
    "filetype:video timelapse",
    "filetype:video wildlife",
    "filetype:video insects",
    "filetype:video flowers",
    "filetype:video architecture",
    "filetype:video market",
    "filetype:video festival",
    "filetype:video parade",
    "filetype:video sports",
    "filetype:video bicycle",
    "filetype:video sailing",
    "filetype:video steam",
    "filetype:video fire",
    "filetype:video storm",
    "filetype:video farm",
    "filetype:video horse",
    "filetype:video fish",
    "filetype:video coral",
    "filetype:video museum",
    "filetype:video theater",
    "filetype:video orchestra",
    "filetype:video robot",
    "filetype:video science",
    "filetype:video historical",
    "filetype:video newsreel",
    "filetype:video silent film",
    "filetype:video cooking",
    "filetype:video street performance",
    "incategory:\"Videos of animals\"",
    "incategory:\"Videos of nature\"",
    "incategory:\"Videos of cities\"",
    "incategory:\"Timelapse videos\"",
    "incategory:\"Documentary videos\"",
    "incategory:\"Animated videos\"",
]

BAD_TITLE = re.compile(
    r"hearing|markup|congress|testimony|c-span|city council|board of supervisors|"
    r"sermon|webinar|zoom meeting|q\s*&\s*a session|press briefing",
    re.I,
)
JUNK_TITLE = re.compile(
    r"\.(mp4|mkv|avi|mov|webm|cf)\b|prueba|test upload|untitled|"
    r"\b(vhs|dvd|blu-?ray|nielsen|radio show|podcast|livestream)\b",
    re.I,
)
TAG_RE = re.compile(r"<[^>]+>")
OPEN_LICENSE = re.compile(r"creativecommons\.org|publicdomain|public-domain|public_domain", re.I)

AUDIUS_HOSTS = [
    "https://discoveryprovider.audius.co",
    "https://api.audius.co",
    "https://audius-discovery-1.altego.net",
]

_lock = threading.Lock()
_count_cache: dict[str, tuple[float, int]] = {}
_spotify_pending: dict[str, str] = {}
_spotify_token = {"access": "", "exp": 0.0}


class ProviderError(Exception):
    pass


def load_config() -> dict:
    defaults = {
        "pexels_key": "",
        "pixabay_key": "",
        "jamendo_id": "",
        "spotify_client_id": "",
        "spotify_refresh": "",
        "spotify_playlist_id": "",
        "spotify_playlist_name": "",
        "spotify_name": "",
        "spotify_product": "",
        "movie_folder": "",
        "player": {},
    }
    try:
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    for key in list(defaults):
        if key == "player":
            continue
        if saved.get(key):
            defaults[key] = saved[key]
    if isinstance(saved.get("player"), dict):
        defaults["player"] = saved["player"]
    return defaults


def save_config(cfg: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def medical_video(*parts) -> bool:
    return bool(MEDICAL.search(" ".join(as_str(part) for part in parts)))


def as_str(value) -> str:
    if isinstance(value, list):
        return ", ".join(str(v) for v in value if v)
    if value is None:
        return ""
    return str(value)


def strip_html(value: str) -> str:
    text = TAG_RE.sub(" ", value or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_seconds(value):
    if isinstance(value, list):
        value = value[0] if value else None
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    text = str(value).strip()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        num = float(text)
        return num if num > 0 else None
    parts = text.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return None
    seconds = 0.0
    for num in nums:
        seconds = seconds * 60 + num
    return seconds if seconds > 0 else None


def license_label(url: str) -> str:
    low = (url or "").lower()
    if "publicdomain" in low or "public-domain" in low or "public_domain" in low:
        return "Public domain"
    if "creativecommons.org" in low or "creativecommons" in low:
        if "by-nc" in low:
            return "Creative Commons BY-NC"
        return "Creative Commons"
    if not url:
        return "Open collection"
    return "Open license"


def get_bytes(url: str, headers=None, timeout=25, data=None) -> bytes:
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": UA, "Accept": "application/json, */*", **(headers or {})},
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        detail = re.sub(r"\s+", " ", exc.read(180).decode("utf-8", "replace")).strip()
        message = f"HTTP {exc.code}"
        if detail:
            message += " " + detail[:120]
        raise ProviderError(message) from exc
    except urllib.error.URLError as exc:
        raise ProviderError(f"Network error ({exc.reason})") from exc


def get_json(url: str, headers=None, timeout=25):
    raw = get_bytes(url, headers=headers, timeout=timeout)
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise ProviderError("A source returned something that was not JSON") from exc


def post_form(url: str, form: dict, timeout=25):
    data = urllib.parse.urlencode(form).encode()
    raw = get_bytes(
        url,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data=data,
        timeout=timeout,
    )
    return json.loads(raw.decode("utf-8", "replace"))


def ia_count(query: str) -> int:
    now = time.time()
    with _lock:
        cached = _count_cache.get(query)
        if cached and now - cached[0] < 600:
            return cached[1]
    url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
        {"q": query, "rows": "0", "output": "json"}
    )
    data = get_json(url, timeout=30)
    num = int(((data.get("response") or {}).get("numFound")) or 0)
    with _lock:
        _count_cache[query] = (now, num)
    return num


def ia_docs(query: str, fields: list[str], rows: int = 6) -> list[dict]:
    num = ia_count(query)
    if num <= 0:
        return []
    cap = min(num, 10000)
    start = 0 if cap <= rows else random.randint(0, cap - rows)
    params = [("q", query), ("output", "json"), ("rows", str(rows)), ("start", str(start))]
    for field in fields:
        params.append(("fl[]", field))
    url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
    data = get_json(url, timeout=30)
    return list((data.get("response") or {}).get("docs") or [])


def subject_clause(words: list[str]) -> str:
    safe = [w.replace('"', "") for w in words if w]
    if not safe:
        return ""
    # Archive stores several tags in one subject string ("Electronic; Ambient").
    # A subject:"electronic" phrase misses those, so search the words and then
    # keep a track only when the word is in its subject or title.
    parts = []
    for word in safe:
        parts.append(f'"{word}"' if " " in word else word)
    return "(" + " OR ".join(parts) + ")"


def choose_video_file(files: list[dict]):
    ranked = []
    for entry in files:
        name = entry.get("name") or ""
        low = name.lower()
        if not low.endswith(".mp4"):
            continue
        if str(entry.get("private") or "").lower() == "true":
            continue
        if any(bit in low for bit in ("thumb", "spectrogram")):
            continue
        try:
            size = int(entry.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        if size and (size < 400_000 or size > 900_000_000):
            continue
        try:
            height = int(float(entry.get("height") or 0))
        except (TypeError, ValueError):
            height = 0
        score = 0
        if 360 <= height <= 720:
            score += 50
        elif height > 720:
            score += 12
        else:
            score += 20
        if 8_000_000 <= size <= 80_000_000:
            score += 30
        elif 0 < size < 8_000_000:
            score += 18
        elif size:
            score += 6
        if "512kb" in low:
            score += 8
        fmt = (entry.get("format") or "").lower()
        origin = (entry.get("source") or "").lower()
        if origin == "derivative":
            score += 40
        elif origin == "original":
            score -= 15
        if "h.264" in fmt or "h264" in fmt or "avc" in fmt:
            score += 30
        if any(bad in fmt or bad in low for bad in ("hevc", "h.265", "h265", "mpeg2", "mpeg-2")):
            score -= 80
        ranked.append((score, size or 10**12, name, parse_seconds(entry.get("length"))))
    if not ranked:
        return None
    ranked.sort(key=lambda row: (-row[0], row[1]))
    best = ranked[0]
    return best[2], best[3]


def choose_audio_file(files: list[dict]):
    ranked = []
    for entry in files:
        name = entry.get("name") or ""
        low = name.lower()
        if not low.endswith(".mp3"):
            continue
        if str(entry.get("private") or "").lower() == "true":
            continue
        if "spectrogram" in low:
            continue
        try:
            size = int(entry.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        if size and size < 250_000:
            continue
        fmt = (entry.get("format") or "").lower()
        length = parse_seconds(entry.get("length"))
        score = 10
        if "vbr" in fmt:
            score += 30
        if "128" in fmt or "192" in fmt or "256" in fmt:
            score += 18
        if "64" in fmt:
            score -= 8
        if length and length < 45:
            score -= 25
        elif length and 60 <= length <= 60 * 12:
            score += 12
        elif length and length > 60 * 20:
            score -= 20
        ranked.append((score, name, length))
    if not ranked:
        return None
    ranked.sort(key=lambda row: -row[0])
    top = [row for row in ranked if row[0] >= ranked[0][0] - 6 and row[0] > 0]
    pool = top or ranked[:1]
    pick = random.choice(pool)
    return pick[1], pick[2]


def resolve_ia(doc: dict, kind: str, source_id: str, source_label: str, license_fallback: str, ctx, require_open_license: bool = False) -> dict:
    identifier = doc.get("identifier") or ""
    if not identifier or identifier in ctx.exclude or identifier.startswith("gov."):
        raise ProviderError("skipped")
    title = as_str(doc.get("title"))
    if BAD_TITLE.search(title) or (kind == "video" and JUNK_TITLE.search(title)):
        raise ProviderError("skipped a talk or a junk upload")
    if kind == "video" and medical_video(title, doc.get("subject")):
        raise ProviderError("skipped a medical film")
    meta = get_json("https://archive.org/metadata/" + urllib.parse.quote(identifier), timeout=30)
    md = meta.get("metadata") or {}
    title = as_str(md.get("title")) or title or identifier
    if BAD_TITLE.search(title) or (kind == "video" and JUNK_TITLE.search(title)):
        raise ProviderError("skipped a talk or a junk upload")
    if kind == "video" and medical_video(title, md.get("subject"), md.get("collection")):
        raise ProviderError("skipped a medical film")
    if kind == "audio" and ctx.decade:
        year = year_value(md.get("year") or md.get("date") or doc.get("year"))
        if not fits_decade(ctx, year, md.get("subject"), md.get("genre"), title):
            raise ProviderError("skipped a track outside this decade")
    elif kind == "audio" and not matches_style(ctx, md.get("subject"), md.get("genre"), title):
        raise ProviderError("skipped a track outside this style")
    chosen = choose_video_file(meta.get("files") or []) if kind == "video" else choose_audio_file(meta.get("files") or [])
    if not chosen:
        raise ProviderError("no playable file")
    name, duration = chosen
    license_url = as_str(md.get("licenseurl"))
    if require_open_license and not OPEN_LICENSE.search(license_url):
        raise ProviderError("no open license on the file")
    return {
        "id": f"{source_id}:{identifier}",
        "source": source_id,
        "source_label": source_label,
        "title": title,
        "creator": as_str(md.get("creator")) or as_str(doc.get("creator")),
        "page": "https://archive.org/details/" + urllib.parse.quote(identifier),
        "stream_url": "https://archive.org/download/"
        + urllib.parse.quote(identifier)
        + "/"
        + urllib.parse.quote(name, safe="/"),
        "license": license_label(license_url) if license_url else license_fallback,
        "license_url": license_url,
        "duration": duration,
        "playback": "stream",
    }


def first_good(docs, builder) -> dict:
    if not docs:
        raise ProviderError("nothing matched")
    random.shuffle(docs)
    last = None
    for doc in docs[:5]:
        try:
            return builder(doc)
        except ProviderError as exc:
            last = exc
    raise last or ProviderError("nothing playable in this batch")


def words_for(genre: str, custom: str) -> list[str]:
    if custom:
        return [custom]
    return list(TERMS.get(genre, []))


def _style_chunks(value, found: list[str]) -> None:
    if isinstance(value, dict):
        _style_chunks(value.get("name") or value.get("value") or "", found)
    elif isinstance(value, (list, tuple)):
        for part in value:
            _style_chunks(part, found)
    elif value:
        found.append(str(value))


def year_value(value) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        year = int(value)
        return year if 1880 <= year <= 2035 else None
    if isinstance(value, (list, tuple)):
        for part in value:
            found = year_value(part)
            if found:
                return found
        return None
    years = [int(year) for year in re.findall(r"\b(18\d{2}|19\d{2}|20\d{2})\b", str(value))]
    return years[0] if years else None


def fits_decade(ctx: "Ctx", year: int | None, *parts) -> bool:
    """A decade choice keeps a track from those years, or one named for that decade."""
    if not ctx.decade:
        return True
    if matches_style(ctx, *parts):
        return True
    start, end = ctx.decade
    return year is not None and start <= year <= end


def matches_style(ctx: "Ctx", *parts) -> bool:
    """A chosen style has to appear as its own word in the track's tags or title."""
    if not ctx.words:
        return True
    found: list[str] = []
    for part in parts:
        _style_chunks(part, found)
    blob = " ".join(found).lower()
    for word in ctx.words:
        token = word.lower().strip()
        if token and re.search(r"(?<![a-z0-9])" + re.escape(token) + r"(?![a-z0-9])", blob):
            return True
    return False


class Ctx:
    def __init__(self, genre: str, custom: str, exclude: set[str]):
        self.genre = genre if genre in TERMS else "anything"
        self.custom = custom
        self.exclude = exclude
        self.words = words_for(self.genre, custom)
        self.decade = None if custom else DECADES.get(self.genre)

    @property
    def label(self) -> str:
        return self.custom or dict(GENRES).get(self.genre, "Anything")


def pick_prelinger(ctx: Ctx) -> dict:
    docs = ia_docs(PRELINGER_Q, ["identifier", "title"], rows=6)
    return first_good(
        docs,
        lambda doc: resolve_ia(doc, "video", "prelinger", "Prelinger Archives", "Public domain (Prelinger Archives)", ctx),
    )


def pick_ia_open(ctx: Ctx) -> dict:
    docs = ia_docs(OPEN_Q, ["identifier", "title", "year"], rows=8)
    return first_good(
        docs,
        lambda doc: resolve_ia(doc, "video", "ia_open", "Open Archive films", "Open license", ctx, True),
    )


def pick_ia_licensed(ctx: Ctx) -> dict:
    start, end = random.choice(LICENSED_YEARS)
    docs = ia_docs(f"{LICENSED_Q} AND year:[{start} TO {end}]", ["identifier", "title", "year"], rows=8)
    if not docs:
        docs = ia_docs(LICENSED_Q, ["identifier", "title", "year"], rows=8)
    return first_good(
        docs,
        lambda doc: resolve_ia(doc, "video", "ia_licensed", "Openly licensed films", "Open license", ctx, True),
    )


def pick_fedflix(ctx: Ctx) -> dict:
    docs = ia_docs(FEDFLIX_Q, ["identifier", "title"], rows=8)
    return first_good(
        docs,
        lambda doc: resolve_ia(doc, "video", "fedflix", "US government films", "Public domain (US government work)", ctx),
    )


def pick_newsreels(ctx: Ctx) -> dict:
    docs = ia_docs(NEWSREEL_Q, ["identifier", "title"], rows=6)
    return first_good(
        docs,
        lambda doc: resolve_ia(doc, "video", "newsreels", "Newsreels", "Public domain (Universal Newsreel)", ctx),
    )


def pick_ia_audio(ctx: Ctx, base_query: str, source_id: str, source_label: str, license_fallback: str) -> dict:
    fields = ["identifier", "title", "creator", "year"]
    if ctx.decade:
        start, end = ctx.decade
        docs = ia_docs(f"{base_query} AND year:[{start} TO {end}]", fields, rows=8)
        if not docs:
            clause = subject_clause(ctx.words)
            docs = ia_docs(f"{base_query} AND {clause}", fields, rows=8) if clause else []
        if not docs:
            raise ProviderError(f"no {ctx.label} tracks")
    else:
        query = base_query
        clause = subject_clause(ctx.words)
        if clause:
            query = f"{base_query} AND {clause}"
        docs = ia_docs(query, fields, rows=6)
        if not docs and clause:
            raise ProviderError(f"no {ctx.label} tracks")
    return first_good(
        docs,
        lambda doc: resolve_ia(doc, "audio", source_id, source_label, license_fallback, ctx),
    )


def pick_netlabels(ctx: Ctx) -> dict:
    return pick_ia_audio(ctx, NETLABEL_Q, "netlabels", "Netlabels", "Creative Commons (netlabel)")


def pick_78(ctx: Ctx) -> dict:
    return pick_ia_audio(ctx, SEVENTY_EIGHT_Q, "ia_78", "Early records (78s)", "Public domain (Great 78 Project)")


def pick_fma(ctx: Ctx) -> dict:
    return pick_ia_audio(ctx, FMA_Q, "fma", "Free Music Archive", "Creative Commons (Free Music Archive)")


def pick_early_films(ctx: Ctx) -> dict:
    docs = ia_docs(EARLY_FILM_Q, ["identifier", "title", "year"], rows=8)
    return first_good(
        docs,
        lambda doc: resolve_ia(
            doc,
            "video",
            "early_films",
            "Early pictures",
            "Public domain (published by 1930)",
            ctx,
        ),
    )


_soma_cache: dict = {"at": 0.0, "channels": []}


def soma_channels() -> list[dict]:
    now = time.time()
    if _soma_cache["channels"] and now - _soma_cache["at"] < 1800:
        return list(_soma_cache["channels"])
    data = get_json("https://somafm.com/channels.json", timeout=20)
    channels = [
        row for row in (data.get("channels") or [])
        if row.get("id") and row.get("playlists")
    ]
    if not channels:
        raise ProviderError("SomaFM listed no stations")
    _soma_cache["at"] = now
    _soma_cache["channels"] = channels
    return list(channels)


def pls_stream(url: str) -> str:
    raw = get_bytes(url, timeout=20).decode("utf-8", "replace")
    found = []
    for line in raw.splitlines():
        if line.lower().startswith("file") and "=" in line:
            stream = line.split("=", 1)[1].strip()
            if stream.startswith("https://") or stream.startswith("http://"):
                found.append(stream.replace("http://", "https://", 1))
    if not found:
        raise ProviderError("SomaFM playlist had no stream")
    return found[0]


def pick_somafm(ctx: Ctx) -> dict:
    channels = soma_channels()
    matched = []
    for channel in channels:
        blob = " ".join(
            str(channel.get(key) or "") for key in ("genre", "title", "description")
        ).lower()
        if ctx.custom:
            if ctx.custom.lower() in blob:
                matched.append(channel)
            continue
        hints = SOMA_HINTS.get(ctx.genre) or ()
        if not hints or any(hint in blob for hint in hints):
            matched.append(channel)
    if not matched:
        raise ProviderError(f"no SomaFM station for {ctx.label}")
    pool = matched
    random.shuffle(pool)
    last = None
    for channel in pool[:6]:
        station = str(channel.get("id") or "")
        if f"somafm:{station}" in ctx.exclude:
            continue
        playlists = [
            row for row in (channel.get("playlists") or [])
            if str(row.get("format") or "").lower() == "mp3" and row.get("url")
        ]
        if not playlists:
            continue
        try:
            stream = pls_stream(str(playlists[0]["url"]))
        except ProviderError as exc:
            last = exc
            continue
        return {
            "id": "somafm:" + station,
            "source": "somafm",
            "source_label": "SomaFM",
            "title": channel.get("title") or station,
            "creator": "SomaFM",
            "page": "https://somafm.com/" + urllib.parse.quote(station) + "/",
            "stream_url": stream,
            "license": "Free stream (SomaFM)",
            "license_url": "https://somafm.com/",
            "duration": None,
            "playback": "stream",
        }
    raise last or ProviderError(f"no SomaFM station for {ctx.label}")


def pick_openverse(ctx: Ctx) -> dict:
    terms = list(ctx.words) or [random.choice(
        ["instrumental", "ambient", "jazz", "electronic", "classical", "folk", "rock", "piano"]
    )]
    random.shuffle(terms)
    last = None
    for term in terms[:4]:
        for page in (random.randint(1, 8), 1):
            url = "https://api.openverse.org/v1/audio/?" + urllib.parse.urlencode(
                {"q": term, "page": str(page), "page_size": "20", "mature": "false"}
            )
            try:
                data = get_json(url, timeout=25)
            except ProviderError as exc:
                last = exc
                continue
            rows = list(data.get("results") or [])
            random.shuffle(rows)
            for row in rows:
                filetype = str(row.get("filetype") or "").lower()
                if filetype not in {"mp3", "mp32", "ogg", "oga", "wav", "mpeg"}:
                    continue
                if row.get("mature"):
                    continue
                stream = str(row.get("url") or "")
                if not stream.startswith("https://"):
                    continue
                item_id = str(row.get("id") or "")
                if not item_id or f"openverse:{item_id}" in ctx.exclude:
                    continue
                duration = row.get("duration")
                try:
                    duration = float(duration) if duration else None
                except (TypeError, ValueError):
                    duration = None
                if duration and duration > 10000:
                    duration = duration / 1000.0
                if duration and (duration < 45 or duration > 20 * 60):
                    continue
                if ctx.decade:
                    if not fits_decade(ctx, None, row.get("tags"), row.get("title"), row.get("genres")):
                        continue
                elif ctx.words and not matches_style(ctx, row.get("tags"), row.get("title"), row.get("genres")):
                    continue
                license_code = str(row.get("license") or "open")
                if license_code in {"cc0", "pdm"}:
                    license_name = "Public domain"
                else:
                    license_name = "Creative Commons " + license_code.upper()
                creator = row.get("creator")
                if isinstance(creator, list):
                    creator = ", ".join(str(part) for part in creator if part)
                return {
                    "id": "openverse:" + item_id,
                    "source": "openverse",
                    "source_label": "Openverse",
                    "title": row.get("title") or "Untitled",
                    "creator": creator or "Openverse artist",
                    "page": row.get("foreign_landing_url") or "https://openverse.org",
                    "stream_url": stream,
                    "license": license_name,
                    "license_url": row.get("license_url") or "https://openverse.org",
                    "duration": duration,
                    "playback": "stream",
                }
            last = ProviderError(f"no Openverse tracks for {ctx.label}")
    raise last or ProviderError("Openverse had nothing")


def pick_nasa(ctx: Ctx) -> dict:
    last = None
    for _ in range(3):
        try:
            topic = None if random.random() < 0.7 else random.choice(NASA_TOPICS)
            return one_nasa(topic)
        except ProviderError as exc:
            last = exc
    raise last or ProviderError("NASA had no video")


def one_nasa(topic: str | None = None) -> dict:
    base = "https://images-api.nasa.gov/search?media_type=video"
    if topic:
        base += "&q=" + urllib.parse.quote(topic)
    probe = get_json(base + "&page_size=1")
    total = int((((probe.get("collection") or {}).get("metadata") or {}).get("total_hits")) or 0)
    page_size = 20
    pages = max(1, min(200, (total // page_size) or 1))
    page = random.randint(1, pages)
    data = get_json(base + f"&page_size={page_size}&page={page}")
    items = list(((data.get("collection") or {}).get("items")) or [])
    random.shuffle(items)
    last = None
    for item in items[:4]:
        try:
            info = (item.get("data") or [{}])[0]
            href = sanitize_url((item.get("href") or "").replace("http://", "https://", 1))
            if not href:
                continue
            files = get_json(href)
            if isinstance(files, dict):
                files = files.get("items") or files.get("href") or []
            urls = [u for u in files if isinstance(u, str) and u.lower().endswith(".mp4")]
            if not urls:
                continue

            def rank(url: str) -> int:
                if url.endswith("~medium.mp4"):
                    return 0
                if url.endswith("~small.mp4"):
                    return 1
                if url.endswith("~mobile.mp4"):
                    return 2
                if url.endswith("~preview.mp4"):
                    return 3
                return 4

            urls.sort(key=rank)
            stream = urls[0].replace("http://images-assets.nasa.gov", "https://images-assets.nasa.gov")
            nasa_id = info.get("nasa_id") or topic or "nasa"
            return {
                "id": "nasa:" + str(nasa_id),
                "source": "nasa",
                "source_label": "NASA",
                "title": info.get("title") or str(nasa_id),
                "creator": info.get("photographer") or info.get("center") or "NASA",
                "page": "https://images.nasa.gov/details/" + urllib.parse.quote(str(nasa_id)),
                "stream_url": stream,
                "license": "Public domain (US government work)",
                "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
                "duration": None,
                "playback": "stream",
            }
        except ProviderError as exc:
            last = exc
    raise last or ProviderError("NASA batch had no mp4")


def sanitize_url(url: str) -> str:
    parts = urllib.parse.urlsplit((url or "").strip())
    if not parts.scheme or not parts.netloc:
        return url
    path = urllib.parse.quote(urllib.parse.unquote(parts.path), safe="/")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def commons_video_url(info: dict, videoinfo: dict) -> str:
    """Pick a browser-sized picture file. Huge WebM originals and MPEG-4 .mov
    transcodes often play sound with a blank picture."""
    ranked = []
    for row in (videoinfo or {}).get("derivatives") or []:
        src = str(row.get("src") or "")
        kind = str(row.get("type") or "").lower()
        try:
            width = int(row.get("width") or 0)
        except (TypeError, ValueError):
            width = 0
        if not src.startswith("https://") or width <= 0:
            continue
        if "mpeg4" in kind or "mp4v" in kind or kind.startswith("video/quicktime"):
            continue
        if kind.startswith("video/mp4") or "avc1" in kind:
            score = 80
        elif "webm" in kind or "vp9" in kind or "vp8" in kind or "vp09" in kind:
            score = 40
        else:
            continue
        if 480 <= width <= 1280:
            score += 30
        elif width < 480:
            score += 8
        else:
            score -= 25
        ranked.append((score, abs(width - 720), src))
    if ranked:
        ranked.sort(key=lambda row: (-row[0], row[1]))
        return ranked[0][2]
    mime = str(info.get("mime") or "").lower()
    try:
        width = int(info.get("width") or 0)
    except (TypeError, ValueError):
        width = 0
    src = str(info.get("url") or "")
    if not src.startswith("https://") or not mime.startswith("video/") or width <= 0:
        return ""
    if "ogg" in mime or "quicktime" in mime:
        return ""
    if mime == "video/mp4":
        return src
    if "webm" in mime and width <= 1280:
        return src
    return ""


def commons_search(search: str, want: str) -> dict:
    cache_key = "commons:" + search
    now = time.time()
    with _lock:
        cached = _count_cache.get(cache_key)
    if cached and now - cached[0] < 600:
        total = cached[1]
    else:
        url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
            {
                "action": "query",
                "list": "search",
                "srsearch": search,
                "srnamespace": "6",
                "srlimit": "1",
                "srinfo": "totalhits",
                "format": "json",
            }
        )
        meta = get_json(url, timeout=30)
        total = int((((meta.get("query") or {}).get("searchinfo") or {}).get("totalhits")) or 0)
        with _lock:
            _count_cache[cache_key] = (now, total)
    if total <= 0:
        raise ProviderError("nothing on Commons")
    offset = random.randint(0, max(0, min(total, 5000) - 8))
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
        {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": search,
            "gsrnamespace": "6",
            "gsrlimit": "8",
            "gsroffset": str(offset),
            "prop": "imageinfo|videoinfo",
            "iiprop": "url|mime|size|extmetadata",
            "viprop": "derivatives",
        }
    )
    data = get_json(url, timeout=30)
    raw_pages = (data.get("query") or {}).get("pages") or {}
    pages = list(raw_pages.values()) if isinstance(raw_pages, dict) else list(raw_pages)
    found = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        mime = (info.get("mime") or "").lower()
        if want == "video" and not mime.startswith("video/"):
            continue
        if want == "audio" and (not mime.startswith("audio/") or "midi" in mime):
            continue
        if mime in {"video/ogg", "application/ogg"}:
            continue
        size = int(info.get("size") or 0)
        duration = info.get("duration")
        try:
            duration = float(duration) if duration is not None else None
        except (TypeError, ValueError):
            duration = None
        title = (page.get("title") or "").replace("File:", "")
        if BAD_TITLE.search(title) or (want == "video" and medical_video(title)):
            continue
        if want == "video":
            if size and (size < 800_000 or size > 250_000_000):
                continue
            if duration and (duration < 8 or duration > 40 * 60):
                continue
        else:
            if size and (size < 150_000 or size > 120_000_000):
                continue
            if duration and (duration < 20 or duration > 40 * 60):
                continue
        ext = info.get("extmetadata") or {}
        license_name = ((ext.get("LicenseShortName") or {}).get("value")) or "Free license"
        license_url = ((ext.get("LicenseUrl") or {}).get("value")) or ""
        artist = strip_html(((ext.get("Artist") or {}).get("value")) or "")
        if want == "video":
            videoinfo = (page.get("videoinfo") or [{}])[0]
            url_value = commons_video_url(info, videoinfo)
        else:
            url_value = info.get("url") or ""
        if not url_value:
            continue
        found.append(
            {
                "id": f"commons:{page.get('pageid')}",
                "source": "commons_video" if want == "video" else "commons_audio",
                "source_label": "Wikimedia Commons" if want == "video" else "Wikimedia audio",
                "title": title,
                "creator": artist,
                "page": info.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/" + urllib.parse.quote(page.get("title") or "")),
                "stream_url": url_value,
                "license": license_name,
                "license_url": license_url,
                "duration": duration,
                "playback": "stream",
            }
        )
    if not found:
        raise ProviderError("Commons batch had no playable file")
    return random.choice(found)


def pick_commons_video(ctx: Ctx) -> dict:
    last = None
    for _ in range(3):
        try:
            return commons_search(random.choice(COMMONS_VIDEO_QUERIES), "video")
        except ProviderError as exc:
            last = exc
    raise last or ProviderError("no Commons video")


def loc_year(value) -> int | None:
    if isinstance(value, list):
        text = " ".join(str(part) for part in value)
    else:
        text = str(value or "")
    years = [int(year) for year in re.findall(r"\b(18\d{2}|19\d{2}|20\d{2})\b", text)]
    return min(years) if years else None


def loc_mp4s(node, found: list) -> None:
    if isinstance(node, dict):
        url = node.get("url") or node.get("download") or ""
        mime = str(node.get("mimetype") or "")
        if isinstance(url, str) and (url.lower().split("?")[0].endswith(".mp4") or mime == "video/mp4"):
            if url.startswith("//"):
                url = "https:" + url
            try:
                size = int(node.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            found.append((size, url))
        for child in node.values():
            loc_mp4s(child, found)
    elif isinstance(node, list):
        for child in node:
            loc_mp4s(child, found)


def pick_loc(ctx: Ctx) -> dict:
    page_size = 8
    cache_key = "loc:early"
    now = time.time()
    with _lock:
        cached = _count_cache.get(cache_key)
    if cached and now - cached[0] < 600:
        total = cached[1]
    else:
        meta = get_json(
            "https://www.loc.gov/film-and-videos/?dates=1890/1930&fo=json&c=1&fa=online-format:video",
            timeout=30,
        )
        total = int(((meta.get("pagination") or {}).get("of")) or 0)
        with _lock:
            _count_cache[cache_key] = (now, total)
    if total <= 0:
        raise ProviderError("Library of Congress had no early films")
    pages = max(1, (total + page_size - 1) // page_size)
    page = random.randint(1, pages)
    data = get_json(
        "https://www.loc.gov/film-and-videos/?dates=1890/1930&fo=json"
        + f"&c={page_size}&sp={page}&fa=online-format:video",
        timeout=30,
    )
    rows = list(data.get("results") or [])
    random.shuffle(rows)
    last = None
    for row in rows[:4]:
        try:
            if row.get("access_restricted"):
                continue
            year = loc_year(row.get("date"))
            if year is None or year > 1930:
                continue
            title = as_str(row.get("title")) or "Library of Congress film"
            subject = row.get("subject") or row.get("subjects")
            if BAD_TITLE.search(title) or JUNK_TITLE.search(title) or medical_video(title, subject):
                continue
            item_url = as_str(row.get("url") or row.get("id"))
            if not item_url:
                continue
            if not item_url.endswith("/"):
                item_url += "/"
            item_id = item_url.rstrip("/").rsplit("/", 1)[-1]
            if f"loc:{item_id}" in ctx.exclude:
                continue
            detail = get_json(item_url + "?fo=json", timeout=30)
            if detail.get("access_restricted") or (detail.get("item") or {}).get("access_restricted"):
                continue
            found = []
            loc_mp4s(detail.get("resources") or [], found)
            playable = [(size, url) for size, url in found if url.startswith("https://") and (size == 0 or size <= 800_000_000)]
            medium = [pair for pair in playable if 2_000_000 <= pair[0] <= 400_000_000]
            choice = medium or playable
            if not choice:
                continue
            choice.sort(key=lambda pair: pair[0] or 10**12)
            stream = choice[0][1]
            return {
                "id": "loc:" + item_id,
                "source": "loc",
                "source_label": "Library of Congress",
                "title": title,
                "creator": as_str(row.get("contributor")) or "Library of Congress",
                "page": item_url,
                "stream_url": stream,
                "license": "Public domain (published by 1930)",
                "license_url": "https://www.loc.gov/free-to-use/",
                "duration": None,
                "playback": "stream",
            }
        except ProviderError as exc:
            last = exc
    raise last or ProviderError("Library of Congress batch had no playable film")


def pick_commons_audio(ctx: Ctx) -> dict:
    terms = list(ctx.words) or ["music"]
    searches = []
    for term in terms:
        searches.extend([f"filetype:ogg {term}", f"filetype:mp3 {term}"])
    last = None
    for _ in range(2):
        for search in searches:
            try:
                return commons_search(search, "audio")
            except ProviderError as exc:
                last = exc
    raise last or ProviderError(f"no Commons audio for {ctx.label}")


def audius_get(path: str):
    last = None
    for host in AUDIUS_HOSTS:
        try:
            return host, get_json(host + path, timeout=20)
        except ProviderError as exc:
            last = exc
    raise last or ProviderError("Audius is unavailable")


def pick_audius(ctx: Ctx) -> dict:
    if ctx.custom:
        query = urllib.parse.urlencode({"query": ctx.custom, "app_name": "randomreel", "limit": "20"})
        path = "/v1/tracks/search?" + query
    elif ctx.genre == "anything":
        genre = random.choice(list(AUDIUS_GENRE.values()))
        path = "/v1/tracks/search?" + urllib.parse.urlencode({"genre": genre, "app_name": "randomreel", "limit": "20"})
    elif ctx.decade:
        term = random.choice(ctx.words[:4])
        path = "/v1/tracks/search?" + urllib.parse.urlencode({"query": term, "app_name": "randomreel", "limit": "20"})
    else:
        genre = AUDIUS_GENRE.get(ctx.genre)
        if not genre:
            raise ProviderError("no Audius genre")
        path = "/v1/tracks/search?" + urllib.parse.urlencode({"genre": genre, "app_name": "randomreel", "limit": "20"})
    host, payload = audius_get(path)
    tracks = list((payload or {}).get("data") or [])
    random.shuffle(tracks)
    for track in tracks:
        if track.get("is_available") is False:
            continue
        duration = track.get("duration") or 0
        if duration and (duration < 45 or duration > 20 * 60):
            continue
        if ctx.decade:
            if not fits_decade(
                ctx,
                year_value(track.get("release_date")),
                track.get("genre"),
                track.get("title"),
                track.get("mood"),
                track.get("tags"),
            ):
                continue
        elif ctx.words and track.get("genre") and not matches_style(ctx, track.get("genre")):
            continue
        track_id = track.get("id")
        if not track_id or f"audius:{track_id}" in ctx.exclude:
            continue
        user = track.get("user") or {}
        permalink = track.get("permalink") or ""
        if permalink.startswith("http"):
            page = permalink
        elif permalink:
            page = "https://audius.co" + (permalink if permalink.startswith("/") else "/" + permalink)
        else:
            page = f"https://audius.co/tracks/{track_id}"
        return {
            "id": f"audius:{track_id}",
            "source": "audius",
            "source_label": "Audius",
            "title": track.get("title") or "Untitled",
            "creator": user.get("name") or user.get("handle") or "Audius artist",
            "page": page,
            "stream_url": f"{host}/v1/tracks/{track_id}/stream?app_name=randomreel",
            "license": "Streamed from Audius",
            "license_url": "https://audius.co",
            "duration": duration or None,
            "playback": "stream",
        }
    raise ProviderError(f"no Audius tracks for {ctx.label}")


def pick_ccmixter(ctx: Ctx) -> dict:
    tags = CC_TAGS.get(ctx.genre, ["instrumental"])
    if ctx.custom:
        tag = re.sub(r"[^a-z0-9]+", "_", ctx.custom.lower()).strip("_")
        tags = [tag or "instrumental"]
    last = None
    for _ in range(5):
        tag = random.choice(tags)
        offset = random.choice((0, 0, 10, 25, 40, 80, 120))
        url = "https://ccmixter.org/api/query?" + urllib.parse.urlencode(
            {"tags": tag, "limit": "12", "format": "json", "sort": "random", "offset": str(offset)}
        )
        try:
            rows = get_json(url, timeout=25)
        except ProviderError as exc:
            last = exc
            continue
        if not isinstance(rows, list):
            last = ProviderError("ccMixter returned an unexpected list")
            continue
        random.shuffle(rows)
        for row in rows:
            extra = row.get("upload_extra") or {}
            if extra.get("nsfw") is True:
                continue
            upload_id = str(row.get("upload_id") or "")
            if f"ccmixter:{upload_id}" in ctx.exclude:
                continue
            for entry in row.get("files") or []:
                info = entry.get("file_format_info") or {}
                name = (entry.get("file_name") or "").lower()
                mime = (info.get("mime_type") or "").lower()
                if mime != "audio/mpeg" and not name.endswith(".mp3"):
                    continue
                stream = entry.get("download_url") or ""
                if not stream:
                    continue
                return {
                    "id": f"ccmixter:{upload_id}",
                    "source": "ccmixter",
                    "source_label": "ccMixter",
                    "title": row.get("upload_name") or "Untitled",
                    "creator": row.get("user_real_name") or row.get("user_name") or "",
                    "page": row.get("file_page_url") or "https://ccmixter.org",
                    "stream_url": stream,
                    "license": row.get("license_name") or "Creative Commons",
                    "license_url": row.get("license_url") or "",
                    "duration": parse_seconds((info.get("ps") if isinstance(info, dict) else None)),
                    "playback": "stream",
                }
        last = ProviderError(f"no ccMixter mp3 for {ctx.label}")
    raise last or ProviderError("ccMixter had nothing")


def configured(source_id: str) -> tuple[bool, str]:
    cfg = load_config()
    if source_id == "pexels":
        return (bool(cfg["pexels_key"]), "Add a free Pexels API key in Setup")
    if source_id == "pixabay":
        return (bool(cfg["pixabay_key"]), "Add a free Pixabay API key in Setup")
    if source_id == "jamendo":
        return (bool(cfg["jamendo_id"]), "Add a free Jamendo client id in Setup")
    if source_id == "spotify":
        ok = bool(cfg["spotify_client_id"] and cfg["spotify_refresh"])
        return (ok, "Connect Spotify in Setup. Full tracks need Spotify Premium")
    if source_id == "amazon":
        return (False, "Amazon Music has no public playback API for outside apps")
    return (True, "")


def pick_pexels(ctx: Ctx) -> dict:
    ok, message = configured("pexels")
    if not ok:
        raise ProviderError(message)
    key = load_config()["pexels_key"]
    topic = random.choice(STOCK_TOPICS)
    page = random.randint(1, 20)
    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
        {"query": topic, "per_page": "15", "page": str(page)}
    )
    data = get_json(url, headers={"Authorization": key}, timeout=25)
    videos = list(data.get("videos") or [])
    random.shuffle(videos)
    for video in videos:
        files = [
            entry
            for entry in (video.get("video_files") or [])
            if "mp4" in (entry.get("file_type") or "") and entry.get("link")
        ]
        if not files:
            continue
        files.sort(key=lambda entry: abs(int(entry.get("width") or 640) - 960))
        user = video.get("user") or {}
        return {
            "id": "pexels:" + str(video.get("id")),
            "source": "pexels",
            "source_label": "Pexels",
            "title": topic.capitalize() + " clip",
            "creator": user.get("name") or "Pexels contributor",
            "page": video.get("url") or "https://www.pexels.com/videos/",
            "stream_url": files[0]["link"],
            "license": "Pexels License",
            "license_url": "https://www.pexels.com/license/",
            "duration": video.get("duration"),
            "playback": "stream",
        }
    raise ProviderError("Pexels returned no clips")


def pick_pixabay(ctx: Ctx) -> dict:
    ok, message = configured("pixabay")
    if not ok:
        raise ProviderError(message)
    key = load_config()["pixabay_key"]
    topic = random.choice(STOCK_TOPICS)
    page = random.randint(1, 10)
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
        {"key": key, "q": topic, "per_page": "15", "page": str(page), "safesearch": "true"}
    )
    data = get_json(url, timeout=25)
    if data.get("error"):
        raise ProviderError(str(data.get("error")))
    hits = list(data.get("hits") or [])
    random.shuffle(hits)
    for hit in hits:
        videos = hit.get("videos") or {}
        stream = ""
        for size in ("medium", "small", "large", "tiny"):
            stream = ((videos.get(size) or {}).get("url")) or ""
            if stream:
                break
        if not stream:
            continue
        return {
            "id": "pixabay:" + str(hit.get("id")),
            "source": "pixabay",
            "source_label": "Pixabay",
            "title": (hit.get("tags") or topic).split(",")[0].strip() or "Stock clip",
            "creator": hit.get("user") or "Pixabay contributor",
            "page": hit.get("pageURL") or "https://pixabay.com/videos/",
            "stream_url": stream,
            "license": "Pixabay Content License",
            "license_url": "https://pixabay.com/service/license-summary/",
            "duration": hit.get("duration"),
            "playback": "stream",
        }
    raise ProviderError("Pixabay returned no clips")


def pick_jamendo(ctx: Ctx) -> dict:
    ok, message = configured("jamendo")
    if not ok:
        raise ProviderError(message)
    client_id = load_config()["jamendo_id"]
    tag = (ctx.words[0] if ctx.words else "instrumental").replace(" ", "")
    offset = random.randint(0, 200)
    url = "https://api.jamendo.com/v3.0/tracks/?" + urllib.parse.urlencode(
        {
            "client_id": client_id,
            "format": "json",
            "limit": "20",
            "offset": str(offset),
            "audioformat": "mp32",
            "include": "musicinfo",
            "fuzzytags": tag,
        }
    )
    data = get_json(url, timeout=25)
    headers = data.get("headers") or {}
    if headers.get("status") not in (None, "success", "ok"):
        raise ProviderError(headers.get("error_message") or "Jamendo refused the request")
    rows = list(data.get("results") or [])
    random.shuffle(rows)
    for row in rows:
        stream = row.get("audio") or row.get("audiodownload") or ""
        if not stream:
            continue
        info = row.get("musicinfo") or {}
        if ctx.decade:
            if not fits_decade(ctx, year_value(row.get("releasedate")), info.get("tags"), info.get("vartags"), row.get("name")):
                continue
        elif ctx.words and not matches_style(ctx, info.get("tags"), info.get("vartags"), row.get("name")):
            continue
        return {
            "id": "jamendo:" + str(row.get("id")),
            "source": "jamendo",
            "source_label": "Jamendo",
            "title": row.get("name") or "Untitled",
            "creator": row.get("artist_name") or "",
            "page": row.get("shareurl") or "https://www.jamendo.com",
            "stream_url": stream,
            "license": row.get("license_ccurl") and "Creative Commons" or "Jamendo",
            "license_url": row.get("license_ccurl") or "https://www.jamendo.com",
            "duration": row.get("duration"),
            "playback": "stream",
        }
    raise ProviderError(f"no Jamendo tracks for {ctx.label}")


def spotify_access_token() -> str:
    cfg = load_config()
    if not cfg["spotify_client_id"] or not cfg["spotify_refresh"]:
        raise ProviderError("Connect Spotify in Setup. Full tracks need Spotify Premium")
    if _spotify_token["access"] and time.time() < _spotify_token["exp"] - 30:
        return _spotify_token["access"]
    data = post_form(
        "https://accounts.spotify.com/api/token",
        {
            "grant_type": "refresh_token",
            "refresh_token": cfg["spotify_refresh"],
            "client_id": cfg["spotify_client_id"],
        },
    )
    if "access_token" not in data:
        raise ProviderError(data.get("error_description") or "Spotify refused the saved login. Connect again.")
    _spotify_token["access"] = data["access_token"]
    _spotify_token["exp"] = time.time() + int(data.get("expires_in") or 3600)
    if data.get("refresh_token"):
        cfg["spotify_refresh"] = data["refresh_token"]
        save_config(cfg)
    return _spotify_token["access"]


def parse_playlist_id(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if "playlist/" in text:
        text = text.split("playlist/", 1)[1]
        text = text.split("?", 1)[0].split("/", 1)[0]
    elif text.startswith("spotify:playlist:"):
        text = text.split(":")[-1]
    if not re.fullmatch(r"[A-Za-z0-9]{10,40}", text):
        raise ProviderError("That is not a Spotify playlist link.")
    return text


def spotify_get(path: str):
    token = spotify_access_token()
    return get_json("https://api.spotify.com/v1" + path, headers={"Authorization": "Bearer " + token}, timeout=20)


def remember_spotify_profile() -> dict:
    data = spotify_get("/me")
    cfg = load_config()
    cfg["spotify_name"] = str(data.get("display_name") or data.get("id") or "")[:80]
    cfg["spotify_product"] = str(data.get("product") or "")[:40]
    save_config(cfg)
    return {"name": cfg["spotify_name"], "product": cfg["spotify_product"]}


def spotify_playlists() -> list[dict]:
    items = []
    path = "/me/playlists?limit=50"
    while path and len(items) < 200:
        data = spotify_get(path)
        for playlist in data.get("items") or []:
            if not playlist or not playlist.get("id"):
                continue
            items.append({
                "id": playlist["id"],
                "name": playlist.get("name") or "Untitled playlist",
                "uri": playlist.get("uri") or ("spotify:playlist:" + playlist["id"]),
                "tracks": ((playlist.get("tracks") or {}).get("total")) or 0,
                "owner": ((playlist.get("owner") or {}).get("display_name")) or "",
            })
        nxt = data.get("next") or ""
        path = nxt.split("https://api.spotify.com/v1", 1)[-1] if nxt else ""
    return items


def spotify_track_item(track: dict, playlist_name: str = "") -> dict:
    artists = ", ".join(artist.get("name") or "" for artist in (track.get("artists") or []) if artist.get("name"))
    return {
        "id": "spotify:" + str(track.get("id")),
        "source": "spotify",
        "source_label": "Spotify",
        "title": track.get("name") or "Untitled",
        "creator": artists,
        "page": ((track.get("external_urls") or {}).get("spotify")) or "https://open.spotify.com",
        "stream_url": track.get("preview_url") or "",
        "preview_url": track.get("preview_url") or "",
        "spotify_uri": track.get("uri"),
        "license": playlist_name or "Spotify catalog",
        "license_url": "https://www.spotify.com/legal/end-user-agreement/",
        "duration": (track.get("duration_ms") or 0) / 1000 or None,
        "playback": "spotify",
    }


def random_spotify_track(playlist_id: str, genre: str, custom: str) -> dict:
    if playlist_id:
        playlist_id = parse_playlist_id(playlist_id)
        meta = spotify_get(f"/playlists/{playlist_id}?fields=name,tracks.total")
        total = int(((meta.get("tracks") or {}).get("total")) or 0)
        if total <= 0:
            raise ProviderError("That playlist has no tracks.")
        name = meta.get("name") or "Spotify playlist"
        for _ in range(6):
            offset = random.randint(0, total - 1)
            page = spotify_get(f"/playlists/{playlist_id}/tracks?limit=1&offset={offset}")
            rows = page.get("items") or []
            track = (rows[0] or {}).get("track") if rows else None
            if track and track.get("uri") and not track.get("is_local"):
                return spotify_track_item(track, name)
        raise ProviderError("Couldn't pick a playable track from that playlist.")
    return pick_spotify(Ctx(genre or "anything", custom or "", set()))


def pick_spotify(ctx: Ctx) -> dict:
    token = spotify_access_token()
    if ctx.custom:
        query = ctx.custom
    elif ctx.genre == "anything":
        query = random.choice(["genre:jazz", "genre:rock", "genre:classical", "genre:ambient", "genre:soul", "genre:electronic"])
    elif ctx.decade:
        start, end = ctx.decade
        query = f"year:{start}-{end}"
    else:
        spotify_genre = {
            "funk": "soul",
            "hiphop": "hip-hop",
            "rap": "rap",
            "soundtrack": "soundtrack",
        }.get(ctx.genre, ctx.words[0] if ctx.words else "pop")
        query = f'genre:"{spotify_genre}"'
    offset = random.randint(0, 120)
    url = "https://api.spotify.com/v1/search?" + urllib.parse.urlencode(
        {"q": query, "type": "track", "limit": "10", "offset": str(offset)}
    )
    data = get_json(url, headers={"Authorization": "Bearer " + token}, timeout=20)
    tracks = list(((data.get("tracks") or {}).get("items")) or [])
    random.shuffle(tracks)
    for track in tracks:
        if not track or not track.get("uri"):
            continue
        if f"spotify:{track.get('id')}" in ctx.exclude:
            continue
        artists = ", ".join(a.get("name") or "" for a in (track.get("artists") or []) if a.get("name"))
        album = track.get("album") or {}
        images = album.get("images") or []
        return {
            "id": "spotify:" + str(track.get("id")),
            "source": "spotify",
            "source_label": "Spotify",
            "title": track.get("name") or "Untitled",
            "creator": artists,
            "page": ((track.get("external_urls") or {}).get("spotify")) or "https://open.spotify.com",
            "stream_url": track.get("preview_url") or "",
            "preview_url": track.get("preview_url") or "",
            "spotify_uri": track.get("uri"),
            "image": images[0]["url"] if images else "",
            "license": "Spotify catalog",
            "license_url": "https://www.spotify.com/legal/end-user-agreement/",
            "duration": (track.get("duration_ms") or 0) / 1000 or None,
            "playback": "spotify",
        }
    raise ProviderError(f"Spotify had no tracks for {ctx.label}")


def pick_amazon(ctx: Ctx) -> dict:
    raise ProviderError(
        "Amazon Music does not publish a playback API, so this app cannot stream it. "
        "Connect Spotify if you want a paid catalog."
    )


PICKERS = {
    "prelinger": pick_prelinger,
    "ia_open": pick_ia_open,
    "ia_licensed": pick_ia_licensed,
    "fedflix": pick_fedflix,
    "newsreels": pick_newsreels,
    "loc": pick_loc,
    "nasa": pick_nasa,
    "commons_video": pick_commons_video,
    "early_films": pick_early_films,
    "pexels": pick_pexels,
    "pixabay": pick_pixabay,
    "netlabels": pick_netlabels,
    "ia_78": pick_78,
    "audius": pick_audius,
    "ccmixter": pick_ccmixter,
    "commons_audio": pick_commons_audio,
    "openverse": pick_openverse,
    "fma": pick_fma,
    "somafm": pick_somafm,
    "jamendo": pick_jamendo,
    "spotify": pick_spotify,
    "amazon": pick_amazon,
}


def filter_audio_sources(sources: list[str], ctx: Ctx) -> list[str]:
    if "ia_78" not in sources:
        return sources
    if ctx.genre in EARLY_GENRES or ctx.custom or sources == ["ia_78"]:
        return sources
    trimmed = [source for source in sources if source != "ia_78"]
    return trimmed or sources


def _source_label(source_id: str) -> str:
    return next((row["label"] for row in SOURCES if row["id"] == source_id), source_id)


def _pick_source(source_id: str, ctx: Ctx) -> dict:
    picker = PICKERS.get(source_id)
    if picker is None:
        raise ProviderError("unknown source")
    item = picker(ctx)
    item["source_label"] = item.get("source_label") or _source_label(source_id)
    return item


def _race_sources(source_ids: list[str], ctx: Ctx, errors: list[str]) -> dict:
    """Ask every music source at once and keep the first playable track."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    failures = list(errors)
    pool = ThreadPoolExecutor(max_workers=min(8, len(source_ids)))
    futures = {pool.submit(_pick_source, source_id, ctx): source_id for source_id in source_ids}
    try:
        for future in as_completed(futures):
            source_id = futures[future]
            try:
                return future.result()
            except Exception as exc:
                failures.append(f"{_source_label(source_id)}: {exc}")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    detail = " · ".join(failures[-4:])
    raise ProviderError(detail or "Every source failed")


def attempt(sources: list[str], ctx: Ctx, *, race: bool = False) -> dict:
    if not sources:
        raise ProviderError("Turn on at least one source for this side.")
    order = list(sources)
    random.shuffle(order)
    errors = []
    ready_ids = []
    for source_id in order:
        label = _source_label(source_id)
        if PICKERS.get(source_id) is None:
            errors.append(f"{label}: unknown source")
            continue
        ready, message = configured(source_id)
        if not ready:
            errors.append(f"{label}: {message}")
            continue
        ready_ids.append(source_id)
    if race and len(ready_ids) > 1:
        return _race_sources(ready_ids, ctx, errors)
    for source_id in ready_ids:
        try:
            return _pick_source(source_id, ctx)
        except Exception as exc:
            errors.append(f"{_source_label(source_id)}: {exc}")
    detail = " · ".join(errors[-4:])
    raise ProviderError(detail or "Every source failed")


def public_settings(cfg: dict) -> dict:
    return {
        "pexels_key": cfg["pexels_key"],
        "pixabay_key": cfg["pixabay_key"],
        "jamendo_id": cfg["jamendo_id"],
        "spotify_client_id": cfg["spotify_client_id"],
        "spotify_connected": bool(cfg["spotify_refresh"]),
        "spotify_name": cfg.get("spotify_name") or "",
        "spotify_product": cfg.get("spotify_product") or "",
        "spotify_playlist_id": cfg["spotify_playlist_id"],
        "spotify_playlist_name": cfg["spotify_playlist_name"],
        "movie_folder": cfg["movie_folder"],
        "redirect_uri": REDIRECT_URI,
        "player": cfg.get("player") if isinstance(cfg.get("player"), dict) else {},
    }


def bootstrap() -> dict:
    cfg = load_config()
    sources = []
    for row in SOURCES:
        ready, message = configured(row["id"])
        sources.append({**row, "configured": ready, "blocked_reason": "" if ready or row["selectable"] is False else message})
    return {
        "genres": [{"id": gid, "label": label} for gid, label in GENRES],
        "pictures": [{"id": pid, "label": label, "blurb": blurb} for pid, label, blurb in PICTURES],
        "video_catalog": VIDEO_CATALOG,
        "clips": [
            {"seconds": 60, "label": "1 min clips"},
            {"seconds": 180, "label": "3 min clips"},
            {"seconds": 480, "label": "8 min clips"},
            {"seconds": 0, "label": "Whole video"},
        ],
        "sources": sources,
        "settings": public_settings(cfg),
    }


def parse_sources(raw: str, kind: str) -> list[str]:
    allowed = {row["id"] for row in SOURCES if row["kind"] == kind}
    picked = []
    for part in (raw or "").split(","):
        part = part.strip()
        if part in allowed and part not in picked:
            picked.append(part)
    return picked


def clean_custom(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 '&+/.-]{0,40}", text):
        raise ProviderError("A typed style can use letters, numbers, and spaces only.")
    return text


def do_pick(query: dict) -> tuple[int, dict]:
    try:
        custom = clean_custom(query.get("custom") or "")
    except ProviderError as exc:
        return 400, {"error": str(exc)}
    genre = query.get("genre") or "anything"
    picture = query.get("picture") or "mix"
    if picture not in PICTURE_POOLS:
        picture = "mix"
    exclude = {part.strip() for part in (query.get("exclude") or "").split(",") if part.strip()}
    ctx = Ctx(genre, custom, exclude)
    kind = query.get("kind") or "both"
    video_sources = parse_sources(query.get("video_sources") or "", "video")
    enabled_video = list(video_sources)
    audio_sources = filter_audio_sources(parse_sources(query.get("audio_sources") or "", "audio"), ctx)
    pool = PICTURE_POOLS[picture]
    if pool is not None:
        video_sources = [source for source in video_sources if source in pool]
    payload = {"video": None, "audio": None, "video_error": "", "audio_error": ""}

    def take_video():
        if picture == "generated":
            raise ProviderError("Generated visuals are drawn in the player.")
        if picture == "folder":
            raise ProviderError("My movies plays from your folder, not the online catalogs.")
        if picture == "movies" and not any(source in enabled_video for source in PICTURE_POOLS["movies"]):
            raise ProviderError("Turn on an open-film source to use Open movies.")
        if picture == "space" and "nasa" not in parse_sources(query.get("video_sources") or "", "video"):
            raise ProviderError("Turn on NASA to use Space & earth.")
        if not video_sources:
            raise ProviderError("No picture source is turned on for this picture type.")
        return attempt(video_sources, ctx)

    def take_audio():
        if not audio_sources:
            raise ProviderError("Turn on at least one music source.")
        return attempt(audio_sources, ctx, race=str(query.get("race") or "") == "1")

    if kind == "both":
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=2) as pool_exec:
            video_future = pool_exec.submit(take_video)
            audio_future = pool_exec.submit(take_audio)
            try:
                payload["video"] = video_future.result()
            except Exception as exc:
                payload["video_error"] = str(exc)
            try:
                payload["audio"] = audio_future.result()
            except Exception as exc:
                payload["audio_error"] = str(exc)
        if payload["video"] is None and payload["audio"] is None:
            return 502, {"error": "Couldn't find a picture or a song.", **payload}
        return 200, payload

    try:
        if kind == "audio":
            payload["audio"] = take_audio()
        else:
            payload["video"] = take_video()
    except Exception as exc:
        key = "audio_error" if kind == "audio" else "video_error"
        return 502, {"error": str(exc), key: str(exc)}
    return 200, payload


def clean_player(raw: dict) -> dict:
    genres = {gid for gid, _label in GENRES}
    pictures = {pid for pid, _label, _blurb in PICTURES}
    visuals = {"off", "milk", "spectrum", "peaks", "mirror", "fire", "scope", "lissajous", "tunnel", "corona", "spiral", "dots", "grid", "warp", "rings"}
    trips = {"off", "hue", "melt", "warp", "trip", "neon", "invert", "prism", "kaleido", "bloom"}
    soundtracks = {"none", "movie", "free", "playlist", "spotify-random"}

    def volume(key, default):
        try:
            value = float(raw.get(key))
        except (TypeError, ValueError):
            return default
        return max(0.0, min(1.0, value))

    def sources(key, kind):
        value = raw.get(key)
        if not isinstance(value, list):
            return []
        allowed = {row["id"] for row in SOURCES if row["kind"] == kind}
        return [item for item in value if isinstance(item, str) and item in allowed][:20]

    try:
        clip = int(raw.get("clip"))
    except (TypeError, ValueError):
        clip = 60
    visual = raw.get("visual") if raw.get("visual") in visuals else ("corona" if raw.get("visual") == "cubes" else "off")
    return {
        "genre": raw.get("genre") if raw.get("genre") in genres else "electronic",
        "custom": str(raw.get("custom") or "")[:40],
        "pictureMode": raw.get("pictureMode") if raw.get("pictureMode") in pictures else "mix",
        "clip": clip if clip in (0, 60, 180, 480) else 60,
        "autoVideo": bool(raw.get("autoVideo", True)),
        "autoAudio": bool(raw.get("autoAudio", True)),
        "musicVolume": volume("musicVolume", 0.85),
        "pictureVolume": volume("pictureVolume", 0),
        "videoSources": sources("videoSources", "video"),
        "audioSources": sources("audioSources", "audio"),
        "catalog": max(0, min(int(raw.get("catalog") or 0), 99)) if str(raw.get("catalog") or "0").isdigit() else 0,
        "soundtrack": raw.get("soundtrack") if raw.get("soundtrack") in soundtracks else "free",
        "folderStyle": "whole" if raw.get("folderStyle") == "whole" else "clips",
        "songPerClip": bool(raw.get("songPerClip")),
        "visual": visual,
        "visualAmount": volume("visualAmount", 0.4),
        "trip": raw.get("trip") if raw.get("trip") in trips else "off",
        "tripSpeed": volume("tripSpeed", 0.4),
        "overlayOn": visual != "off",
        "menuHidden": bool(raw.get("menuHidden")),
    }


def update_settings(body: dict) -> dict:
    cfg = load_config()
    for key in ("pexels_key", "pixabay_key", "jamendo_id"):
        if key in body:
            value = str(body.get(key) or "").strip()
            if len(value) > 300 or any(ch in value for ch in "\r\n"):
                raise ProviderError(f"{key} looks wrong")
            cfg[key] = value
    if "spotify_client_id" in body:
        raw_id = str(body.get("spotify_client_id") or "").strip()
        if not raw_id:
            cfg["spotify_client_id"] = ""
        else:
            cleaned_id = normalize_spotify_client_id(raw_id)
            if not cleaned_id:
                raise ProviderError(
                    "That Spotify Client ID is not valid. Open developer.spotify.com/dashboard, "
                    "open your app, and copy the Client ID. It is 32 letters and numbers. "
                    "The app name and the Client Secret will not work. Add this redirect URI in the dashboard too: "
                    + REDIRECT_URI
                )
            cfg["spotify_client_id"] = cleaned_id
    if "spotify_playlist_id" in body:
        playlist_id = parse_playlist_id(str(body.get("spotify_playlist_id") or ""))
        cfg["spotify_playlist_id"] = playlist_id
        cfg["spotify_playlist_name"] = str(body.get("spotify_playlist_name") or "").strip()[:120]
    if body.get("spotify_disconnect"):
        cfg["spotify_refresh"] = ""
        cfg["spotify_name"] = ""
        cfg["spotify_product"] = ""
        _spotify_token["access"] = ""
        _spotify_token["exp"] = 0
    if isinstance(body.get("player"), dict):
        cfg["player"] = clean_player(body["player"])
    save_config(cfg)
    return public_settings(cfg)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_MEDIA_OPENER = urllib.request.build_opener(_NoRedirect)


def _blocked_ip(ip) -> bool:
    return bool(
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
        or ip.is_multicast or ip.is_unspecified
    )


def public_media_url(raw: str) -> str:
    parsed = urllib.parse.urlparse(str(raw or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ProviderError("That media address cannot be played.")
    host = parsed.hostname.strip("[]").lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise ProviderError("That media address cannot be played.")
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        if _blocked_ip(literal):
            raise ProviderError("That media address cannot be played.")
    else:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ProviderError("That media address could not be reached.") from exc
        if not infos:
            raise ProviderError("That media address could not be reached.")
        for info in infos:
            if _blocked_ip(ipaddress.ip_address(info[4][0])):
                raise ProviderError("That media address cannot be played.")
    return urllib.parse.urlunparse(parsed)


def open_public_media(url: str, range_header: str):
    current = public_media_url(url)
    last_error = None
    for _ in range(5):
        headers = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "identity"}
        if range_header:
            headers["Range"] = range_header
        request = urllib.request.Request(current, headers=headers, method="GET")
        try:
            return _MEDIA_OPENER.open(request, timeout=60)
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location")
                exc.close()
                if not location:
                    raise ProviderError("That media address could not be reached.")
                current = public_media_url(urllib.parse.urljoin(current, location))
                continue
            return exc
        except urllib.error.URLError as exc:
            last_error = exc
            break
    raise ProviderError("That media address could not be reached.") from last_error


def normalize_spotify_client_id(value: str) -> str:
    raw = str(value or "").strip()
    compact = re.sub(r"\s+", "", raw)
    if re.fullmatch(r"[0-9a-fA-F]{32}", compact):
        return compact
    found = re.findall(r"[0-9a-fA-F]{32}", raw)
    if len(found) == 1:
        return found[0]
    return ""


def spotify_login_url() -> str:
    cfg = load_config()
    client_id = normalize_spotify_client_id(cfg.get("spotify_client_id") or "")
    if not client_id:
        raise ProviderError(
            "Save the Client ID from developer.spotify.com/dashboard first. "
            "It is 32 letters and numbers. An app name or the Client Secret will show as invalid."
        )
    verifier = secrets.token_urlsafe(48)
    challenge = b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    state = verifier
    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
        "state": state,
        "scope": SPOTIFY_SCOPES,
    }
    return "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode(params)


def spotify_finish(query: dict) -> str:
    if query.get("error"):
        return "Spotify did not connect: " + query.get("error")
    verifier = query.get("state") or ""
    code = query.get("code") or ""
    if not verifier or not code:
        return "That Spotify login did not come back complete. Press Sync Spotify again."
    cfg = load_config()
    client_id = normalize_spotify_client_id(cfg.get("spotify_client_id") or "")
    if not client_id:
        return "The saved Spotify Client ID is not valid. Paste the 32-character Client ID from the dashboard and sync again."
    data = post_form(
        "https://accounts.spotify.com/api/token",
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "client_id": client_id,
            "code_verifier": verifier,
        },
    )
    if "refresh_token" not in data and "access_token" not in data:
        return data.get("error_description") or "Spotify did not return a login."
    if data.get("refresh_token"):
        cfg["spotify_refresh"] = data["refresh_token"]
        save_config(cfg)
    _spotify_token["access"] = data.get("access_token") or ""
    _spotify_token["exp"] = time.time() + int(data.get("expires_in") or 3600)
    try:
        remember_spotify_profile()
    except Exception:
        pass
    return ""
