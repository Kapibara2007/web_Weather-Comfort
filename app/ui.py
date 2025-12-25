from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

UI_HTML_PATH = TEMPLATES_DIR / "ui.html"
UI_CSS_PATH = STATIC_DIR / "ui.css"
