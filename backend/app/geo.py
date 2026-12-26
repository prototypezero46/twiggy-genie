import math

from .errors import AppError

CITY_CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
_ALIASES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi", "madras": "Chennai"}

ROAD_FACTOR = 1.3
KM_PER_HOUR = 25


def canonical_city(name: str) -> str:
    key = name.strip().lower()
    for city in CITY_CENTRES:
        if city.lower() == key:
            return city
    if key in _ALIASES:
        return _ALIASES[key]
    raise AppError("UNKNOWN_CITY", f"Twiggy delivers in {', '.join(CITY_CENTRES)}.", 422)


def travel_minutes(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    """Rider travel time: straight-line distance, stretched for roads, at average city speed."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    )
    km = 2 * 6371 * math.asin(math.sqrt(a)) * ROAD_FACTOR
    return max(1, math.ceil(km / KM_PER_HOUR * 60))
