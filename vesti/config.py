"""Paths, defaults and app metadata (no imports of app code)."""

import os
import sys
import tempfile
from pathlib import Path

APP_NAME = "Sablja Vesti Srbija"
KOFI = "https://ko-fi.com/sabljarevic"
ANDROID = sys.platform == "android"
PHONE = ANDROID or bool(os.environ.get("SABLJA_PHONE"))      # phone screens; the variable shows them in tools/preview.py
if ANDROID and os.environ.get("FLET_APP_STORAGE_TEMP"):
    tempfile.tempdir = os.environ["FLET_APP_STORAGE_TEMP"]   # certifi unpacks its certificates here
# Android: the app's private storage, kept across updates and deleted with the app
_BASE = os.environ.get("FLET_APP_STORAGE_DATA" if ANDROID else "LOCALAPPDATA") or Path.home()
DATA = Path(os.environ.get("SABLJA_DATA_DIR") or Path(_BASE) / APP_NAME)
CACHE = DATA / "images"
DB_FILE = DATA / "vesti.db"
CACHE.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140 Safari/537.36",
           "Accept-Language": "sr,sr-Latn;q=0.9,en;q=0.5"}
SECTIONS = ["Politics", "Economy", "Society", "Crime", "World", "Region", "Sport", "Culture", "Tech", "Life"]
TOPICS = {"All": "Sve", "Politics": "Politika", "Economy": "Ekonomija", "Society": "Društvo", "Crime": "Hronika", "World": "Svet",
          "Region": "Region", "Sport": "Sport", "Culture": "Kultura", "Tech": "Tehnologija", "Life": "Život"}   # as shown
REFRESH_SR = {"5 minutes": "5 minuta", "10 minutes": "10 minuta", "30 minutes": "30 minuta", "Only when I ask": "Samo ručno"}
REFRESH = {"5 minutes": 5, "10 minutes": 10, "30 minutes": 30, "Only when I ask": 0}
KEEP_SR = {"2": "2 dana", "3": "3 dana"}       # how long unsaved articles and pictures stay
DEFAULTS = {"theme": "Black", "start_fullscreen": False, "latin": True, "group": True, "hide_promo": True,
            "refresh": "10 minutes", "keep": "3", "text_size": 17 if PHONE else 19, "update_auto": True, "muted": [], "on": {}, "custom": []}
