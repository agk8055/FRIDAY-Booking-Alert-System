"""BookMyShow internal showtimes API client and response parser."""

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger("BMSMonitor")

BMS_API_URL = "https://in.bookmyshow.com/api/movies-data/v4/showtimes-by-event/primary-dynamic"
BMS_REGIONS_URL = "https://in.bmscdn.com/discovery-catalog/response-cache/regions.json"

BMS_REGION_MAP: Dict[str, Tuple[str, str, str, str, str]] = {
    "chennai": ("CHEN", "chennai", "13.056", "80.206", "tf3"),
    "mumbai": ("MUMBAI", "mumbai", "19.076", "72.878", "te7"),
    "delhi-ncr": ("NCR", "delhi-ncr", "28.613", "77.209", "ttn"),
    "delhi": ("NCR", "delhi-ncr", "28.613", "77.209", "ttn"),
    "bengaluru": ("BANG", "bengaluru", "12.972", "77.594", "tdr"),
    "bangalore": ("BANG", "bengaluru", "12.972", "77.594", "tdr"),
    "hyderabad": ("HYD", "hyderabad", "17.385", "78.487", "tep"),
    "kolkata": ("KOLK", "kolkata", "22.573", "88.364", "tun"),
    "pune": ("PUNE", "pune", "18.520", "73.856", "te2"),
    "kochi": ("KOCH", "kochi", "9.932", "76.267", "t9z"),
}

DATE_STYLE_MAP: Dict[str, str] = {
    "date-selected": "BOOKABLE",
    "date-default": "AVAILABLE",
    "date-disabled": "NOT_OPEN",
}

_HEADER_PROFILES: Tuple[Dict[str, str], ...] = (
    {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
        ),
        "sec-ch-ua": '"Chromium";v="145", "Not:A-Brand";v="99"',
        "sec-ch-ua-platform": '"macOS"',
    },
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
        ),
        "sec-ch-ua": '"Chromium";v="145", "Not:A-Brand";v="99"',
        "sec-ch-ua-platform": '"Windows"',
    },
)

_REGIONS_CACHE: Optional[Dict[str, Tuple[str, str, str, str, str]]] = None


@dataclass
class APICategory:
    name: str
    price: str
    status: str


@dataclass
class APIShowtime:
    session_id: str
    date_code: str
    time: str
    time_code: str
    screen_attr: str
    avail_status: str
    categories: List[APICategory] = field(default_factory=list)


@dataclass
class APIVenue:
    venue_code: str
    venue_name: str
    showtimes: List[APIShowtime] = field(default_factory=list)


@dataclass
class ParsedBMSResponse:
    movie_name: str = ""
    language_format: str = ""
    event_code: str = ""
    response_date_code: str = ""
    is_error_screen: bool = False
    dates: Dict[str, str] = field(default_factory=dict)
    variant_event_codes: List[str] = field(default_factory=list)
    venues: List[APIVenue] = field(default_factory=list)


def _normalize_city_key(city_or_slug: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (city_or_slug or "").strip().lower()).strip("-")


def parse_regions_payload(raw_bytes: bytes) -> Dict[str, Tuple[str, str, str, str, str]]:
    """Decode regions.json (handling UTF-8 BOM) into a normalized city lookup map."""
    text = raw_bytes.decode("utf-8-sig")
    payload = json.loads(text)
    cities = payload.get("BookMyShow", {}).get("TopCities", [])
    mapping: Dict[str, Tuple[str, str, str, str, str]] = {}

    for city in cities:
        if not isinstance(city, dict):
            continue
        code = str(city.get("RegionCode", "")).strip()
        slug = str(city.get("RegionSlug", "")).strip().lower()
        lat = str(city.get("Lat", "")).strip()
        lon = str(city.get("Long", "")).strip()
        geohash = str(city.get("GeoHash", "")).strip()
        if not code or not slug:
            continue

        entry = (code, slug, lat, lon, geohash)
        for key in (slug, code.lower(), city.get("RegionName", "")):
            norm = _normalize_city_key(str(key))
            if norm:
                mapping[norm] = entry

        for alias in city.get("Alias", []) or []:
            alias_name = str(alias).split(":")[0]
            norm_alias = _normalize_city_key(alias_name)
            if norm_alias and norm_alias not in mapping:
                mapping[norm_alias] = entry

    return mapping


def fetch_regions_map(session: Any = None, timeout: int = 10) -> Dict[str, Tuple[str, str, str, str, str]]:
    """Fetch and cache BookMyShow TopCities region metadata, falling back to BMS_REGION_MAP."""
    global _REGIONS_CACHE
    if _REGIONS_CACHE is not None:
        return _REGIONS_CACHE

    client = session if session is not None else requests
    headers = {
        "User-Agent": _HEADER_PROFILES[0]["User-Agent"],
        "Accept": "application/json",
    }
    try:
        resp = client.get(BMS_REGIONS_URL, headers=headers, timeout=timeout)
        if getattr(resp, "status_code", 0) == 200:
            raw = getattr(resp, "content", None)
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            if isinstance(raw, (bytes, bytearray)):
                parsed = parse_regions_payload(bytes(raw))
                if parsed:
                    merged = dict(BMS_REGION_MAP)
                    merged.update(parsed)
                    _REGIONS_CACHE = merged
                    return _REGIONS_CACHE
    except Exception as exc:
        logger.debug(f"Could not fetch BMS regions.json ({exc}); using static region map.")

    return BMS_REGION_MAP


def resolve_bms_region(
    city_or_slug: str,
    session: Any = None,
) -> Optional[Tuple[str, str, str, str, str]]:
    """Resolve a city name or slug to (regionCode, regionSlug, lat, lon, geohash)."""
    key = _normalize_city_key(city_or_slug)
    if not key:
        return None
    if key in BMS_REGION_MAP:
        return BMS_REGION_MAP[key]
    regions = fetch_regions_map(session=session)
    return regions.get(key)


def build_api_headers(
    event_code: str,
    region_code: str,
    region_slug: str,
    lat: str,
    lon: str,
    geohash: str,
    profile_idx: int = 0,
) -> Dict[str, str]:
    """Build BookMyShow API headers using a rotating Chrome header profile."""
    profile = _HEADER_PROFILES[profile_idx % len(_HEADER_PROFILES)]
    return {
        "User-Agent": profile["User-Agent"],
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": f"https://in.bookmyshow.com/movies/{region_slug}/buytickets/{event_code}/",
        "sec-ch-ua": profile["sec-ch-ua"],
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": profile["sec-ch-ua-platform"],
        "x-app-code": "WEB",
        "x-region-code": region_code,
        "x-region-slug": region_slug,
        "x-geohash": geohash,
        "x-latitude": lat,
        "x-longitude": lon,
        "x-location-selection": "manual",
        "x-lsid": "",
    }


def build_api_params(
    event_code: str,
    date_code: str,
    region_code: str,
    lat: str,
    lon: str,
) -> Dict[str, str]:
    """Build query parameters for the primary-dynamic showtimes endpoint."""
    return {
        "eventCode": event_code,
        "dateCode": date_code or "",
        "isDesktop": "true",
        "regionCode": region_code,
        "xLocationShared": "false",
        "memberId": "",
        "lsId": "",
        "subCode": "",
        "lat": lat,
        "lon": lon,
    }


def _extract_showtimes_from_card(card: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract showtime chips from showtimes[] or fallback showtimesSections[].showtimes[]."""
    chips = card.get("showtimes")
    if isinstance(chips, list) and chips:
        return chips
    flattened: List[Dict[str, Any]] = []
    for section in card.get("showtimesSections", []) or []:
        if isinstance(section, dict):
            sec_chips = section.get("showtimes")
            if isinstance(sec_chips, list):
                flattened.extend(sec_chips)
    return flattened


def parse_api_payload(payload: Dict[str, Any]) -> ParsedBMSResponse:
    """Parse a BookMyShow primary-dynamic JSON response into structured data."""
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    result = ParsedBMSResponse()

    addl_root = data.get("additionalData", {}) if isinstance(data.get("additionalData"), dict) else {}
    result.event_code = str(addl_root.get("eventCode", "")).strip()
    result.response_date_code = str(addl_root.get("dateCode", "")).strip()

    header = data.get("header", {})
    if isinstance(header, dict):
        title_obj = header.get("title", {})
        if isinstance(title_obj, dict) and title_obj.get("text"):
            result.movie_name = str(title_obj["text"]).strip()

    for widget in data.get("topStickyWidgets", []) or []:
        if not isinstance(widget, dict):
            continue
        wtype = widget.get("type")
        if wtype == "horizontal-block-list":
            for item in widget.get("data", []) or []:
                if not isinstance(item, dict):
                    continue
                dc = str(item.get("id", "")).strip()
                if dc:
                    style = str(item.get("styleId", ""))
                    result.dates[dc] = DATE_STYLE_MAP.get(style, "UNKNOWN")
        elif wtype == "horizontal-text-list":
            for item in widget.get("data", []) or []:
                if not isinstance(item, dict):
                    continue
                for row in item.get("leftText", {}).get("data", []) or []:
                    for comp in row.get("components", []) or []:
                        txt = str(comp.get("text", "")).strip()
                        if "•" in txt:
                            result.language_format = txt

    bs = data.get("bottomSheetData", {}) if isinstance(data.get("bottomSheetData"), dict) else {}
    fmt_selector = bs.get("format-selector", {}) if isinstance(bs.get("format-selector"), dict) else {}
    for widget in fmt_selector.get("widgets", []) or []:
        if not isinstance(widget, dict):
            continue
        wtype = widget.get("type")
        if wtype == "vertical-text-list" and not result.movie_name:
            for d in widget.get("data", []) or []:
                if isinstance(d, dict) and d.get("styleId") == "bottomsheet-subtitle" and d.get("text"):
                    result.movie_name = str(d["text"]).strip()
        elif wtype == "chip-list":
            for chip in widget.get("data", []) or []:
                if not isinstance(chip, dict):
                    continue
                cta_addl = chip.get("cta", {}).get("additionalData", {})
                code = str(cta_addl.get("eventCode", "")).strip()
                if re.fullmatch(r"ET\d{5,}", code) and code not in result.variant_event_codes:
                    result.variant_event_codes.append(code)

    for widget in data.get("showtimeWidgets", []) or []:
        if not isinstance(widget, dict):
            continue
        if widget.get("type") == "errorScreen":
            result.is_error_screen = True
            continue
        if widget.get("type") != "groupList":
            continue

        for group in widget.get("data", []) or []:
            if not isinstance(group, dict) or group.get("type") != "venueGroup":
                continue
            for card in group.get("data", []) or []:
                if not isinstance(card, dict) or card.get("type") != "venue-card":
                    continue
                v_addl = card.get("additionalData", {}) if isinstance(card.get("additionalData"), dict) else {}
                venue_code = str(v_addl.get("venueCode", "")).strip().upper()
                venue_name = str(v_addl.get("venueName") or v_addl.get("regionalName") or "Unknown").strip()
                venue = APIVenue(venue_code=venue_code, venue_name=venue_name)

                for chip in _extract_showtimes_from_card(card):
                    if not isinstance(chip, dict):
                        continue
                    sa = chip.get("additionalData", {}) if isinstance(chip.get("additionalData"), dict) else {}
                    dc = str(sa.get("showDateCode") or sa.get("dateCode") or "").strip()
                    if not dc:
                        cutoff = str(sa.get("cutOffDateTime", ""))
                        if re.match(r"^\d{8}", cutoff):
                            dc = cutoff[:8]

                    cta_fmt = chip.get("cta", {}).get("analytics", {}).get("format", "")
                    screen_attr = str(chip.get("screenAttr") or sa.get("attributes") or cta_fmt or "").strip()

                    show = APIShowtime(
                        session_id=str(sa.get("sessionId", "")),
                        date_code=dc,
                        time=str(chip.get("title") or sa.get("showTime") or "").strip(),
                        time_code=str(sa.get("showTimeCode", "")).strip(),
                        screen_attr=screen_attr,
                        avail_status=str(sa.get("availStatus", "")).strip(),
                    )
                    for cat in sa.get("categories", []) or []:
                        if isinstance(cat, dict):
                            show.categories.append(
                                APICategory(
                                    name=str(cat.get("priceDesc", "")),
                                    price=str(cat.get("curPrice", "0")),
                                    status=str(cat.get("availStatus", "")),
                                )
                            )
                    venue.showtimes.append(show)

                if venue.showtimes:
                    result.venues.append(venue)

    return result
