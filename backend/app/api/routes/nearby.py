"""Google Places proxy; the credential is only read by the backend."""

from math import asin, cos, radians, sin, sqrt
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.models import User
from app.schemas.nearby import NearbyFacility, ResolvedLocation

router = APIRouter(prefix="/nearby-healthcare", tags=["nearby healthcare"])
PlaceCategory = Literal["hospital", "clinic", "pharmacy"]


def _distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    earth_radius = 6_371_000
    delta_lat, delta_lon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(delta_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(delta_lon / 2) ** 2
    return round(earth_radius * 2 * asin(sqrt(a)))


@router.get("/resolve-location", response_model=ResolvedLocation)
async def resolve_location(
    query: str = Query(min_length=2, max_length=200),
    current_user: User = Depends(get_current_user),
):
    """Resolve a user-entered locality to coordinates without persisting it."""
    del current_user
    key = settings.google_places_api_key.get_secret_value().strip() if settings.google_places_api_key else ""
    if not key:
        raise HTTPException(status_code=503, detail="Nearby healthcare search is not configured")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"address": query.strip(), "key": key},
            )
        if response.is_error:
            raise HTTPException(status_code=502, detail="Location lookup is temporarily unavailable")
        payload = response.json()
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=502, detail="Location lookup is temporarily unavailable") from None

    if payload.get("status") == "ZERO_RESULTS":
        raise HTTPException(status_code=404, detail="No matching location was found")
    if payload.get("status") != "OK":
        # Provider error_message may contain account or configuration details.
        raise HTTPException(status_code=502, detail="Location lookup is temporarily unavailable")
    try:
        result = payload["results"][0]
        location = result["geometry"]["location"]
        return ResolvedLocation(
            formatted_address=result["formatted_address"],
            latitude=location["lat"],
            longitude=location["lng"],
        )
    except (IndexError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=502, detail="Location lookup is temporarily unavailable") from None


@router.get("", response_model=list[NearbyFacility])
async def search_nearby_healthcare(
    q: str = Query(min_length=2, max_length=200),
    category: PlaceCategory = Query(default="hospital"),
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    current_user: User = Depends(get_current_user),
):
    del current_user
    key = settings.google_places_api_key.get_secret_value().strip() if settings.google_places_api_key else ""
    if not key:
        raise HTTPException(status_code=503, detail="Nearby healthcare search is not configured")
    if (latitude is None) != (longitude is None):
        raise HTTPException(status_code=422, detail="Latitude and longitude must be supplied together")

    included_type = {"hospital": "hospital", "clinic": "medical_clinic", "pharmacy": "pharmacy"}[category]
    body: dict = {"textQuery": q, "includedType": included_type, "strictTypeFiltering": True, "maxResultCount": 20}
    if latitude is not None and longitude is not None:
        body["locationBias"] = {"circle": {"center": {"latitude": latitude, "longitude": longitude}, "radius": 10_000.0}}
    headers = {
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.location,places.rating,places.internationalPhoneNumber,places.googleMapsUri,places.types",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post("https://places.googleapis.com/v1/places:searchText", json=body, headers=headers)
        if response.is_error:
            raise HTTPException(status_code=502, detail="Nearby healthcare provider is unavailable")
        payload = response.json()
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=502, detail="Nearby healthcare provider is unavailable") from None

    results = []
    for place in payload.get("places", []):
        location = place.get("location") or {}
        place_lat, place_lon = location.get("latitude"), location.get("longitude")
        distance = None
        if latitude is not None and longitude is not None and isinstance(place_lat, (int, float)) and isinstance(place_lon, (int, float)):
            distance = _distance_meters(latitude, longitude, place_lat, place_lon)
        display_name = place.get("displayName") or {}
        results.append(NearbyFacility(
            place_id=place.get("id", ""),
            name=display_name.get("text", ""),
            category=category,
            address=place.get("formattedAddress"),
            latitude=place_lat,
            longitude=place_lon,
            distance_meters=distance,
            rating=place.get("rating"),
            phone=place.get("internationalPhoneNumber"),
            maps_uri=place.get("googleMapsUri"),
        ))
    return [place for place in results if place.place_id and place.name]
