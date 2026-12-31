"""Provider-backed nearby healthcare result contracts."""

from pydantic import BaseModel, ConfigDict, Field


class ResolvedLocation(BaseModel):
    formatted_address: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

    model_config = ConfigDict(extra="forbid")


class NearbyFacility(BaseModel):
    place_id: str
    name: str
    category: str
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    distance_meters: int | None = None
    rating: float | None = None
    phone: str | None = None
    maps_uri: str | None = None

    model_config = ConfigDict(extra="forbid")
