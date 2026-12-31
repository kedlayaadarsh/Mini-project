# Healthcare workspace modules

The workspace uses the existing PostgreSQL records. The additive Alembic revision `20261230_0005` adds appointments, reminder notes, document metadata, and the optional document-to-appointment link.

## Google Places configuration

Nearby Healthcare uses Google's Places API (New) Text Search and Geocoding API from the FastAPI server. Set `GOOGLE_PLACES_API_KEY` in `backend/.env` to a key with both APIs enabled and billing configured. Keep this key server-side; do not put it in frontend `VITE_*` settings. Restrict the key to Places API and Geocoding API, and, where Google Cloud configuration permits, the server environment's outbound IPs. When the setting is empty, the endpoints return HTTP 503; they do not return sample locations.

The nearby request uses a response field mask for returned place data and category filtering through `includedType`/`strictTypeFiltering`. Manual locality search first resolves the entered city or area through the Geocoding API, then sends those coordinates as the Places location bias. Device coordinates are sent only after the user explicitly selects Use my location; coordinates are not persisted. The browser map displays Google Places results on OpenStreetMap tiles; map tiles are fetched directly by the browser and the map carries OpenStreetMap attribution. Directions open Google's provider URI when supplied, otherwise a Google Maps search URL based on the returned place ID.

## Reminder notifications

Reminder schedules are stored and medication actions are recorded separately. Browser notifications require an explicit permission action and are checked only while Medi AI remains open. No service worker or server-side push delivery is implemented, so closed-browser and background delivery are not guaranteed. A delivered notification is not treated as evidence that medication was taken.

## Private documents

Healthcare documents share the existing private upload storage and generated filename format used by prescription uploads. The API streams previews and downloads from an already-open, validated file descriptor. Document metadata responses never contain storage keys or filesystem paths.
