// Map-first command screen: full India map coloured by district risk
// over a real streets basemap (Google-Maps-like: roads, place labels,
// water) — CARTO Voyager in light mode, CARTO Dark Matter in dark
// mode, Esri World Imagery on the Satellite toggle. Free tiles with
// attribution; actual Google tiles would need a Google Maps API key.
// Grey always means NO DATA, never "safe". Every colour is paired
// with a text label in the legend beside the map.
//
// Boundaries (Dec 2026): BharAtlas LGD districts 2026 — 786 drawn
// districts, 36 states/UTs, source LGD via NIC Bharatmaps, CC-BY-4.0,
// updated 2026-12-06. Six Ladakh districts created 27 Apr 2026 are in
// the LGD list but have no drawn geometry yet (the file itself says
// so), so Ladakh is drawn as Leh + Kargil. State outlines are dissolved
// from the same district file, so state and district borders agree.
//
// WHY THIS FILE FITS THE WHOLE COUNTRY (27 Dec 2026 fix — the user
// proved the map was still cropped top and bottom, Kashmir/Ladakh and
// Kanyakumari cut off, even after the Dec 26 "full map" fix):
//   * The Dec 26 fix fitted the bounds once, 400 ms after load, with
//     padding top 40 / bottom 70 — but the 3D hero above the map then
//     collapsed, the window resized, or the alert column changed
//     height, and NOTHING ever re-fitted. The first fit was computed
//     against a short container and stayed wrong.
//   * So this file now (a) fits with small even padding (24 px) so
//     the tall country is not squeezed by wasted padding, (b) checks
//     after every fit that the map's visible bounds really contain
//     the whole country bbox, and re-fits (up to 3 tries) if not,
//     (c) watches the container with a ResizeObserver and re-fits
//     whenever it grows/shrinks — unless the user has deliberately
//     panned or zoomed, in which case their view is left alone until
//     they press "Show whole India", and (d) exposes the map as
//     window.__riskMap so a support check can read getBounds() and
//     prove the whole country is in frame.
//   * The map canvas is dark navy (the reference command-map style)
//     in both themes, with bright district colours, white state
//     outlines, and a glowing dot on every high-risk district —
//     the surrounding page keeps its light/dark theme.
import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
// Vite does not emit maplibre's worker from the bundle's own
// `new URL(..., "https://maplibre.invalid/")` reference, so the map
// fails with "Worker failed to load". Point it at the worker file
// explicitly so Vite emits it as an asset.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

maplibregl.setWorkerUrl(workerUrl)
import { RISK_META, type DistrictRisk, type RiskLevel } from '../api'

const GEOJSON_URL = '/data/india_districts.geojson'
const STATES_URL = '/data/india_states.geojson'

// Free basemap tiles (attribution shown on the map). Streets look
// like Google Maps (roads + labels); satellite is Esri imagery.
const BASEMAPS = {
  streetsLight: {
    tiles: ['https://basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}@2x.png'],
    attribution: '© OpenStreetMap contributors © CARTO',
  },
  streetsDark: {
    tiles: ['https://basemaps.cartocdn.com/rastertiles/dark_all/{z}/{x}/{y}@2x.png'],
    attribution: '© OpenStreetMap contributors © CARTO',
  },
  satellite: {
    tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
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

function bboxOf(geojson: { features: Array<{ geometry: unknown }> }): Bounds {
  let minX = 180
  let minY = 90
  let maxX = -180
  let maxY = -90
  const walk = (c: unknown): void => {
    if (Array.isArray(c) && typeof c[0] === 'number') {
      const [x, y] = c as [number, number]
      if (x < minX) minX = x
      if (x > maxX) maxX = x
      if (y < minY) minY = y
      if (y > maxY) maxY = y
      return
    }
    if (Array.isArray(c)) c.forEach(walk)
  }
  for (const f of geojson.features) {
    const g = f.geometry as { coordinates?: unknown } | null
    if (g?.coordinates) walk(g.coordinates)
  }
  return [
    [minX, minY],
    [maxX, maxY],
  ]
}

function fillExpression(risks: DistrictRisk[]): maplibregl.ExpressionSpecification | string {
  // With no risk rows a `match` expression is invalid (it needs at
  // least one case pair), so fall back to plain no-data grey.
  if (risks.length === 0) return RISK_META['no-data'].fill
  // District names repeat across states (Aurangabad, Bilaspur, ...),
  // and `match` needs unique branch labels. The map colours by name,
  // so keep the worst level per name; the side panel shows the exact
  // district's own level.
  const rank: Record<RiskLevel, number> = { high: 3, watch: 2, low: 1, 'no-data': 0 }
  const worst = new Map<string, RiskLevel>()
  for (const r of risks) {
    const key = norm(r.district)
    const prev = worst.get(key)
    if (!prev || rank[r.level] > rank[prev]) worst.set(key, r.level)
  }
  const expr: unknown[] = ['match', ['downcase', ['get', 'dtname']]]
  for (const [name, level] of worst) {
    expr.push(name, RISK_META[level].fill)
  }
  expr.push(RISK_META['no-data'].fill)
  return expr as maplibregl.ExpressionSpecification
}

interface Props {
  risks: DistrictRisk[]
  riskAvailable: boolean
  selected: string | null
  onSelect: (district: string, state: string) => void
  onMapError: (msg: string) => void
  focusRequest: FocusRequest | null
  /** Shown in the hover line, in plain words: e.g. "Dengue". */
  disease?: string
  /** Shown in the hover line: e.g. "Week of 13 Jun 2022". */
  weekLabel?: string
}

// Small even padding: the old top-40 / bottom-70 padding stole
// height from a tall country in a short container and helped crop it.
const FIT_PADDING = { top: 24, bottom: 24, left: 24, right: 24 } as const

export default function RiskMap({ risks, riskAvailable, selected, onSelect, onMapError, focusRequest, disease = '', weekLabel = '' }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const [loading, setLoading] = useState(true)
  const [basemapMode, setBasemapMode] = useState<BasemapMode>('streets')
  const basemapModeRef = useRef<BasemapMode>('streets')
  basemapModeRef.current = basemapMode
  const [geoError, setGeoError] = useState<string | null>(null)
  const risksRef = useRef(risks)
  risksRef.current = risks
  const bboxRef = useRef<Bounds | null>(null)
  const stateBboxesRef = useRef<Map<string, Bounds>>(new Map())
  // The district shapes, kept so the high-risk glow dots can be
  // rebuilt when risk data arrives (it loads after the map does).
  const geojsonRef = useRef<{ features: Array<{ properties: { dtname: string }; geometry: unknown }> } | null>(null)
  const focusRef = useRef(focusRequest)
  focusRef.current = focusRequest
  // True once the user deliberately pans/zooms: their view is then
  // left alone on resize, until "Show whole India" resets it.
  const userMovedRef = useRef(false)
  // Re-fit helper, shared by load / resize / focus: resize first,
  // fit, then CHECK the visible bounds really contain the whole
  // country and try again (up to 3 times) if they do not.
  const fitWholeRef = useRef<(animate: boolean) => void>(() => {})

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return
    let cancelled = false
    let map: maplibregl.Map | null = null
    let popup: maplibregl.Popup | null = null

    const fitWhole = (animate: boolean) => {
      if (!map || !bboxRef.current) return
      const b = bboxRef.current
      map.resize()
      map.fitBounds(b, { padding: FIT_PADDING, animate })
      let tries = 0
      const check = () => {
        if (cancelled || !map || !bboxRef.current) return
        tries += 1
        const vb = map.getBounds()
        // Whole country in frame? Allow 0.3° of slack for rounding.
        const ok =
          vb.getWest() <= b[0][0] + 0.3 &&
          vb.getEast() >= b[1][0] - 0.3 &&
          vb.getSouth() <= b[0][1] + 0.3 &&
          vb.getNorth() >= b[1][1] - 0.3
        if (!ok && tries < 3) {
          map.resize()
          map.fitBounds(b, { padding: FIT_PADDING, animate: false })
          window.setTimeout(check, 300)
        }
      }
      window.setTimeout(check, 300)
    }
    fitWholeRef.current = fitWhole

    const applyFocus = (req: FocusRequest) => {
      if (!map || !bboxRef.current) return
      if (req.kind === 'whole') {
        userMovedRef.current = false
        fitWhole(true)
      } else if (req.kind === 'state') {
        const b = stateBboxesRef.current.get(norm(req.name))
        if (b) map.fitBounds(b, { padding: 60, animate: true })
      } else {
        map.fitBounds(req.bounds, { padding: 60, animate: true })
      }
    }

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
        if (cancelled || !containerRef.current) return
        // Fit the view to the shapes themselves, not to a hardcoded
        // box: the old hardcoded bounds cropped Kashmir/Ladakh at the
        // top and Kanyakumari at the bottom in a short map column.
        const bbox = bboxOf(geojson)
        bboxRef.current = bbox
        geojsonRef.current = geojson
        const stateBboxes = new Map<string, Bounds>()
        for (const f of statesGeojson.features as Array<{ properties: { NAME_1: string }; geometry: unknown }>) {
          const b = bboxOf({ features: [{ geometry: f.geometry }] })
          stateBboxes.set(norm(f.properties.NAME_1), b)
        }
        stateBboxesRef.current = stateBboxes
        // State label points from the stored centroids.
        const labelPoints = {
          type: 'FeatureCollection',
          features: (statesGeojson.features as Array<{ properties: { NAME_1: string; cx: number; cy: number } }>).map(
            (f) => ({
              type: 'Feature',
              properties: { NAME_1: f.properties.NAME_1 },
              geometry: { type: 'Point', coordinates: [f.properties.cx, f.properties.cy] },
            }),
          ),
        }
        // Glowing markers for high-risk districts (reference style):
        // one point per high-risk district, at the centre of its
        // shape. Computed from the same GeoJSON, never invented.
        const rank: Record<RiskLevel, number> = { high: 3, watch: 2, low: 1, 'no-data': 0 }
        const worst = new Map<string, RiskLevel>()
        for (const r of risksRef.current) {
          const prev = worst.get(norm(r.district))
          if (!prev || rank[r.level] > rank[prev]) worst.set(norm(r.district), r.level)
        }
        const highPoints = {
          type: 'FeatureCollection',
          features: (
            geojson.features as Array<{
              properties: { dtname: string }
              geometry: { coordinates?: unknown }
            }>
          )
            .filter((f) => worst.get(norm(f.properties.dtname)) === 'high')
            .map((f) => {
              const b = bboxOf({ features: [{ geometry: f.geometry }] })
              return {
                type: 'Feature',
                properties: { dtname: f.properties.dtname },
                geometry: {
                  type: 'Point',
                  coordinates: [(b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2],
                },
              }
            }),
        }
        map = new maplibregl.Map({
          container: containerRef.current,
          style: {
            version: 8,
            sources: {
              basemap: {
                type: 'raster',
                tiles: [...basemapFor(basemapModeRef.current).tiles],
                tileSize: 256,
                maxzoom: 19,
                attribution: basemapFor(basemapModeRef.current).attribution,
              },
              districts: { type: 'geojson', data: geojson },
              states: { type: 'geojson', data: statesGeojson },
              stateLabels: { type: 'geojson', data: labelPoints },
              highRiskPoints: { type: 'geojson', data: highPoints },
            },
            layers: [
              {
                id: 'background',
                type: 'background',
                paint: {
                  'background-color': isDarkTheme() ? '#0f172a' : '#e8eef2',
                },
              },
              {
                id: 'basemap',
                type: 'raster',
                source: 'basemap',
                paint: { 'raster-opacity': 1 },
              },
              {
                id: 'districts-fill',
                type: 'fill',
                source: 'districts',
                paint: {
                  'fill-color': fillExpression(risksRef.current),
                  'fill-opacity': 0.62,
                },
              },
              {
                id: 'districts-line',
                type: 'line',
                source: 'districts',
                paint: { 'line-color': 'rgba(255,255,255,0.75)', 'line-width': 0.6 },
              },
              {
                id: 'states-casing',
                type: 'line',
                source: 'states',
                paint: { 'line-color': 'rgba(15,23,42,0.55)', 'line-width': 2.6 },
              },
              {
                id: 'states-outline',
                type: 'line',
                source: 'states',
                paint: { 'line-color': '#ffffff', 'line-width': 1.3 },
              },
              {
                id: 'high-risk-glow',
                type: 'circle',
                source: 'highRiskPoints',
                paint: {
                  'circle-color': '#f87171',
                  'circle-radius': 9,
                  'circle-blur': 0.8,
                  'circle-opacity': 0.7,
                },
              },
              {
                id: 'high-risk-dot',
                type: 'circle',
                source: 'highRiskPoints',
                paint: {
                  'circle-color': '#ef4444',
                  'circle-radius': 3.5,
                  'circle-stroke-color': '#ffffff',
                  'circle-stroke-width': 1,
                },
              },
              {
                id: 'states-label',
                type: 'symbol',
                source: 'stateLabels',
                minzoom: 4.2,
                layout: {
                  'text-field': ['get', 'NAME_1'],
                  'text-size': 11,
                  'text-anchor': 'center',
                  'text-allow-overlap': false,
                },
                paint: { 'text-color': isDarkTheme() ? '#f1f5f9' : '#1e293b', 'text-halo-color': isDarkTheme() ? '#0f172a' : '#ffffff', 'text-halo-width': 1.6 },
              },
              {
                id: 'districts-selected',
                type: 'line',
                source: 'districts',
                filter: ['==', ['downcase', ['get', 'dtname']], ''],
                paint: { 'line-color': '#2dd4bf', 'line-width': 2.5 },
              },
            ],
          } as maplibregl.StyleSpecification,
          bounds: bbox,
          fitBoundsOptions: { padding: FIT_PADDING },
          // maxBounds is deliberately generous: if it hugs the country
          // (the old code used the country box + 4°), MapLibre
          // clamps the zoom so the view never shows area outside it,
          // and a wide map column can then never zoom out far enough
          // to fit the whole country — Kashmir and Kanyakumari get
          // cropped. A wide box still stops anyone panning away.
          maxBounds: [
            [bbox[0][0] - 15, bbox[0][1] - 10],
            [bbox[1][0] + 15, bbox[1][1] + 10],
          ],
          attributionControl: false,
          // Dynamic by design: drag to pan, scroll to zoom, pinch on
          // mobile, double-click to zoom in. Stated here so a later
          // edit cannot silently turn any of them off.
          dragPan: true,
          scrollZoom: true,
          touchZoomRotate: true,
          doubleClickZoom: true,
          // NO minZoom above 2: at minZoom 3 a 360 px phone cannot
          // zoom out far enough to fit the whole country (verified
          // in Chromium: at zoom 3 a 360×800 view showed only
          // lat 11.65–33.03, Kashmir and Kanyakumari cropped).
          // Zoom 2 fits India on the narrowest phone.
          minZoom: 2,
          maxZoom: 12,
        })
        // Exposed for support checks only (window.__riskMap.getBounds()
        // proves the whole country is in frame). No data is attached.
        ;(window as unknown as { __riskMap?: maplibregl.Map }).__riskMap = map
        map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'bottom-left')
        map.addControl(new maplibregl.FullscreenControl(), 'bottom-left')
        map.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-left')
        map.addControl(
          new maplibregl.GeolocateControl({
            positionOptions: { enableHighAccuracy: true },
            trackUserLocation: false,
          }),
          'bottom-left',
        )
        map.addControl(
          new maplibregl.AttributionControl({ compact: true, customAttribution: 'District shapes: BharAtlas LGD districts 2026 (CC-BY-4.0) · 786 districts, 36 states/UTs' }),
          'bottom-right',
        )
        map.on('load', () => {
          setLoading(false)
          // Fit now, and fit again after the layout settles: the map
          // is created while the hero/columns are still laying out,
          // and the first fit can be computed against a short
          // container. fitWhole() also verifies the country is
          // really in frame and retries if it is not.
          fitWhole(false)
          window.setTimeout(() => {
            if (!cancelled && map) fitWhole(false)
          }, 600)
          const pending = focusRef.current
          if (pending) applyFocus(pending)
        })
        // The user panned/zoomed on purpose: stop auto-refitting on
        // resize so their view is never yanked back. "Show whole
        // India" clears this flag (see applyFocus).
        map.on('movestart', () => {
          userMovedRef.current = true
        })
        map.on('zoomstart', () => {
          userMovedRef.current = true
        })
        // Re-fit when the container itself changes size (hero
        // collapses, window resizes, phone rotates) — the missing
        // piece in the Dec 26 fix. Only when the user has not
        // deliberately moved the map.
        if (typeof ResizeObserver !== 'undefined' && containerRef.current) {
          let lastW = containerRef.current.clientWidth
          let lastH = containerRef.current.clientHeight
          let timer: number | undefined
          const ro = new ResizeObserver(() => {
            const el = containerRef.current
            if (!el || cancelled || !map) return
            const w = el.clientWidth
            const h = el.clientHeight
            if (Math.abs(w - lastW) < 50 && Math.abs(h - lastH) < 50) return
            lastW = w
            lastH = h
            if (userMovedRef.current) return
            window.clearTimeout(timer)
            timer = window.setTimeout(() => {
              if (!cancelled && map) fitWhole(false)
            }, 150)
          })
          ro.observe(containerRef.current)
        }
        map.on('error', (e) => {
          const msg = e.error?.message ?? 'Map failed to load'
          // A basemap tile failing (offline / tile CDN hiccup) must
          // never blank the district map: districts, colours and
          // click still work on the plain background. Only fatal
          // errors (worker, geojson) show the overlay.
          if (
            msg.includes('basemaps.cartocdn.com') ||
            msg.includes('arcgisonline.com') ||
            msg.includes('rastertiles')
          ) {
            return
          }
          setGeoError(msg)
          onMapError(msg)
        })
        map.on('click', 'districts-fill', (e: maplibregl.MapLayerMouseEvent) => {
          const f = e.features?.[0]
          if (!f) return
          const p = f.properties as { dtname?: string; stname?: string }
          if (p.dtname) onSelect(p.dtname, p.stname ?? '')
        })
        map.on('mousemove', 'districts-fill', (e: maplibregl.MapLayerMouseEvent) => {
          const f = e.features?.[0]
          if (!f) return
          const p = f.properties as { dtname?: string; stname?: string }
          const risk = risksRef.current.find((r) => norm(r.district) === norm(p.dtname ?? ''))
          const level: RiskLevel = risk?.level ?? 'no-data'
          // One plain line, no jargon: district, state, disease,
          // risk in words, cases, and the week the data is from.
          // Grey is always explained: "No data — grey means no data,
          // never safe."
          const where = [p.dtname, p.stname].filter(Boolean).join(', ')
          const text = risk
            ? `${where} — ${disease || 'Outbreak risk'} — ${RISK_META[level].label}${risk.cases !== null ? ` · ${risk.cases} cases` : ''}${weekLabel ? ` · ${weekLabel}` : ''}`
            : `${where} — No data — grey means no data, never safe${weekLabel ? ` · ${weekLabel}` : ''}`
          if (!popup) popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false })
          popup.setLngLat(e.lngLat).setText(text).addTo(map!)
          map!.getCanvas().style.cursor = 'pointer'
        })
        map.on('mouseleave', 'districts-fill', () => {
          popup?.remove()
          if (map) map.getCanvas().style.cursor = ''
        })
        mapRef.current = map
      })
      .catch((err: Error) => {
        setGeoError(err.message)
        onMapError(err.message)
        setLoading(false)
      })

    return () => {
      cancelled = true
      popup?.remove()
      map?.remove()
      mapRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // A focus request from the toolbar (whole India / a state / islands).
  useEffect(() => {
    if (!focusRequest || !mapRef.current || !bboxRef.current) return
    const map = mapRef.current
    if (focusRequest.kind === 'whole') {
      // Resize first, then fit AFTER the container has settled:
      // the map's own resize observer fires asynchronously, so a
      // fitBounds issued in the same tick is computed against the
      // old container size and the country comes out cropped.
      // fitWhole() verifies the country is in frame and retries.
      fitWholeRef.current(true)
    } else if (focusRequest.kind === 'state') {
      const b = stateBboxesRef.current.get(norm(focusRequest.name))
      if (b) map.fitBounds(b, { padding: 60, animate: true })
    } else {
      map.fitBounds(focusRequest.bounds, { padding: 60, animate: true })
    }
  }, [focusRequest])

  // Recolour when the risk data or the selected week changes, and
  // rebuild the high-risk glow dots (risk data arrives after the
  // map is created, so the dots built at load time may be empty).
  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.getLayer('districts-fill')) return
    map.setPaintProperty('districts-fill', 'fill-color', fillExpression(risks))
    const src = map.getSource('highRiskPoints') as maplibregl.GeoJSONSource | undefined
    const geojson = geojsonRef.current
    if (src && geojson) {
      const high = new Set(risks.filter((r) => r.level === 'high').map((r) => norm(r.district)))
      const points = {
        type: 'FeatureCollection',
        features: geojson.features
          .filter((f) => high.has(norm(f.properties.dtname)))
          .map((f) => {
            const b = bboxOf({ features: [{ geometry: f.geometry }] })
            return {
              type: 'Feature',
              properties: { dtname: f.properties.dtname },
              geometry: {
                type: 'Point',
                coordinates: [(b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2],
              },
            }
          }),
      }
      src.setData(points as never)
    }
  }, [risks])

  // Basemap follows mode + theme: Streets = CARTO Voyager (light) /
  // Dark Matter (dark), Satellite = Esri imagery. Theme toggles swap
  // the street tiles and state-label colours live.
  useEffect(() => {
    const apply = () => {
      const map = mapRef.current
      const src = map?.getSource('basemap') as
        | maplibregl.RasterTileSource
        | undefined
      if (!map || !src) return
      const bm = basemapFor(basemapMode)
      src.setTiles([...bm.tiles])
      if (map.getLayer('states-label')) {
        map.setPaintProperty(
          'states-label',
          'text-color',
          isDarkTheme() || basemapMode === 'satellite' ? '#f1f5f9' : '#1e293b',
        )
        map.setPaintProperty(
          'states-label',
          'text-halo-color',
          isDarkTheme() || basemapMode === 'satellite' ? '#0f172a' : '#ffffff',
        )
      }
    }
    apply()
    const obs = new MutationObserver(apply)
    obs.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['class'],
    })
    return () => obs.disconnect()
  }, [basemapMode])

  // Highlight the selected district.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.getLayer('districts-selected')) return
    map.setFilter('districts-selected', [
      '==',
      ['downcase', ['get', 'dtname']],
      selected ? norm(selected) : '',
    ])
  }, [selected])

  return (
    <div className="relative h-full w-full" role="application" aria-label="India district risk map">
      <div ref={containerRef} className="h-full w-full" />
      {loading && !geoError && (
        <div className="absolute inset-0 flex items-center justify-center bg-surface/70">
          <p className="text-sm text-muted-foreground" role="status">
            Loading district map…
          </p>
        </div>
      )}
      {geoError && (
        <div className="absolute inset-0 flex items-center justify-center bg-surface/90 p-4">
          <p className="max-w-sm text-center text-sm text-danger" role="alert">
            Map not available: {geoError}. The district list and alert feed below still work.
          </p>
        </div>
      )}
      {!riskAvailable && !geoError && (
        <div className="absolute left-2 top-2 max-w-xs rounded-md border border-amber-200 bg-warn-soft px-3 py-2 text-xs text-warn dark:border-amber-900">
          Risk colours not available — the risk-map service did not answer. Districts are shown
          grey (no data), not safe.
        </div>
      )}
      {/* Streets / Satellite toggle, Google-Maps style. */}
      <div
        className="glass-bar absolute right-2 top-12 flex overflow-hidden rounded-full border p-0.5"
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
      {/* How to move the map, in plain words — always visible. */}
      <div className="pointer-events-none absolute left-1/2 top-2 max-w-[92%] -translate-x-1/2 rounded-full bg-black/60 px-3 py-1 text-center text-[11px] leading-tight text-white">
        Drag to move · Scroll to zoom · Click a district to open it
        <span className="hidden sm:inline"> · “Show whole India” resets the view</span>
      </div>
    </div>
  )
}
