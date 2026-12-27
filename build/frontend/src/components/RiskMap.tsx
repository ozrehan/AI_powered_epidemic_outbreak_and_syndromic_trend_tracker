// Map-first command screen: full India map coloured by district risk
// over a real streets basemap (Google-Maps-like: roads, place labels,
// water) — CARTO Voyager in light mode, CARTO Dark Matter in dark
// mode, Esri World Imagery on the Satellite toggle. Free tiles with
// attribution; actual Google tiles would need a Google Maps API key.
//
// Leaflet (not MapLibre) since 27 Dec 2026: MapLibre needs a web
// worker, which failed to load inside the Muse Space host
// ("Worker failed to load") even though Render was fine. Leaflet has
// no worker and renders identically in Muse, Render and locally.
//
// Zone colours are exactly the risk palette, unchanged: red high,
// orange watch, green low, grey no-data (never "safe"), semi-
// transparent so basemap roads/labels show through.
//
// Boundaries: BharAtlas LGD districts 2026 — 786 drawn districts,
// 36 states/UTs, source LGD via NIC Bharatmaps, CC-BY-4.0.
import { useEffect, useRef, useState } from 'react'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { RISK_META, type DistrictRisk, type RiskLevel } from '../api'

const GEOJSON_URL = '/data/india_districts.geojson'
const STATES_URL = '/data/india_states.geojson'

const BASEMAPS = {
  // Key-free tiles only: CARTO basemaps started returning
  // "API KEY REQUIRED" tiles (27 Dec 2026), so Streets is plain
  // OpenStreetMap (dark mode darkens it with a CSS filter).
  streetsLight: {
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '© OpenStreetMap contributors',
  },
  streetsDark: {
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '© OpenStreetMap contributors',
  },
  satellite: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Imagery © Esri, Maxar, Earthstar Geographics',
  },
} as const
type BasemapMode = 'streets' | 'satellite'
const isDarkTheme = () =>
  typeof document !== 'undefined' &&
  document.documentElement.classList.contains('dark')
const basemapFor = (mode: BasemapMode) =>
  mode === 'satellite'
    ? BASEMAPS.satellite
    : isDarkTheme()
      ? BASEMAPS.streetsDark
      : BASEMAPS.streetsLight

export const norm = (s: string) => s.trim().toLowerCase()

export type Bounds = [[number, number], [number, number]]
export type FocusRequest =
  | { nonce: number; kind: 'whole' }
  | { nonce: number; kind: 'state'; name: string }
  | { nonce: number; kind: 'bbox'; bounds: Bounds }

interface Props {
  risks: DistrictRisk[]
  riskAvailable: boolean
  selected: string | null
  onSelect: (district: string, state: string) => void
  onMapError: (msg: string) => void
  focusRequest: FocusRequest | null
  disease?: string
  weekLabel?: string
}

function worstByDistrict(risks: DistrictRisk[]): Map<string, RiskLevel> {
  const rank: Record<RiskLevel, number> = { high: 3, watch: 2, low: 1, 'no-data': 0 }
  const worst = new Map<string, RiskLevel>()
  for (const r of risks) {
    const prev = worst.get(norm(r.district))
    if (!prev || rank[r.level] > rank[prev]) worst.set(norm(r.district), r.level)
  }
  return worst
}

export default function RiskMap({
  risks,
  riskAvailable,
  selected,
  onSelect,
  onMapError,
  focusRequest,
  disease = '',
  weekLabel = '',
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<L.Map | null>(null)
  const baseLayerRef = useRef<L.TileLayer | null>(null)
  const districtLayerRef = useRef<L.GeoJSON | null>(null)
  const highLayerRef = useRef<L.LayerGroup | null>(null)
  const indiaBoundsRef = useRef<L.LatLngBounds | null>(null)
  const stateBoundsRef = useRef<Map<string, L.LatLngBounds>>(new Map())
  const userMovedRef = useRef(false)
  const risksRef = useRef(risks)
  risksRef.current = risks
  const selectedRef = useRef(selected)
  selectedRef.current = selected
  const [loading, setLoading] = useState(true)
  const [geoError, setGeoError] = useState<string | null>(null)
  const [basemapMode, setBasemapMode] = useState<BasemapMode>('streets')
  const basemapModeRef = useRef<BasemapMode>('streets')
  basemapModeRef.current = basemapMode

  const districtStyle = (feature?: GeoJSON.Feature): L.PathOptions => {
    const name = norm(String(feature?.properties?.dtname ?? ''))
    const level = worstByDistrict(risksRef.current).get(name) ?? 'no-data'
    const isSelected =
      selectedRef.current !== null && norm(selectedRef.current) === name
    return {
      color: isSelected ? '#0d9488' : 'rgba(255,255,255,0.75)',
      weight: isSelected ? 2.5 : 0.6,
      fillColor: RISK_META[level].fill,
      fillOpacity: 0.62,
    }
  }

  const rebuildHighDots = () => {
    const map = mapRef.current
    const layer = districtLayerRef.current
    if (!map || !layer) return
    highLayerRef.current?.remove()
    const group = L.layerGroup()
    const worst = worstByDistrict(risksRef.current)
    layer.eachLayer((l) => {
      const f = (l as L.GeoJSON).feature as GeoJSON.Feature | undefined
      const name = String(f?.properties?.dtname ?? '')
      if (worst.get(norm(name)) !== 'high') return
      const b = (l as L.Polygon).getBounds()
      const c = b.getCenter()
      L.circleMarker(c, {
        radius: 9,
        color: 'transparent',
        fillColor: '#f87171',
        fillOpacity: 0.45,
        interactive: false,
      }).addTo(group)
      L.circleMarker(c, {
        radius: 3.5,
        color: '#ffffff',
        weight: 1,
        fillColor: '#ef4444',
        fillOpacity: 1,
        interactive: false,
      }).addTo(group)
    })
    group.addTo(map)
    highLayerRef.current = group
  }

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return
    let cancelled = false
    const map = L.map(containerRef.current, {
      zoomControl: false,
      attributionControl: true,
      minZoom: 4,
      maxBounds: L.latLngBounds([2, 60], [42, 105]),
      maxBoundsViscosity: 0.8,
      maxZoom: 18,
      worldCopyJump: true,
      zoomSnap: 0.25,
      zoomDelta: 0.5,
    })
    // Start centred on India immediately — never world/China view
    // while GeoJSON loads or if the container resizes late.
    map.setView([21.5, 82.0], 5)
    mapRef.current = map
    ;(window as unknown as { __riskMap?: L.Map }).__riskMap = map
    map.attributionControl.setPrefix(false)
    map.attributionControl.addAttribution(
      'District shapes: BharAtlas LGD districts 2026 (CC-BY-4.0) · 786 districts, 36 states/UTs',
    )

    const bm = basemapFor(basemapModeRef.current)
    baseLayerRef.current = L.tileLayer(bm.url, {
      attribution: bm.attribution,
      maxZoom: 19,
      className: 'osm-tiles',
    }).addTo(map)

    L.control.zoom({ position: 'bottomleft' }).addTo(map)
    L.control.scale({ position: 'bottomleft', imperial: false }).addTo(map)

    // Fullscreen + geolocate, Google-Maps style, glass buttons.
    const FullscreenControl = L.Control.extend({
      options: { position: 'bottomleft' as L.ControlPosition },
      onAdd() {
        const btn = L.DomUtil.create('button', 'glass-btn leaflet-bar-part')
        btn.type = 'button'
        btn.title = 'Full screen'
        btn.setAttribute('aria-label', 'Full screen')
        btn.textContent = '⛶'
        btn.style.cssText =
          'width:34px;height:34px;font-size:16px;cursor:pointer;display:block'
        L.DomEvent.on(btn, 'click', (e) => {
          L.DomEvent.stop(e)
          const el = containerRef.current?.parentElement
          if (!el) return
          if (document.fullscreenElement) void document.exitFullscreen()
          else void el.requestFullscreen?.()
        })
        return btn
      },
    })
    map.addControl(new FullscreenControl())
    const LocateControl = L.Control.extend({
      options: { position: 'bottomleft' as L.ControlPosition },
      onAdd() {
        const btn = L.DomUtil.create('button', 'glass-btn leaflet-bar-part')
        btn.type = 'button'
        btn.title = 'My location'
        btn.setAttribute('aria-label', 'My location')
        btn.textContent = '◎'
        btn.style.cssText =
          'width:34px;height:34px;font-size:16px;cursor:pointer;display:block'
        L.DomEvent.on(btn, 'click', (e) => {
          L.DomEvent.stop(e)
          map.locate({ setView: true, maxZoom: 10 })
        })
        return btn
      },
    })
    map.addControl(new LocateControl())

    map.on('dragstart', () => {
      userMovedRef.current = true
    })

    Promise.all([
      fetch(GEOJSON_URL).then((r) => {
        if (!r.ok) throw new Error(`District shapes failed to load (${r.status})`)
        return r.json()
      }),
      fetch(STATES_URL).then((r) => {
        if (!r.ok) throw new Error(`State outlines failed to load (${r.status})`)
        return r.json()
      }),
    ])
      .then(([geojson, statesGeojson]) => {
        if (cancelled) return
        const districts = L.geoJSON(geojson, {
          style: (f) => districtStyle(f as GeoJSON.Feature),
          onEachFeature: (feature, layer) => {
            const p = feature.properties as { dtname?: string; stname?: string }
            layer.on('click', () => {
              if (p.dtname) onSelect(p.dtname, p.stname ?? '')
            })
            layer.on('mouseover', (e: L.LeafletMouseEvent) => {
              const risk = risksRef.current.find(
                (r) => norm(r.district) === norm(p.dtname ?? ''),
              )
              const level: RiskLevel = risk?.level ?? 'no-data'
              const where = [p.dtname, p.stname].filter(Boolean).join(', ')
              const text = risk
                ? `${where} — ${disease || 'Outbreak risk'} — ${RISK_META[level].label}${risk.cases !== null ? ` · ${risk.cases} cases` : ''}${weekLabel ? ` · ${weekLabel}` : ''}`
                : `${where} — No data — grey means no data, never safe${weekLabel ? ` · ${weekLabel}` : ''}`
              L.popup({ closeButton: false, offset: [0, -4] })
                .setLatLng(e.latlng)
                .setContent(text)
                .openOn(map)
              ;(layer as L.Path).setStyle({ weight: 1.8, color: '#0f766e' })
            })
            layer.on('mouseout', () => {
              map.closePopup()
              districts.resetStyle(layer as L.Path)
            })
          },
        }).addTo(map)
        districtLayerRef.current = districts

        // State casing + outline above districts.
        L.geoJSON(statesGeojson, {
          interactive: false,
          style: { color: 'rgba(15,23,42,0.55)', weight: 2.6, fill: false },
        }).addTo(map)
        L.geoJSON(statesGeojson, {
          interactive: false,
          style: { color: '#ffffff', weight: 1.3, fill: false },
        }).addTo(map)

        // State name labels from stored centroids.
        for (const f of statesGeojson.features as Array<{
          properties: { NAME_1: string; cx: number; cy: number }
        }>) {
          L.marker([f.properties.cy, f.properties.cx], {
            interactive: false,
            icon: L.divIcon({
              className: 'state-label-icon',
              html: `<span>${f.properties.NAME_1}</span>`,
              iconSize: [90, 14],
              iconAnchor: [45, 7],
            }),
          }).addTo(map)
        }

        // Whole-India frame: mainland + Lakshadweep + Andaman &
        // Nicobar. Explicit bounds so India fills the panel (the
        // raw GeoJSON bounds left it tiny in a corner).
        const bounds = L.latLngBounds([6.6, 68.2], [37.4, 97.6])
        indiaBoundsRef.current = bounds
        const sb = new Map<string, L.LatLngBounds>()
        L.geoJSON(statesGeojson, {
          onEachFeature: (feature, layer) => {
            const name = String(
              (feature.properties as { NAME_1?: string }).NAME_1 ?? '',
            )
            sb.set(norm(name), (layer as L.Polygon).getBounds())
          },
        })
        stateBoundsRef.current = sb

        if (map.getSize().y > 100) map.setView(bounds.getCenter(), map.getBoundsZoom(bounds, false, L.point(8, 8)), { animate: false })
        window.setTimeout(() => {
          if (!cancelled) {
            map.invalidateSize()
            if (!userMovedRef.current) if (map.getSize().y > 100) map.setView(bounds.getCenter(), map.getBoundsZoom(bounds, false, L.point(8, 8)), { animate: false })
          }
        }, 600)
        rebuildHighDots()
        setLoading(false)
      })
      .catch((err: Error) => {
        if (cancelled) return
        setGeoError(err.message)
        onMapError(err.message)
        setLoading(false)
      })

    const ro =
      typeof ResizeObserver !== 'undefined' && containerRef.current
        ? new ResizeObserver(() => {
            map.invalidateSize()
            if (!userMovedRef.current && indiaBoundsRef.current) {
              if (map.getSize().y > 100) map.setView(indiaBoundsRef.current.getCenter(), map.getBoundsZoom(indiaBoundsRef.current, false, L.point(8, 8)), { animate: false })
            }
          })
        : null
    if (ro && containerRef.current) ro.observe(containerRef.current)

    return () => {
      cancelled = true
      ro?.disconnect()
      map.remove()
      mapRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Focus requests from the toolbar.
  useEffect(() => {
    const map = mapRef.current
    if (!focusRequest || !map) return
    if (focusRequest.kind === 'whole') {
      userMovedRef.current = false
      if (indiaBoundsRef.current) {
        map.invalidateSize()
        if (map.getSize().y > 100) map.setView(indiaBoundsRef.current.getCenter(), map.getBoundsZoom(indiaBoundsRef.current, false, L.point(8, 8)), { animate: false })
      }
    } else if (focusRequest.kind === 'state') {
      const b = stateBoundsRef.current.get(norm(focusRequest.name))
      if (b) map.fitBounds(b, { padding: [60, 60] })
    } else {
      const [[w, s], [e, n]] = focusRequest.bounds
      map.fitBounds(
        L.latLngBounds([s, w], [n, e]),
        { padding: [60, 60] },
      )
    }
  }, [focusRequest])

  // Recolour + high dots when risk data changes; selection outline.
  useEffect(() => {
    districtLayerRef.current?.setStyle((f) =>
      districtStyle(f as GeoJSON.Feature),
    )
    rebuildHighDots()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [risks, selected])

  // Basemap follows mode + theme live.
  useEffect(() => {
    const apply = () => {
      const layer = baseLayerRef.current
      if (!layer) return
      const bm = basemapFor(basemapMode)
      layer.setUrl(bm.url)
    }
    apply()
    const obs = new MutationObserver(apply)
    obs.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['class'],
    })
    return () => obs.disconnect()
  }, [basemapMode])

  return (
    <div className="relative h-full w-full" role="application" aria-label="India district risk map">
      <div ref={containerRef} className="h-full w-full" style={{ zIndex: 0 }} />
      {loading && !geoError && (
        <div className="absolute inset-0 z-[500] flex items-center justify-center bg-surface/70">
          <p className="text-sm text-muted-foreground" role="status">
            Loading district map…
          </p>
        </div>
      )}
      {geoError && (
        <div className="absolute inset-0 z-[500] flex items-center justify-center bg-surface/90 p-4">
          <p className="max-w-sm text-center text-sm text-danger" role="alert">
            Map not available: {geoError}. The district list and alert feed below still work.
          </p>
        </div>
      )}
      {!riskAvailable && !geoError && (
        <div className="absolute left-2 top-2 z-[500] max-w-xs rounded-md border border-amber-200 bg-warn-soft px-3 py-2 text-xs text-warn dark:border-amber-900">
          Risk colours not available — the risk-map service did not answer. Districts are shown
          grey (no data), not safe.
        </div>
      )}
      <div
        className="glass-bar absolute right-2 top-12 z-[500] flex overflow-hidden rounded-full border p-0.5"
        role="group"
        aria-label="Map type"
      >
        {(['streets', 'satellite'] as BasemapMode[]).map((mode) => (
          <button
            key={mode}
            type="button"
            onClick={() => setBasemapMode(mode)}
            aria-pressed={basemapMode === mode}
            className={
              basemapMode === mode
                ? 'glass-btn glass-btn-primary px-3 py-1 text-xs font-medium'
                : 'glass-btn glass-btn-ghost px-3 py-1 text-xs font-medium'
            }
          >
            {mode === 'streets' ? 'Streets' : 'Satellite'}
          </button>
        ))}
      </div>
      <div className="pointer-events-none absolute left-1/2 top-2 z-[500] max-w-[92%] -translate-x-1/2 rounded-full bg-black/60 px-3 py-1 text-center text-[11px] leading-tight text-white">
        Drag to move · Scroll to zoom · Click a district to open it
        <span className="hidden sm:inline"> · “Show whole India” resets the view</span>
      </div>
    </div>
  )
}
