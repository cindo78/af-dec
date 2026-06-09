# -*- coding: utf-8 -*-
from pathlib import Path
import os

PROJECT_DIR = Path(__file__).resolve().parents[2]
STATIC_DIR = PROJECT_DIR / "static"
PAGES_DIR = STATIC_DIR / "pages"
DATA_DIR = PROJECT_DIR / "data"
UPLOAD_DIR = PROJECT_DIR / "uploads"
MODEL_DIR = PROJECT_DIR / "models"

DATA_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)
MODEL_DIR.mkdir(exist_ok=True)

DB_PATH = Path(os.environ.get("AF_DB_PATH", DATA_DIR / "af_system.db"))
