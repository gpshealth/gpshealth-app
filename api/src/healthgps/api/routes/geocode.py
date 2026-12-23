"""Address search: turns text the user typed into places on the map."""

import asyncio
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from healthgps.api.schemas import GeocodeResult
from healthgps.api.settings import api_settings

router = APIRouter()

# The provider's usage policy allows about one request a second, so searches are spaced out.
MIN_SECONDS_BETWEEN_REQUESTS = 1.0
_lock = asyncio.Lock()
_last_request = 0.0


def _search(query: str) -> list[dict]:
    """Ask the provider (Nominatim's search format). Blocks, so call it in a thread."""
    params = urllib.parse.urlencode({"q": query, "format": "jsonv2", "limit": 5})
    request = urllib.request.Request(
        f"{api_settings.geocoder_url}?{params}",
        headers={"User-Agent": api_settings.geocoder_user_agent},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


@router.get("/geocode")
async def geocode(
    q: Annotated[str, Query(min_length=3, max_length=200, description="An address or place")],
) -> list[GeocodeResult]:
    """Places matching an address, best first. Open to everyone, like the map itself.

    The browser never talks to the provider: it asks here, so the provider can be changed
    in settings. What was searched for is not logged or stored.
    """
    global _last_request
    async with _lock:
        wait = _last_request + MIN_SECONDS_BETWEEN_REQUESTS - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            places = await asyncio.to_thread(_search, q)
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            raise HTTPException(
                status_code=502, detail="The address search is unavailable"
            ) from error
        finally:
            _last_request = time.monotonic()

    results = []
    for place in places:
        # The provider's bounding box is [south, north, west, east], as text.
        box = place.get("boundingbox")
        bbox = None
        if box:
            south, north, west, east = (float(value) for value in box)
            bbox = [west, south, east, north]
        results.append(
            GeocodeResult(
                label=place["display_name"],
                lon=float(place["lon"]),
                lat=float(place["lat"]),
                bbox=bbox,
            )
        )
    return results
