"""Look up US places (start/finish) locally, so the only network call is the route itself.

Source: US Census Bureau 2023 Gazetteer place file (public domain), shipped in data/.
"""
from __future__ import annotations

import csv
import os
import re
from typing import Dict, Optional, Tuple

GAZETTEER_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data",
    "2023_Gaz_place_national.txt",
)

_SUFFIXES = re.compile(
    r"\s+(city|town|village|borough|cdp|municipality|urban county|consolidated government|"
    r"metro government|metropolitan government|unified government|government|balance|county)\s*$",
    re.IGNORECASE,
)


def _normalise(name: str) -> str:
    name = name.strip().lower()
    while True:
        stripped = _SUFFIXES.sub("", name)
        if stripped == name:
            break
        name = stripped
    return re.sub(r"[^a-z0-9 ]+", "", name).strip()


class PlaceIndex:
    """In-memory index of US places keyed by (state, normalised name)."""

    def __init__(self, path: str = GAZETTEER_PATH):
        self.path = path
        self._index: Dict[Tuple[str, str], Tuple[float, float]] = {}
        self._load()

    def _load(self) -> None:
        with open(self.path, newline="", encoding="latin-1") as fh:
            reader = csv.DictReader(fh, delimiter="\t")
            for raw in reader:
                # The published header has trailing spaces on some columns.
                row = {(k or "").strip(): v for k, v in raw.items()}
                state = (row.get("USPS") or "").strip().upper()
                name = _normalise(row.get("NAME") or "")
                try:
                    lat = float(row["INTPTLAT"])
                    lon = float(row["INTPTLONG"])
                except (KeyError, TypeError, ValueError):
                    continue
                if state and name:
                    # First match wins; the gazetteer lists one row per place.
                    self._index.setdefault((state, name), (lon, lat))

    def lookup(self, city: str, state: str) -> Optional[Tuple[float, float]]:
        return self._index.get((state.strip().upper(), _normalise(city)))

    def resolve(self, query: str) -> Tuple[float, float, str]:
        """Resolve 'City, ST' (or 'City, State') to (lon, lat, label)."""
        if not query or "," not in query:
            raise ValueError(f"Use 'City, ST' format, got {query!r}")
        city, state = [part.strip() for part in query.rsplit(",", 1)]
        state = _state_code(state)
        point = self.lookup(city, state)
        if point is None:
            raise ValueError(f"Could not find a US place called {city!r} in {state!r}")
        return point[0], point[1], f"{city}, {state}"


_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
    "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV", "new hampshire": "NH",
    "new jersey": "NJ", "new mexico": "NM", "new york": "NY", "north carolina": "NC",
    "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
    "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN",
    "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY", "district of columbia": "DC",
}


def _state_code(state: str) -> str:
    state = state.strip()
    if len(state) == 2:
        return state.upper()
    return _STATES.get(state.lower(), state.upper())
