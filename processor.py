"""
processor.py - Data processing, SQLite storage and analysis.

* Cleans raw Opinet records and converts KATEC coordinates to GPS (WGS84)
* Saves everything in SQLite so data survives refreshes / restarts
* Sorting, filtering and statistics used by the GUI
"""
import math
import sqlite3
import statistics
import threading
from datetime import datetime

import config

# ============================================================================
# Coordinate conversion  KATEC (Bessel TM)  ->  WGS84 latitude / longitude
# Pure Python so the .exe needs no extra projection libraries.
# ============================================================================
_A = 6377397.155                      # Bessel 1841 semi-major axis
_F = 1 / 299.1528128
_E2 = 2 * _F - _F ** 2
_EP2 = _E2 / (1 - _E2)
_K0 = 0.9999
_LAT0 = math.radians(38.0)
_LON0 = math.radians(128.0)
_X0, _Y0 = 400000.0, 600000.0
# Bessel -> WGS84 7-parameter shift (Korea)
_TOWGS84 = (-115.80, 474.99, 674.11, 1.16, -2.31, -1.63, 6.43)


def _meridian_arc(phi: float) -> float:
    e2, e4, e6 = _E2, _E2 ** 2, _E2 ** 3
    return _A * ((1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi
                 - (3 * e2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * math.sin(2 * phi)
                 + (15 * e4 / 256 + 45 * e6 / 1024) * math.sin(4 * phi)
                 - (35 * e6 / 3072) * math.sin(6 * phi))


def _katec_to_bessel(x: float, y: float):
    e2 = _E2
    m = _meridian_arc(_LAT0) + (y - _Y0) / _K0
    mu = m / (_A * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
            + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
            + (151 * e1 ** 3 / 96) * math.sin(6 * mu)
            + (1097 * e1 ** 4 / 512) * math.sin(8 * mu))
    sin1, cos1, tan1 = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    c1 = _EP2 * cos1 ** 2
    t1 = tan1 ** 2
    n1 = _A / math.sqrt(1 - e2 * sin1 ** 2)
    r1 = _A * (1 - e2) / (1 - e2 * sin1 ** 2) ** 1.5
    d = (x - _X0) / (n1 * _K0)
    lat = phi1 - (n1 * tan1 / r1) * (
        d ** 2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * _EP2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * _EP2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = _LON0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6
                   + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * _EP2 + 24 * t1 ** 2) * d ** 5 / 120) / cos1
    return lat, lon


def _bessel_to_wgs84(lat: float, lon: float):
    # geodetic (Bessel) -> ECEF
    n = _A / math.sqrt(1 - _E2 * math.sin(lat) ** 2)
    x = n * math.cos(lat) * math.cos(lon)
    y = n * math.cos(lat) * math.sin(lon)
    z = n * (1 - _E2) * math.sin(lat)
    # 7-parameter Helmert (position-vector convention, as used by PROJ towgs84)
    dx, dy, dz, rx, ry, rz, ds = _TOWGS84
    sec = math.pi / (180 * 3600)
    rx, ry, rz, s = rx * sec, ry * sec, rz * sec, 1 + ds * 1e-6
    x2 = dx + s * (x - rz * y + ry * z)
    y2 = dy + s * (rz * x + y - rx * z)
    z2 = dz + s * (-ry * x + rx * y + z)
    # ECEF -> geodetic (WGS84)
    a, f = 6378137.0, 1 / 298.257223563
    e2 = 2 * f - f ** 2
    p = math.hypot(x2, y2)
    lon2 = math.atan2(y2, x2)
    lat2 = math.atan2(z2, p * (1 - e2))
    for _ in range(6):
        n = a / math.sqrt(1 - e2 * math.sin(lat2) ** 2)
        lat2 = math.atan2(z2 + e2 * n * math.sin(lat2), p)
    return math.degrees(lat2), math.degrees(lon2)


def katec_to_wgs84(x, y):
    """Convert Opinet GIS_X_COOR / GIS_Y_COOR to (lat, lon). Returns (None, None) if invalid."""
    try:
        x, y = float(x), float(y)
        if x <= 0 or y <= 0:
            return None, None
        return _bessel_to_wgs84(*_katec_to_bessel(x, y))
    except (TypeError, ValueError):
        return None, None


# ============================================================================
# Database
# ============================================================================
SCHEMA = """
CREATE TABLE IF NOT EXISTS areas (
    code        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    sido        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stations (
    uni_id      TEXT PRIMARY KEY,
    name        TEXT,
    brand       TEXT,
    address     TEXT,
    new_address TEXT,
    tel         TEXT,
    lpg         TEXT,
    car_wash    TEXT,
    maint       TEXT,
    cvs         TEXT,
    kpetro      TEXT,
    katec_x     REAL,
    katec_y     REAL,
    lat         REAL,
    lon         REAL,
    detail_at   TEXT,
    updated_at  TEXT
);
CREATE TABLE IF NOT EXISTS prices (
    uni_id      TEXT NOT NULL,
    prodcd      TEXT NOT NULL,
    price       REAL,
    trade_dt    TEXT,
    fetched_at  TEXT,
    PRIMARY KEY (uni_id, prodcd)
);
CREATE TABLE IF NOT EXISTS area_stations (
    area_code   TEXT NOT NULL,
    prodcd      TEXT NOT NULL,
    uni_id      TEXT NOT NULL,
    fetched_at  TEXT,
    PRIMARY KEY (area_code, prodcd, uni_id)
);
CREATE TABLE IF NOT EXISTS price_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    uni_id      TEXT NOT NULL,
    prodcd      TEXT NOT NULL,
    price       REAL,
    fetched_at  TEXT
);
CREATE TABLE IF NOT EXISTS national_avg (
    prodcd      TEXT PRIMARY KEY,
    name        TEXT,
    price       REAL,
    diff        REAL,
    trade_dt    TEXT,
    fetched_at  TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       TEXT
);
CREATE INDEX IF NOT EXISTS idx_hist ON price_history(uni_id, prodcd);
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _f(value, default=None):
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return default


class Database:
    """Thread-safe SQLite wrapper (GUI uses worker threads)."""

    def __init__(self, path=config.DB_PATH):
        self.path = str(path)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def _exec(self, sql, params=(), many=False):
        with self._lock:
            cur = self.conn.executemany(sql, params) if many else self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    def _query(self, sql, params=()):
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------- settings
    def get_setting(self, key, default=None):
        rows = self._query("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0]["value"] if rows else default

    def set_setting(self, key, value):
        self._exec("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (key, str(value)))

    # ---------------------------------------------------------------- areas
    def save_areas(self, sido_code, records):
        rows = [(r.get("AREA_CD"), r.get("AREA_NM"), sido_code) for r in records if r.get("AREA_CD")]
        self._exec("INSERT OR REPLACE INTO areas(code, name, sido) VALUES (?, ?, ?)", rows, many=True)
        return len(rows)

    def get_areas(self, sido_code):
        return self._query("SELECT code, name FROM areas WHERE sido=? ORDER BY name", (sido_code,))

    # ------------------------------------------------------- national avg
    def save_national_average(self, records):
        ts = _now()
        rows = [(r.get("PRODCD"), r.get("PRODNM"), _f(r.get("PRICE")), _f(r.get("DIFF"), 0),
                 r.get("TRADE_DT"), ts) for r in records]
        self._exec("INSERT OR REPLACE INTO national_avg VALUES (?, ?, ?, ?, ?, ?)", rows, many=True)

    def get_national_average(self):
        return {r["prodcd"]: r for r in self._query("SELECT * FROM national_avg")}

    # ------------------------------------------------------------ stations
    def save_area_stations(self, area_code, prodcd, records):
        """Save results of lowTop10.do (stations + price) for an area/fuel."""
        ts = _now()
        with self._lock:
            c = self.conn
            c.execute("DELETE FROM area_stations WHERE area_code=? AND prodcd=?", (area_code, prodcd))
            for r in records:
                uid = r.get("UNI_ID")
                if not uid:
                    continue
                lat, lon = katec_to_wgs84(r.get("GIS_X_COOR"), r.get("GIS_Y_COOR"))
                c.execute("""
                    INSERT INTO stations(uni_id, name, brand, address, new_address,
                                         katec_x, katec_y, lat, lon, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(uni_id) DO UPDATE SET
                        name=excluded.name, brand=excluded.brand,
                        address=excluded.address, new_address=excluded.new_address,
                        katec_x=excluded.katec_x, katec_y=excluded.katec_y,
                        lat=excluded.lat, lon=excluded.lon, updated_at=excluded.updated_at
                """, (uid, r.get("OS_NM"), r.get("POLL_DIV_CD") or r.get("POLL_DIV_CO"),
                      r.get("VAN_ADR"), r.get("NEW_ADR"),
                      _f(r.get("GIS_X_COOR")), _f(r.get("GIS_Y_COOR")), lat, lon, ts))
                price = _f(r.get("PRICE"))
                if price:
                    c.execute("INSERT OR REPLACE INTO prices VALUES (?, ?, ?, ?, ?)",
                              (uid, prodcd, price, r.get("TRADE_DT"), ts))
                    c.execute("INSERT INTO price_history(uni_id, prodcd, price, fetched_at) VALUES (?, ?, ?, ?)",
                              (uid, prodcd, price, ts))
                c.execute("INSERT OR REPLACE INTO area_stations VALUES (?, ?, ?, ?)",
                          (area_code, prodcd, uid, ts))
            c.commit()
        return len(records)

    def save_station_detail(self, d):
        """Save result of detailById.do (contact, facilities and all fuel prices)."""
        ts = _now()
        uid = d.get("UNI_ID")
        lat, lon = katec_to_wgs84(d.get("GIS_X_COOR"), d.get("GIS_Y_COOR"))
        with self._lock:
            c = self.conn
            c.execute("""
                INSERT INTO stations(uni_id, name, brand, address, new_address, tel, lpg, car_wash,
                                     maint, cvs, kpetro, katec_x, katec_y, lat, lon, detail_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(uni_id) DO UPDATE SET
                    name=excluded.name, brand=excluded.brand, address=excluded.address,
                    new_address=excluded.new_address, tel=excluded.tel, lpg=excluded.lpg,
                    car_wash=excluded.car_wash, maint=excluded.maint, cvs=excluded.cvs,
                    kpetro=excluded.kpetro, katec_x=excluded.katec_x, katec_y=excluded.katec_y,
                    lat=excluded.lat, lon=excluded.lon, detail_at=excluded.detail_at,
                    updated_at=excluded.updated_at
            """, (uid, d.get("OS_NM"), d.get("POLL_DIV_CO") or d.get("POLL_DIV_CD"),
                  d.get("VAN_ADR"), d.get("NEW_ADR"), d.get("TEL"), d.get("LPG_YN"),
                  d.get("CAR_WASH_YN"), d.get("MAINT_YN"), d.get("CVS_YN"), d.get("KPETRO_YN"),
                  _f(d.get("GIS_X_COOR")), _f(d.get("GIS_Y_COOR")), lat, lon, ts, ts))
            oil = d.get("OIL_PRICE") or []
            if isinstance(oil, dict):
                oil = [oil]
            for p in oil:
                price = _f(p.get("PRICE"))
                if price:
                    c.execute("INSERT OR REPLACE INTO prices VALUES (?, ?, ?, ?, ?)",
                              (uid, p.get("PRODCD"), price, p.get("TRADE_DT"), ts))
            c.commit()

    def save_search_results(self, records):
        """Save results of searchByName.do (no prices) and return their ids."""
        ts = _now()
        ids = []
        with self._lock:
            for r in records:
                uid = r.get("UNI_ID")
                if not uid:
                    continue
                lat, lon = katec_to_wgs84(r.get("GIS_X_COOR"), r.get("GIS_Y_COOR"))
                self.conn.execute("""
                    INSERT INTO stations(uni_id, name, brand, address, new_address, lpg,
                                         katec_x, katec_y, lat, lon, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(uni_id) DO UPDATE SET
                        name=excluded.name, brand=excluded.brand, address=excluded.address,
                        new_address=excluded.new_address, lat=excluded.lat, lon=excluded.lon,
                        updated_at=excluded.updated_at
                """, (uid, r.get("OS_NM"), r.get("POLL_DIV_CD"), r.get("VAN_ADR"), r.get("NEW_ADR"),
                      r.get("LPG_YN"), _f(r.get("GIS_X_COOR")), _f(r.get("GIS_Y_COOR")), lat, lon, ts))
                ids.append(uid)
            self.conn.commit()
        return ids

    def get_area_stations(self, area_code, prodcd):
        return self._query("""
            SELECT s.*, p.price, p.trade_dt, p.fetched_at
            FROM area_stations a
            JOIN stations s ON s.uni_id = a.uni_id
            LEFT JOIN prices p ON p.uni_id = a.uni_id AND p.prodcd = a.prodcd
            WHERE a.area_code=? AND a.prodcd=?
        """, (area_code, prodcd))

    def get_stations_by_ids(self, ids, prodcd):
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        return self._query(f"""
            SELECT s.*, p.price, p.trade_dt, p.fetched_at
            FROM stations s
            LEFT JOIN prices p ON p.uni_id = s.uni_id AND p.prodcd = ?
            WHERE s.uni_id IN ({marks})
        """, (prodcd, *ids))

    def get_station(self, uni_id):
        rows = self._query("SELECT * FROM stations WHERE uni_id=?", (uni_id,))
        return rows[0] if rows else None

    def get_station_prices(self, uni_id):
        return self._query("SELECT * FROM prices WHERE uni_id=? ORDER BY prodcd", (uni_id,))

    def get_price_history(self, uni_id, prodcd, limit=30):
        return self._query("""SELECT price, fetched_at FROM price_history
                              WHERE uni_id=? AND prodcd=? ORDER BY id DESC LIMIT ?""",
                           (uni_id, prodcd, limit))[::-1]

    def get_last_fetch_time(self, area_code, prodcd):
        rows = self._query("SELECT MAX(fetched_at) AS t FROM area_stations WHERE area_code=? AND prodcd=?",
                           (area_code, prodcd))
        return rows[0]["t"] if rows else None

    def db_summary(self):
        q = lambda sql: self._query(sql)[0]["n"]
        return {
            "stations": q("SELECT COUNT(*) AS n FROM stations"),
            "prices": q("SELECT COUNT(*) AS n FROM prices"),
            "history": q("SELECT COUNT(*) AS n FROM price_history"),
            "areas": q("SELECT COUNT(*) AS n FROM areas"),
        }

    def clear_all(self):
        with self._lock:
            for t in ("stations", "prices", "area_stations", "price_history", "national_avg", "areas"):
                self.conn.execute(f"DELETE FROM {t}")
            self.conn.commit()

    def close(self):
        self.conn.close()


# ============================================================================
# Sorting / filtering / analysis
# ============================================================================
def brand_name(code):
    return config.BRANDS.get(code or "", code or "-")


def sort_stations(rows, option):
    big = float("inf")
    if option == "Price (high → low)":
        return sorted(rows, key=lambda r: r.get("price") or -1, reverse=True)
    if option == "Name (A → Z)":
        return sorted(rows, key=lambda r: (r.get("name") or "").lower())
    if option == "Brand":
        return sorted(rows, key=lambda r: (brand_name(r.get("brand")), r.get("price") or big))
    return sorted(rows, key=lambda r: r.get("price") or big)          # default: price low->high


def filter_stations(rows, keyword):
    """Filter by station name, address or neighborhood (dong) keyword."""
    kw = (keyword or "").strip().lower()
    if not kw:
        return rows
    return [r for r in rows if kw in " ".join(
        str(r.get(k) or "") for k in ("name", "address", "new_address", "brand")).lower()
        or kw in brand_name(r.get("brand")).lower()]


def analyze(rows, national_avg=None):
    """Statistics for the current list of stations."""
    prices = [r["price"] for r in rows if r.get("price")]
    if not prices:
        return None
    cheapest = min((r for r in rows if r.get("price")), key=lambda r: r["price"])
    priciest = max((r for r in rows if r.get("price")), key=lambda r: r["price"])

    by_brand = {}
    for r in rows:
        if r.get("price"):
            by_brand.setdefault(brand_name(r.get("brand")), []).append(r["price"])
    brand_avg = sorted(((b, sum(v) / len(v), len(v)) for b, v in by_brand.items()), key=lambda x: x[1])

    avg = sum(prices) / len(prices)
    result = {
        "count": len(prices),
        "min": min(prices),
        "max": max(prices),
        "avg": avg,
        "median": statistics.median(prices),
        "stdev": statistics.pstdev(prices),
        "spread": max(prices) - min(prices),
        "cheapest": cheapest,
        "priciest": priciest,
        "brand_avg": brand_avg,
        "saving_50l": (max(prices) - min(prices)) * 50,
        "vs_national": None,
    }
    if national_avg:
        result["vs_national"] = avg - national_avg
    return result


def format_price(value):
    return f"₩{value:,.0f}" if value else "-"


def yn(value):
    return "Yes" if str(value).upper() == "Y" else "No"
