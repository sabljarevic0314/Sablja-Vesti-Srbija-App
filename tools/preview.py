"""Serve the app to a browser at http://localhost:8558 to check the screens. Uses its own data (data/preview).
`--phone`: the Android screens (vesti/ui/phone.py), for a phone-sized window.

Needs `pip install flet-web==1.1.2`.   Run:  .venv\\Scripts\\python tools\\preview.py
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SABLJA_DATA_DIR", str(ROOT / "data" / "preview"))
if "--phone" in sys.argv:
    os.environ["SABLJA_PHONE"] = "1"
os.environ.setdefault("FLET_FORCE_WEB_SERVER", "true")

import flet as ft  # noqa: E402

from vesti.ui.app import main  # noqa: E402

ft.run(main, view=ft.AppView.WEB_BROWSER, port=int(os.environ.get("PORT", "8558")), assets_dir=str(ROOT / "assets"))
