from __future__ import annotations

from dataclasses import dataclass

import httpx


FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName.text",
        "places.formattedAddress",
        "places.websiteUri",
        "places.googleMapsUri",
        "places.nationalPhoneNumber",
        "places.primaryType",
    ]
)


@dataclass(slots=True)
class PlaceResult:
    place_id: str
    business_name: str
    formatted_address: str
    website_url: str
    maps_url: str
    phone: str
    primary_type: str
    query: str
    zone: str


class GooglePlacesClient:
    def __init__(self, api_key: str, client: httpx.Client | None = None):
        if not api_key:
            raise RuntimeError("GOOGLE_PLACES_API_KEY is required")
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=20.0)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search_text(self, query: str, zone: str, max_results: int = 10) -> list[PlaceResult]:
        payload = {
            "textQuery": f"{query} en {zone}, Buenos Aires, Argentina",
            "languageCode": "es",
            "regionCode": "AR",
            "maxResultCount": max_results,
        }
        response = self.client.post(
            "https://places.googleapis.com/v1/places:searchText",
            headers={
                "X-Goog-Api-Key": self.api_key,
                "X-Goog-FieldMask": FIELD_MASK,
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        results = []
        for item in data.get("places", []):
            results.append(
                PlaceResult(
                    place_id=item.get("id", ""),
                    business_name=((item.get("displayName") or {}).get("text") or "").strip(),
                    formatted_address=item.get("formattedAddress", ""),
                    website_url=item.get("websiteUri", ""),
                    maps_url=item.get("googleMapsUri", ""),
                    phone=item.get("nationalPhoneNumber", ""),
                    primary_type=item.get("primaryType", ""),
                    query=query,
                    zone=zone,
                )
            )
        return results
