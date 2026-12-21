"""
collector.py - Data collection from the Opinet open API (Korea National Oil Corporation).

Every function returns plain Python lists/dicts (raw API records) and raises
CollectorError with a readable message when something goes wrong.
"""
import logging
import requests

import config

log = logging.getLogger(__name__)


class CollectorError(Exception):
    """Raised when the Opinet API cannot be reached or returns an error."""


_session = requests.Session()
_session.headers.update({"User-Agent": f"{config.APP_NAME}/{config.APP_VERSION}"})


def _request(endpoint: str, **params) -> list:
    """Call an Opinet endpoint and return the RESULT.OIL list."""
    params = {"code": config.API_KEY, "out": "json", **params}
    url = f"{config.API_BASE_URL}/{endpoint}"
    log.info("GET %s %s", url, {k: v for k, v in params.items() if k != "code"})
    try:
        resp = _session.get(url, params=params, timeout=config.REQUEST_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise CollectorError(f"Network error while calling Opinet ({endpoint}): {exc}") from exc

    try:
        data = resp.json()
    except ValueError as exc:
        # Opinet answers with HTML/text when the key is invalid or not yet active
        snippet = resp.text.strip()[:150]
        raise CollectorError(
            f"Opinet returned an invalid response for {endpoint}. "
            f"Check that the API key is valid. Response: {snippet}"
        ) from exc

    oil = data.get("RESULT", {}).get("OIL", [])
    if isinstance(oil, dict):          # single result comes back as an object
        oil = [oil]
    return oil


# ----------------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------------
def fetch_national_average() -> list:
    """Nationwide average price per fuel type (today)."""
    return _request("avgAllPrice.do")


def fetch_sido_average(prodcd: str) -> list:
    """Average price per province for one fuel type."""
    return _request("avgSidoPrice.do", prodcd=prodcd)


def fetch_districts(sido_code: str) -> list:
    """Districts (Si/Gun/Gu) inside a province. Each item: AREA_CD, AREA_NM."""
    return _request("areaCode.do", area=sido_code)


def fetch_cheapest_in_area(area_code: str, prodcd: str, count: int = None) -> list:
    """Cheapest stations in a province (2 digits) or district (4 digits)."""
    count = count or config.MAX_STATIONS_PER_AREA
    return _request("lowTop10.do", prodcd=prodcd, area=area_code, cnt=count)


def search_by_name(name: str, sido_code: str = "") -> list:
    """Search stations by (part of) their name, optionally inside a province."""
    params = {"osnm": name}
    if sido_code:
        params["area"] = sido_code
    return _request("searchByName.do", **params)


def fetch_station_detail(uni_id: str) -> dict:
    """Full details of a single station (address, phone, facilities, all prices)."""
    result = _request("detailById.do", id=uni_id)
    if not result:
        raise CollectorError(f"No details found for station {uni_id}")
    return result[0]


def check_connection() -> bool:
    """Quick connectivity/API-key check."""
    try:
        return bool(fetch_national_average())
    except CollectorError:
        return False
