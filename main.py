"""Sablja Vesti Srbija - entry point.   Run:  .venv\\Scripts\\python main.py"""

import sys
from pathlib import Path

import flet as ft

from vesti.ui.app import main

ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "assets"

if __name__ == "__main__":
    ft.run(main, assets_dir=str(ASSETS))
