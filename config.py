"""
config.py - API keys, file paths and configuration settings.
"""
import os
import sys
from pathlib import Path

# ----------------------------------------------------------------------------
# API settings (Korea National Oil Corporation - Opinet)
# ----------------------------------------------------------------------------
# The key can be overridden with the OPINET_API_KEY environment variable.
API_KEY = os.environ.get("OPINET_API_KEY", "F261221027")
API_BASE_URL = "http://www.opinet.co.kr/api"
REQUEST_TIMEOUT = 10          # seconds
MAX_STATIONS_PER_AREA = 20    # Opinet lowTop10.do allows up to 20

# ----------------------------------------------------------------------------
# File paths
# ----------------------------------------------------------------------------
APP_NAME = "GasFinder"
APP_TITLE = "GasFinder - Cheapest Gas Station Finder (Opinet)"
APP_VERSION = "1.0.0"


def _base_dir() -> Path:
    """Folder of the .exe when packaged, otherwise the folder of this file."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def _data_dir() -> Path:
    """A folder the user can always write to (safe even in Program Files)."""
    root = os.environ.get("APPDATA") or str(Path.home())
    path = Path(root) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


BASE_DIR = _base_dir()
DATA_DIR = _data_dir()
DB_PATH = DATA_DIR / "gas_stations.db"
LOG_PATH = DATA_DIR / "app.log"

# ----------------------------------------------------------------------------
# Domain codes
# ----------------------------------------------------------------------------
FUEL_TYPES = {
    "Gasoline": "B027",
    "Diesel": "D047",
    "Premium Gasoline": "B034",
    "Kerosene": "C004",
    "LPG": "K015",
}
FUEL_NAMES = {v: k for k, v in FUEL_TYPES.items()}

BRANDS = {
    "SKE": "SK Energy",
    "GSC": "GS Caltex",
    "HDO": "Hyundai Oilbank",
    "SOL": "S-OIL",
    "RTE": "Alddle (Self)",
    "RTX": "Expressway Alddle",
    "NHO": "NH Alddle",
    "ETC": "Independent",
    "E1G": "E1",
    "SKG": "SK Gas",
}

BRAND_COLORS = {
    "SKE": "#E4002B",
    "GSC": "#00A19A",
    "HDO": "#1E5BC6",
    "SOL": "#F6B400",
    "RTE": "#7B61FF",
    "RTX": "#7B61FF",
    "NHO": "#2E9E44",
    "ETC": "#8A8F98",
    "E1G": "#E86A1D",
    "SKG": "#E4002B",
}

# Province (Si/Do) codes used by Opinet, with English names
SIDO = {
    "01": "Seoul (서울)",
    "02": "Gyeonggi (경기)",
    "03": "Gangwon (강원)",
    "04": "Chungbuk (충북)",
    "05": "Chungnam (충남)",
    "06": "Jeonbuk (전북)",
    "07": "Jeonnam (전남)",
    "08": "Gyeongbuk (경북)",
    "09": "Gyeongnam (경남)",
    "10": "Busan (부산)",
    "11": "Jeju (제주)",
    "14": "Daegu (대구)",
    "15": "Incheon (인천)",
    "16": "Gwangju (광주)",
    "17": "Daejeon (대전)",
    "18": "Ulsan (울산)",
    "19": "Sejong (세종)",
}

SORT_OPTIONS = ["Price (low → high)", "Price (high → low)", "Name (A → Z)", "Brand"]

# ----------------------------------------------------------------------------
# GUI settings
# ----------------------------------------------------------------------------
APPEARANCE_MODE = "dark"           # "dark" | "light" | "system"
WINDOW_SIZE = "1400x860"
FONT_FAMILY = "Malgun Gothic"      # Korean-capable font on Windows
ACCENT = "#FF7A1A"
ACCENT_HOVER = "#E5660A"
MAP_DEFAULT_CENTER = (37.5665, 126.9780)   # Seoul City Hall
MAP_DEFAULT_ZOOM = 12
MAP_TILE_SERVERS = {
    "OpenStreetMap": "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png",
    "Google Map": "https://mt0.google.com/vt/lyrs=m&hl=ko&x={x}&y={y}&z={z}&s=Ga",
    "Google Satellite": "https://mt0.google.com/vt/lyrs=s&hl=ko&x={x}&y={y}&z={z}&s=Ga",
}
