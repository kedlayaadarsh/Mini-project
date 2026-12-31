import { useMemo, useRef, useState } from 'react';
import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet';
import { AlertCircle, LocateFixed, MapPin, Navigation, RefreshCw, Search, X } from 'lucide-react';
import { ApiError } from '../../services/api';
import { WorkspaceStatus } from './WorkspaceStatus';
import { workspaceService, type NearbyFacility } from './workspaceService';

type Coordinates = { latitude: number; longitude: number };
type Category = 'hospital' | 'clinic' | 'pharmacy';
type LocationState = 'idle' | 'locating' | 'ready' | 'denied' | 'unavailable' | 'unsupported';

const categoryLabels: Record<Category, string> = {
  hospital: 'hospitals',
  clinic: 'clinics',
  pharmacy: 'pharmacies',
};

function isValidCoordinates(value: Coordinates): boolean {
  return Number.isFinite(value.latitude) && Number.isFinite(value.longitude)
    && value.latitude >= -90 && value.latitude <= 90
    && value.longitude >= -180 && value.longitude <= 180;
}

function safeSearchError(cause: unknown): string {
  if (cause instanceof ApiError && cause.status === 404) {
    return "We couldn't find that city or area. Check the spelling and try again.";
  }
  return 'Healthcare search is temporarily unavailable. Please try again.';
}

export function NearbyHealthcarePage() {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<Category>('hospital');
  const [coordinates, setCoordinates] = useState<Coordinates | undefined>();
  const [selectedArea, setSelectedArea] = useState('');
  const [items, setItems] = useState<NearbyFacility[]>([]);
  const [selected, setSelected] = useState('');
  const [hasSearched, setHasSearched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [locationState, setLocationState] = useState<LocationState>('idle');
  const [error, setError] = useState('');
  const requestInFlight = useRef(false);

  async function fetchFacilities(nextCoordinates: Coordinates, area: string, nextCategory: Category) {
    if (!isValidCoordinates(nextCoordinates)) {
      throw new Error('Location coordinates are invalid.');
    }
    const found = await workspaceService.nearby(categoryLabels[nextCategory], nextCategory, nextCoordinates);
    setCoordinates(nextCoordinates);
    setSelectedArea(area);
    setItems(found);
    setSelected(found[0]?.place_id ?? '');
    setCategory(nextCategory);
    setHasSearched(true);
    setLocationState('ready');
  }

  async function searchManual(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const locationQuery = query.trim();
    if (requestInFlight.current) return;
    if (!locationQuery) {
      setError('Enter a city or locality to search.');
      return;
    }
    requestInFlight.current = true;
    setBusy(true);
    setError('');
    try {
      const resolved = await workspaceService.resolveNearbyLocation(locationQuery);
      const nextCoordinates = { latitude: resolved.latitude, longitude: resolved.longitude };
      if (!isValidCoordinates(nextCoordinates)) throw new Error('Location coordinates are invalid.');
      await fetchFacilities(nextCoordinates, resolved.formatted_address, category);
    } catch (cause) {
      setError(safeSearchError(cause));
      setCoordinates(undefined);
      setSelectedArea('');
      setSelected('');
      setHasSearched(true);
      setItems([]);
    } finally {
      requestInFlight.current = false;
      setBusy(false);
    }
  }

  function locate(retryAfterSettings = false) {
    if (requestInFlight.current) return;
    setError('');
    if (locationState === 'denied' && !retryAfterSettings) {
      setError('Location access was denied. Enable it in browser settings, then choose Retry location, or search manually.');
      return;
    }
    if (!navigator.geolocation) {
      setLocationState('unsupported');
      setError("Your browser doesn't support location. Search manually instead.");
      return;
    }
    requestInFlight.current = true;
    setLocationState('locating');
    setBusy(true);
    try {
      navigator.geolocation.getCurrentPosition(
        async (position) => {
          const nextCoordinates = {
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
          };
          if (!isValidCoordinates(nextCoordinates)) {
            setLocationState('unavailable');
            setError("We couldn't determine your location. Please try again or search manually.");
            requestInFlight.current = false;
            setBusy(false);
            return;
          }
          try {
            await fetchFacilities(nextCoordinates, 'Your current location', category);
          } catch {
            setError('Healthcare search is temporarily unavailable. Please try again.');
          } finally {
            requestInFlight.current = false;
            setBusy(false);
          }
        },
        (cause) => {
          if (cause.code === cause.PERMISSION_DENIED) {
            setLocationState('denied');
            setError('Location access was denied. You can enable it in your browser settings or search manually.');
          } else if (cause.code === cause.TIMEOUT) {
            setLocationState('unavailable');
            setError('Location request timed out. Please try again or search manually.');
          } else {
            setLocationState('unavailable');
            setError("We couldn't determine your location. Please try again or search manually.");
          }
          requestInFlight.current = false;
          setBusy(false);
        },
        { enableHighAccuracy: false, timeout: 12_000, maximumAge: 120_000 },
      );
    } catch {
      setLocationState('unavailable');
      setError("We couldn't determine your location. Please try again or search manually.");
      requestInFlight.current = false;
      setBusy(false);
    }
  }

  function changeCategory(nextCategory: Category) {
    if (!coordinates || !hasSearched) {
      setCategory(nextCategory);
      return;
    }
    if (requestInFlight.current) return;
    requestInFlight.current = true;
    setBusy(true);
    setError('');
    void fetchFacilities(coordinates, selectedArea, nextCategory)
      .catch(() => {
        setItems([]);
        setError('Healthcare search is temporarily unavailable. Please try again.');
      })
      .finally(() => {
        requestInFlight.current = false;
        setBusy(false);
      });
  }

  function clearSearch() {
    if (requestInFlight.current) return;
    setQuery('');
    setCoordinates(undefined);
    setSelectedArea('');
    setItems([]);
    setSelected('');
    setHasSearched(false);
    setLocationState('idle');
    setError('');
  }

  const center = useMemo<[number, number] | null>(() => {
    if (coordinates) return [coordinates.latitude, coordinates.longitude];
    const first = items.find((item) => item.latitude != null && item.longitude != null);
    return first ? [first.latitude as number, first.longitude as number] : null;
  }, [coordinates, items]);

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-blue-700">Local care directory</p>
          <h2 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">Nearby healthcare</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">Find hospitals, clinics and pharmacies around a place you choose. Your device location is used only after you ask for it.</p>
        </div>
        <span className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600">10 km search area</span>
      </section>

      <section className="ui-panel grid gap-4 p-4 sm:p-5">
        <form className="grid gap-3 lg:grid-cols-[minmax(14rem,1fr)_12rem_auto_auto]" onSubmit={(event) => void searchManual(event)}>
          <label className="min-w-0">
            <span className="mb-1.5 block text-xs font-semibold text-slate-700">City or locality</span>
            <span className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 focus-within:border-blue-600 focus-within:ring-2 focus-within:ring-blue-100">
              <Search aria-hidden="true" className="h-4 w-4 shrink-0 text-slate-400" />
              <input aria-label="Location search" autoComplete="postal-code" className="ui-field min-w-0 flex-1 border-0 bg-transparent px-0 outline-none focus:shadow-none" disabled={busy} onChange={(event) => setQuery(event.target.value)} placeholder="e.g. Boston or Back Bay" value={query} />
            </span>
          </label>
          <label>
            <span className="mb-1.5 block text-xs font-semibold text-slate-700">Facility type</span>
            <select aria-label="Facility category" className="ui-field w-full px-3 text-sm" disabled={busy} onChange={(event) => changeCategory(event.target.value as Category)} value={category}>
              <option value="hospital">Hospitals</option>
              <option value="clinic">Clinics</option>
              <option value="pharmacy">Pharmacies</option>
            </select>
          </label>
          <div className="flex items-end">
            <button className="ui-button ui-button-primary w-full lg:w-auto" disabled={busy || !query.trim()} type="submit"><Search aria-hidden="true" className="h-4 w-4" />Search area</button>
          </div>
          <div className="flex items-end">
            <button aria-describedby="location-privacy-note" className="ui-button ui-button-secondary w-full lg:w-auto" disabled={busy} onClick={() => locate()} type="button"><LocateFixed aria-hidden="true" className="h-4 w-4" />Use my location</button>
          </div>
        </form>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
          <div aria-live="polite" className="min-h-5 text-sm">
            {busy ? <span className="inline-flex items-center gap-2 text-blue-800"><span aria-hidden="true" className="h-4 w-4 animate-spin rounded-full border-2 border-blue-200 border-t-blue-700" />{locationState === 'locating' ? 'Finding healthcare facilities near you…' : 'Searching selected area…'}</span>
              : selectedArea ? <span className="inline-flex items-center gap-2 text-slate-700"><MapPin aria-hidden="true" className="h-4 w-4 text-blue-700" />Search area: <strong className="font-semibold">{selectedArea}</strong></span>
                : <span className="text-slate-500">Choose a city or request your device location to begin.</span>}
          </div>
          <div className="flex items-center gap-2">
            {hasSearched && <button className="ui-button ui-button-secondary min-h-9 px-3 text-xs" disabled={busy} onClick={() => { if (coordinates) { requestInFlight.current = true; setBusy(true); void fetchFacilities(coordinates, selectedArea, category).catch(() => setError('Healthcare search is temporarily unavailable. Please try again.')).finally(() => { requestInFlight.current = false; setBusy(false); }); } }} type="button"><RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />Refresh results</button>}
            {(query || hasSearched) && <button className="ui-button ui-button-secondary min-h-9 px-3 text-xs" disabled={busy} onClick={clearSearch} type="button"><X aria-hidden="true" className="h-3.5 w-3.5" />Clear search</button>}
          </div>
        </div>
        <p className="text-xs text-slate-500" id="location-privacy-note">Location permission is requested only after selecting “Use my location”. A location search is sent only for this healthcare lookup and is not saved.</p>
      </section>

      {error && <WorkspaceStatus tone="error"><span className="inline-flex items-start gap-2"><AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />{error}</span></WorkspaceStatus>}
      {locationState === 'denied' && !busy && <button className="ui-button ui-button-secondary" onClick={() => locate(true)} type="button"><LocateFixed aria-hidden="true" className="h-4 w-4" />Retry location after enabling browser access</button>}

      <section className="grid gap-4 lg:grid-cols-[minmax(18rem,0.9fr)_minmax(0,1.1fr)]">
        <div className="ui-panel min-w-0 overflow-hidden">
          <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-4 sm:px-5">
            <div><h3 className="font-semibold text-slate-950">Healthcare facilities</h3><p className="mt-1 text-xs text-slate-500">Provider results only · {items.length} found</p></div>
            <span aria-label={`Showing ${categoryLabels[category]}`} className="rounded-full bg-blue-50 px-2.5 py-1 text-xs font-semibold capitalize text-blue-800">{categoryLabels[category]}</span>
          </div>
          {busy ? <div aria-label="Loading healthcare facilities" className="space-y-3 p-4" role="status"><div className="h-20 animate-pulse rounded-lg bg-slate-100" /><div className="h-20 animate-pulse rounded-lg bg-slate-100" /></div>
            : items.length ? <ul className="max-h-[65vh] divide-y divide-slate-100 overflow-y-auto">{items.map((item) => {
              const directions = item.maps_uri || `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(item.name + ' ' + (item.address ?? ''))}&query_place_id=${encodeURIComponent(item.place_id)}`;
              return <li className={`p-4 sm:px-5 ${selected === item.place_id ? 'bg-blue-50/60' : ''}`} key={item.place_id}>
                <div className="flex items-start justify-between gap-3"><div className="min-w-0"><h4 className="font-semibold text-slate-950">{item.name}</h4><p className="mt-1 text-xs capitalize text-slate-500">{item.category.replace(/_/g, ' ')}</p></div>{item.rating != null && <span className="shrink-0 rounded-full bg-amber-50 px-2 py-1 text-xs font-medium text-amber-800">Rating {item.rating}</span>}</div>
                {item.address && <p className="mt-3 flex gap-2 text-sm leading-5 text-slate-700"><MapPin aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />{item.address}</p>}
                <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-slate-500">{item.distance_meters != null && <span>{item.distance_meters < 1000 ? `${item.distance_meters} m` : `${(item.distance_meters / 1000).toFixed(1)} km`} away</span>}{item.phone && <a className="font-medium text-blue-700 hover:text-blue-900" href={`tel:${item.phone}`}>{item.phone}</a>}{item.distance_meters == null && <span>Distance unavailable</span>}</div>
                <div className="mt-3 flex items-center gap-3"><button aria-pressed={selected === item.place_id} className="rounded-md px-2 py-1 text-xs font-semibold text-blue-700 hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600" onClick={() => setSelected(item.place_id)} type="button">Show on map</button><a className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-blue-700 hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600" href={directions} rel="noreferrer" target="_blank"><Navigation aria-hidden="true" className="h-3.5 w-3.5" />Directions</a></div>
              </li>;
            })}</ul>
              : <div className="px-5 py-12 text-center"><span className="mx-auto grid h-11 w-11 place-items-center rounded-full bg-slate-100 text-slate-500"><MapPin aria-hidden="true" className="h-5 w-5" /></span><h4 className="mt-3 text-sm font-semibold text-slate-900">{hasSearched ? 'No facilities found' : 'Choose a search area'}</h4><p className="mx-auto mt-1 max-w-xs text-sm leading-5 text-slate-500">{hasSearched ? 'Try another locality or facility type.' : 'Search a city or use your location to see nearby care.'}</p></div>}
        </div>

        <div className="ui-panel min-w-0 overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-4 sm:px-5"><div><h3 className="font-semibold text-slate-950">Map</h3><p className="mt-1 text-xs text-slate-500">Markers use coordinates returned by the provider</p></div><MapPin aria-hidden="true" className="h-4 w-4 text-slate-400" /></div>
          {center ? <div className="h-[340px] sm:h-[420px] lg:h-[min(65vh,620px)]">
            <MapContainer aria-label="Map of healthcare facilities" center={center} key={`${center[0]}-${center[1]}`} scrollWheelZoom className="h-full w-full" zoom={13}>
              <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
              {coordinates && <CircleMarker center={[coordinates.latitude, coordinates.longitude]} pathOptions={{ color: '#2563eb', fillColor: '#2563eb' }} radius={7}><Popup>{selectedArea || 'Selected search location'}</Popup></CircleMarker>}
              {items.filter((item) => item.latitude != null && item.longitude != null).map((item) => <CircleMarker center={[item.latitude as number, item.longitude as number]} key={item.place_id} pathOptions={{ color: selected === item.place_id ? '#1d4ed8' : '#0f766e', fillColor: selected === item.place_id ? '#1d4ed8' : '#0f766e' }} radius={selected === item.place_id ? 10 : 7} eventHandlers={{ click: () => setSelected(item.place_id) }}><Popup><strong>{item.name}</strong>{item.address && <><br />{item.address}</>}</Popup></CircleMarker>)}
            </MapContainer>
          </div> : <div className="grid h-[340px] place-items-center bg-slate-50 px-6 text-center sm:h-[420px] lg:h-[min(65vh,620px)]"><div><span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-white text-slate-400 shadow-sm"><MapPin aria-hidden="true" className="h-5 w-5" /></span><p className="mt-3 text-sm font-medium text-slate-700">Your map will appear here</p><p className="mt-1 text-xs text-slate-500">Search a city or use your location to load provider results.</p></div></div>}
          <p className="border-t border-slate-100 px-4 py-2 text-[11px] leading-4 text-slate-500">Map tiles © OpenStreetMap contributors. Ratings and contact details are shown only when returned by Google Places.</p>
        </div>
      </section>
    </div>
  );
}
