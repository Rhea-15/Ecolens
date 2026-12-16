import math
from typing import Optional

from .config import facilities

# Maps nearby localities/suburbs to broader city/region keywords in facilities.json
NEARBY_REGION_ALIASES: dict[str, list[str]] = {
    "andheri": ["mumbai", "andheri", "jogeshwari", "kurla", "ghatkopar"],
    "bandra": ["mumbai", "andheri", "kurla", "ghatkopar"],
    "borivali": ["mumbai", "kandivali", "vasai"],
    "kandivali": ["mumbai", "kandivali", "borivali", "vasai"],
    "malad": ["mumbai", "kandivali", "jogeshwari"],
    "goregaon": ["mumbai", "jogeshwari", "kandivali", "andheri"],
    "jogeshwari": ["mumbai", "jogeshwari", "andheri"],
    "kurla": ["mumbai", "kurla", "ghatkopar", "andheri", "navi mumbai"],
    "ghatkopar": ["mumbai", "ghatkopar", "kurla", "andheri", "navi mumbai"],
    "dadar": ["mumbai", "kurla", "andheri", "navi mumbai"],
    "worli": ["mumbai", "andheri", "kurla"],
    "colaba": ["mumbai", "navi mumbai"],
    "vashi": ["navi mumbai", "vashi", "pawane", "mahape", "mumbai"],
    "mahape": ["navi mumbai", "mahape", "pawane", "vashi", "thane"],
    "pawane": ["navi mumbai", "pawane", "mahape", "vashi", "thane"],
    "thane": ["thane", "bhiwandi", "navi mumbai", "mahape", "pawane", "mumbai"],
    "bhiwandi": ["bhiwandi", "thane", "navi mumbai"],
    "vasai": ["vasai", "palghar", "mumbai", "kandivali"],
    "virar": ["vasai", "palghar", "mumbai"],
    "palghar": ["palghar", "vasai"],
    "pune": ["pune", "shirur"],
}

# Approximate coordinates for typed locality queries when GPS coords aren't provided
LOCALITY_COORDS: dict[str, tuple[float, float]] = {
    "andheri": (19.1159, 72.8542),
    "kandivali": (19.2077, 72.8292),
    "charkop": (19.2077, 72.8292),
    "ghatkopar": (19.0857, 72.9084),
    "kurla": (19.0726, 72.8794),
    "vashi": (19.0632, 72.9988),
    "pawane": (19.1099, 73.0198),
    "mahape": (19.1099, 73.0198),
    "navi mumbai": (19.0330, 73.0297),
    "mumbai": (19.0760, 72.8777),
    "thane": (19.2183, 72.9781),
    "bhiwandi": (19.3026, 73.0588),
    "vasai": (19.3711, 72.8920),
    "pune": (18.5204, 73.8567),
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _resolve_reference_coords(
    query: str, lat: Optional[float], lon: Optional[float]
) -> Optional[tuple[float, float]]:
    if lat is not None and lon is not None:
        return (lat, lon)
    q = query.strip().lower()
    if not q:
        return None
    for key, coords in LOCALITY_COORDS.items():
        if key in q or q in key:
            return coords
    return None


def _expanded_terms(query: str) -> list[str]:
    q = query.strip().lower()
    if not q:
        return []
    terms = [q]
    for key, aliases in NEARBY_REGION_ALIASES.items():
        if key in q or q in key:
            for alias in aliases:
                if alias not in terms:
                    terms.append(alias)
    return terms


def search_facilities(
    location: str,
    category: str,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
) -> list[dict]:
    """
    Rule-based filter. Matches user location (city, locality, PIN, state, name,
    or address) plus nearby MMR localities when applicable, sorted nearest-first
    when reference coordinates are available.
    """
    q = location.strip().lower()
    terms = _expanded_terms(location)
    cat = category.strip().lower()
    ref_coords = _resolve_reference_coords(location, lat, lon)
    ranked: list[tuple[int, float, int, dict]] = []

    for f in facilities():
        haystack = " ".join(
            [f["name"], f["address"], f.get("city", ""), f.get("state", "")]
        ).lower()

        text_match = not terms or any(term in haystack for term in terms)

        accepts_lower = [a.lower() for a in f.get("accepts", [])]
        if cat in ("", "all items"):
            category_match = True
            category_rank = 0
        elif cat in accepts_lower:
            category_match = True
            category_rank = 0
        elif not accepts_lower:
            # Source did not list specific categories; keep as a candidate to confirm by phone
            category_match = True
            category_rank = 1
        else:
            category_match = False
            category_rank = 2

        if not (text_match and category_match):
            continue

        item = dict(f)
        direct_rank = 0 if (not q or q in haystack) else 1

        if ref_coords is not None and "lat" in f and "lon" in f:
            dist = round(_haversine_km(ref_coords[0], ref_coords[1], f["lat"], f["lon"]), 1)
            item["distance_km"] = dist
            ranked.append((category_rank, dist, direct_rank, item))
        else:
            ranked.append((category_rank, 0.0, direct_rank, item))

    ranked.sort(key=lambda entry: (entry[0], entry[1], entry[2]))
    return [entry[3] for entry in ranked]
