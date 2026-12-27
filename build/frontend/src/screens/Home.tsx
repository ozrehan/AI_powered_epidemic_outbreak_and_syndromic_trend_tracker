// Home — map-first command screen. Full-screen India map, a week
// slider, and a short alert feed. No card grid, no long explanations.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  api,
  apiV2,
  DISEASES,
  fmtDate,
  isNotAvailable,
  RISK_META,
  type AlertItem,
  type AlertV2,
  type AuthUser,
  type DistrictRisk,
  type NipahCluster,
  type RiskMapResponse,
} from '../api'
import RiskMap, { type Bounds, type FocusRequest } from '../components/RiskMap'
import DistrictPanel from '../components/DistrictPanel'
import HeroCard from '../components/HeroCard'
import RiskBadge from '../components/RiskBadge'
import { Alert, AlertDescription } from '../components/ui/alert'
import { Button } from '../components/ui/button'
import { Card, CardContent } from '../components/ui/card'
import { Label } from '../components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select'
import { Skeleton } from '../components/ui/skeleton'
import { Slider } from '../components/ui/slider'

interface Props {
  user: AuthUser | null
  goAlerts: () => void
}

type FeedAlert = {
  key: string
  level: string
  district: string | null
  state: string
  disease: string
  date: string
  cases: number
  threshold: number
  message: string
}

export default function Home({ user, goAlerts }: Props) {
  const [disease, setDisease] = useState('Dengue')
  const [risk, setRisk] = useState<RiskMapResponse | null>(null)
  const [riskAvailable, setRiskAvailable] = useState(true)
  const [riskLoading, setRiskLoading] = useState(true)
  const [weekIdx, setWeekIdx] = useState(0)
  const [feed, setFeed] = useState<FeedAlert[]>([])
  const [feedState, setFeedState] = useState<'loading' | 'ok' | 'unavailable'>('loading')
  const [feedNote, setFeedNote] = useState('')
  const [nipah, setNipah] = useState<NipahCluster[]>([])
  const [nipahAvailable, setNipahAvailable] = useState(true)
  const [live, setLive] = useState<'off' | 'on' | 'unavailable'>('off')
  const [selected, setSelected] = useState<{ district: string; state: string } | null>(null)
  const [mapError, setMapError] = useState<string | null>(null)
  // 3D hero: the user's own India-map clip as a muted looping hero
  // background, with the black hero card overlaid. It is COLLAPSED
  // by default (27 Dec 2026 fix): the open hero took ~200 px off
  // the map on first load, and that short map is what cropped
  // Kashmir/Ladakh at the top and Kanyakumari at the bottom. The
  // user can open it with "Show 3D India hero" at any time.
  const [heroOpen, setHeroOpen] = useState(false)
  const [heroImgFailed, setHeroImgFailed] = useState(false)
  const [heroReducedMotion] = useState(
    () =>
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )
  const esRef = useRef<EventSource | null>(null)
  // Full India map: which states the boundary file holds, and where the
  // map should fly to. The boundary file holds all 36 states/UTs, but
  // Andaman & Nicobar and Lakshadweep are only a few pixels wide at
  // national zoom, so they get one-tap zooms instead of being invisible.
  const [stateNames, setStateNames] = useState<string[]>([])
  const [focusRequest, setFocusRequest] = useState<FocusRequest | null>(null)
  const [mapExpanded, setMapExpanded] = useState(false)
  const focusNonce = useRef(0)
  const requestFocus = (
    req: { kind: 'whole' } | { kind: 'state'; name: string } | { kind: 'bbox'; bounds: Bounds },
  ) => {
    focusNonce.current += 1
    setFocusRequest({ ...req, nonce: focusNonce.current } as FocusRequest)
  }

  const weeks = useMemo(() => risk?.weeks_available ?? [], [risk])
  const week = weeks[weekIdx] ?? risk?.week ?? ''

  // Showing/hiding the hero changes the map container's height by
  // ~200 px: re-fit the whole country after it settles, or the map
  // stays fitted to the old (shorter) container and crops the top
  // and bottom. This was a root cause of the Dec 26 cropping.
  const firstHeroRender = useRef(true)
  useEffect(() => {
    if (firstHeroRender.current) {
      firstHeroRender.current = false
      return
    }
    requestFocus({ kind: 'whole' })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [heroOpen])

  const loadRisk = useCallback(
    (d: string, w?: string) => {
      setRiskLoading(true)
      apiV2
        .riskMap(d, w)
        .then((r) => {
          setRisk(r)
          setRiskAvailable(true)
          // Guard: an older backend may omit weeks_available — never
          // crash the whole screen on it (live-backend run, 25 Dec 2026).
          setWeekIdx((r.weeks_available ?? []).indexOf(r.week ?? ''))
          setRiskLoading(false)
        })
        .catch((e: unknown) => {
          setRisk(null)
          setRiskAvailable(false)
          setRiskLoading(false)
          if (!isNotAvailable(e)) setRiskAvailable(false)
        })
    },
    [],
  )

  useEffect(() => {
    loadRisk(disease)
  }, [disease, loadRisk])

  // State list for "Jump to state", from the boundary file itself, so
  // the list can never claim a state the map does not draw.
  useEffect(() => {
    fetch('/data/india_states.geojson')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((g: { features: Array<{ properties: { NAME_1: string } }> }) =>
        setStateNames(g.features.map((f) => f.properties.NAME_1).sort()),
      )
      .catch(() => setStateNames([]))
  }, [])

  // Week slider: re-fetch the risk map for the chosen week.
  useEffect(() => {
    if (!risk || weekIdx < 0 || weeks[weekIdx] === risk.week) return
    loadRisk(disease, weeks[weekIdx])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [weekIdx])

  // Alert feed: /alerts/v2 first, GET /alerts as the documented fallback.
  // Reloads when the signed-in user changes: /alerts/v2 is role-scoped,
  // so the logged-out feed is not the signed-in feed.
  useEffect(() => {
    setFeedState('loading')
    apiV2
      .alertsV2(undefined, disease)
      .then((list) => {
        setFeed(toFeed(list))
        setFeedState('ok')
        setFeedNote('Source: GET /alerts/v2')
      })
      .catch(() =>
        api
          .alerts(undefined, disease)
          .then((list: AlertItem[]) => {
            setFeed(
              list.slice(0, 8).map((a) => ({
                key: String(a.id),
                level: a.forecast_cases > a.threshold ? 'high' : 'watch',
                district: a.district ?? null,
                state: a.state,
                disease: a.disease,
                date: a.alert_date,
                cases: a.forecast_cases,
                threshold: a.threshold,
                message: a.message,
              })),
            )
            setFeedState('ok')
            setFeedNote('Source: GET /alerts (v2 feed not live yet)')
          })
          .catch((e: Error) => {
            setFeedState('unavailable')
            setFeedNote(e.message)
          }),
      )
  }, [disease, user])

  useEffect(() => {
    api
      .nipahClusters()
      .then((c) => {
        setNipah(c.slice(0, 5))
        setNipahAvailable(true)
      })
      .catch(() => setNipahAvailable(false))
  }, [])

  // Live events (SSE). Failure just means live updates are off.
  useEffect(() => {
    let es: EventSource | null = null
    try {
      es = new EventSource(apiV2.eventsUrl())
      esRef.current = es
      es.onopen = () => setLive('on')
      es.onerror = () => setLive('unavailable')
      es.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data) as { message?: string; district?: string; state?: string; disease?: string; date?: string }
          const liveMessage = data.message
          if (liveMessage) {
            setFeed((f) => [
              {
                key: `live-${Date.now()}`,
                level: 'watch',
                district: data.district ?? null,
                state: data.state ?? '',
                disease: data.disease ?? disease,
                date: data.date ?? new Date().toISOString().slice(0, 10),
                cases: 0,
                threshold: 0,
                message: liveMessage,
              },
              ...f,
            ])
          }
        } catch {
          // ignore a malformed event
        }
      }
    } catch {
      setLive('unavailable')
    }
    return () => {
      es?.close()
      esRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const risks: DistrictRisk[] = risk?.districts ?? []
  const selectedRisk = selected
    ? risks.find((r) => r.district.toLowerCase() === selected.district.toLowerCase()) ?? null
    : null

  const scrollToMap = () => {
    setHeroOpen(false)
    document.getElementById('live-map')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }

  return (
    // On a phone the whole screen scrolls (map first, alerts below):
    // the old fixed-height layout squeezed the map into a ~260 px
    // band on a 360 px phone even though the country "fitted".
    // On desktop the screen does not scroll; the map fills the rest.
    <div className="flex h-full flex-col overflow-y-auto lg:overflow-hidden">
      {/* 3D hero band — the user's India-map clip, muted and looping,
          with the black hero card overlaid. It sits above the map in
          normal flow and collapses on demand, so it never blocks the
          map or the buttons. */}
      {/* 3D hero band — hidden while the map is expanded, so the whole
          country gets the full height. */}
      {heroOpen && !mapExpanded ? (
        <section
          aria-label="India outbreak watch — 3D map preview"
          className="relative shrink-0 overflow-hidden bg-[#08191d]"
        >
          <img
            src={heroImgFailed || heroReducedMotion ? '/hero-india-virus-fallback.png' : '/hero-india-virus.gif'}
            alt=""
            aria-hidden="true"
            loading="lazy"
            decoding="async"
            onError={() => setHeroImgFailed(true)}
            className="absolute inset-0 h-full w-full object-cover object-[70%_50%] opacity-70"
          />
          <div
            className="absolute inset-0 bg-gradient-to-r from-black/70 via-black/35 to-black/10"
            aria-hidden="true"
          />
          <div className="relative px-3 py-3 sm:px-4">
            <HeroCard
              eyebrow="District command screen"
              pill={disease}
              title="India outbreak watch"
              text={
                week
                  ? `Week of ${fmtDate(week)} · ${risks.length} districts reporting · tap a district for its trend, beds and next action.`
                  : 'Tap a district for its trend, beds and next action.'
              }
            />
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Button onClick={scrollToMap} size="sm">
                View live map ↓
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setHeroOpen(false)}
                className="border-white/40 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                Hide hero
              </Button>
              <span className="text-xs text-white/70">
                3D India map clip · no sound · grey on the map means no data
              </span>
            </div>
          </div>
        </section>
      ) : (
        <div className="shrink-0 border-b border-line bg-surface px-3 py-1.5">
          <Button variant="ghost" size="sm" onClick={() => setHeroOpen(true)} className="h-7 px-2 text-xs">
            Show 3D India hero ↑
          </Button>
        </div>
      )}

      <div className="flex flex-none flex-col lg:min-h-0 lg:flex-1 lg:flex-row">
      {/* Map column — tall: the old 52vh, then 62vh, column cropped
          Kashmir/Ladakh at the top and Kanyakumari at the bottom, and
          on a phone the map was squeezed into a ~260 px band. The
          map canvas is now a fixed 62vh on a phone (alerts scroll
          below it) and fills the remaining height on desktop, and
          the hero above it is collapsed by default. */}
      <div className="relative flex flex-none flex-col lg:h-full lg:min-h-0 lg:flex-1">
        <div className="flex flex-nowrap items-center gap-2 overflow-x-auto border-b border-line bg-surface px-3 py-2 sm:flex-wrap">
          <Label htmlFor="disease">Disease</Label>
          <Select value={disease} onValueChange={setDisease}>
            <SelectTrigger id="disease" className="w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {DISEASES.map((d) => (
                <SelectItem key={d} value={d}>
                  {d}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {riskLoading && (
            <span className="text-xs text-muted-foreground" role="status">
              Loading risk data…
            </span>
          )}
          {risk && (
            <span className="text-xs text-muted-foreground">
              Week of {fmtDate(week)} · Source: {risk.source} · {fmtDate(risk.generated_at)}
            </span>
          )}
          <span className="ml-auto text-xs text-muted-foreground">
            {live === 'on' ? '● Live updates on' : live === 'unavailable' ? 'Live updates not available' : 'Connecting…'}
          </span>
        </div>

        {/* Whole-India controls: jump to a state, zoom to the island
            UTs that are invisible at national zoom, re-fit the whole
            country, or expand the map to the full width. */}
        <div className="flex flex-nowrap items-center gap-2 overflow-x-auto border-b border-line bg-surface px-3 py-2 sm:flex-wrap">
          <Label htmlFor="jump-state" className="shrink-0">Jump to state</Label>
          <Select
            value=""
            onValueChange={(name) => requestFocus({ kind: 'state', name })}
          >
            <SelectTrigger id="jump-state" className="w-52">
              <SelectValue placeholder="All 36 states & UTs" />
            </SelectTrigger>
            <SelectContent>
              {stateNames.map((s) => (
                <SelectItem key={s} value={s}>
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Button variant="outline" size="sm" onClick={() => requestFocus({ kind: 'whole' })}>
            Show whole India
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              requestFocus({ kind: 'bbox', bounds: [[92.2, 6.7], [94.3, 13.7]] })
            }
          >
            Andaman &amp; Nicobar
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              requestFocus({ kind: 'bbox', bounds: [[72.1, 8.2], [73.8, 11.8]] })
            }
          >
            Lakshadweep
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setMapExpanded((v) => !v)
              requestFocus({ kind: 'whole' })
            }}
          >
            {mapExpanded ? 'Exit full map' : '⛶ Full map'}
          </Button>
          <span className="text-xs text-muted-foreground">
            36 states &amp; UTs · 786 districts on the map
          </span>
        </div>

        <div id="live-map" className="relative h-[62vh] lg:h-auto lg:flex-1">
          <RiskMap
            risks={risks}
            riskAvailable={riskAvailable}
            selected={selected?.district ?? null}
            onSelect={(district, state) => setSelected({ district, state })}
            onMapError={setMapError}
            focusRequest={focusRequest}
            disease={disease}
            weekLabel={week ? `Week of ${fmtDate(week)}` : ''}
          />
          {selected && (
            <DistrictPanel
              district={selected.district}
              state={selected.state || '—'}
              disease={disease}
              risk={selectedRisk}
              user={user}
              onClose={() => setSelected(null)}
            />
          )}
        </div>

        {/* Time slider + legend */}
        <div className="border-t border-line bg-surface px-3 py-2">
          <div className="flex flex-wrap items-center gap-3">
            <Label htmlFor="week-slider">Week</Label>
            <Slider
              id="week-slider"
              min={0}
              max={Math.max(weeks.length - 1, 0)}
              step={1}
              value={[weekIdx < 0 ? 0 : weekIdx]}
              disabled={weeks.length === 0}
              onValueChange={([v]) => setWeekIdx(v)}
              className="w-48 sm:w-64"
              aria-label="Choose week"
            />
            <span className="text-xs text-ink">
              {week ? fmtDate(week) : 'No weeks available'}
            </span>
            <div className="ml-auto flex flex-wrap items-center gap-2" aria-label="Risk legend — what each colour means">
              {(Object.keys(RISK_META) as Array<keyof typeof RISK_META>).map((k) => (
                <span key={k} className="inline-flex items-center gap-1 text-xs text-ink-soft">
                  <span
                    className="inline-block h-3 w-3 rounded-sm border border-line"
                    style={{ background: RISK_META[k].fill }}
                  />
                  {RISK_META[k].label}
                </span>
              ))}
            </div>
          </div>
          {mapError && <p className="mt-1 text-xs text-danger">{mapError}</p>}
        </div>
      </div>

      {/* Alert feed column — hidden while the map is expanded. */}
      {!mapExpanded && (
      <div className="thin-scroll w-full shrink-0 overflow-y-auto border-t border-line bg-surface lg:h-full lg:w-[340px] lg:border-l lg:border-t-0">
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold text-ink">Alerts</h2>
          <Button variant="ghost" size="sm" onClick={goAlerts} className="h-7 px-2 text-xs">
            View all →
          </Button>
        </div>
        <div className="space-y-2 px-3 py-3">
          {feedState === 'loading' && (
            <>
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </>
          )}
          {feedState === 'unavailable' && (
            <Alert variant="destructive">
              <AlertDescription>Alert feed not available: {feedNote}</AlertDescription>
            </Alert>
          )}
          {feedState === 'ok' && feed.length === 0 && (
            <p className="text-sm text-muted-foreground">No alerts for {disease} right now.</p>
          )}
          {feed.map((a) => (
            <Card key={a.key} className="depth-card tilt-3d">
              <CardContent className="p-3">
                <div className="flex items-center gap-2">
                  <RiskBadge
                    level={a.level === 'high' ? 'high' : a.level === 'watch' ? 'watch' : 'low'}
                  />
                  <span className="text-xs text-muted-foreground">{fmtDate(a.date)}</span>
                </div>
                <p className="mt-1 text-sm font-medium text-ink">
                  {a.district ? `${a.district}, ` : ''}
                  {a.state} — {a.disease}
                </p>
                <p className="text-sm text-ink-soft">{a.message}</p>
                {a.threshold > 0 && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    {a.cases} cases vs threshold {a.threshold}
                  </p>
                )}
              </CardContent>
            </Card>
          ))}
          {feedState === 'ok' && <p className="text-xs text-muted-foreground">{feedNote}</p>}
        </div>

        {/* Nipah / AES watch — "investigate", never "confirmed" */}
        <div className="border-t border-line px-4 py-3">
          <h2 className="text-sm font-semibold text-ink">Nipah / AES cluster watch</h2>
          <p className="mb-2 text-xs text-muted-foreground">Clusters flagged for investigation — not confirmed Nipah.</p>
          {!nipahAvailable && (
            <Alert>
              <AlertDescription>Cluster watch not available.</AlertDescription>
            </Alert>
          )}
          {nipahAvailable && nipah.length === 0 && (
            <p className="text-sm text-muted-foreground">No AES clusters flagged right now.</p>
          )}
          <ul className="space-y-1">
            {nipah.map((c, i) => (
              <li key={`${c.district}-${c.week}-${i}`} className="text-sm text-ink-soft">
                <span className="font-medium text-ink">{c.district}</span>, {c.state} ·{' '}
                {fmtDate(c.week)} · {c.cases} cases (baseline {c.baseline_8w}) — investigate
              </li>
            ))}
          </ul>
          {nipahAvailable && nipah.length > 0 && (
            <p className="mt-1 text-xs text-muted-foreground">Source: EpiClim AES reports · IDSP</p>
          )}
        </div>
      </div>
      )}
      </div>
    </div>
  )
}

function toFeed(list: AlertV2[]): FeedAlert[] {
  return list.slice(0, 8).map((a) => ({
    key: String(a.id),
    level: a.level,
    district: a.district ?? null,
    state: a.state,
    disease: a.disease,
    date: a.alert_date,
    cases: a.cases,
    threshold: a.threshold,
    message: a.message,
  }))
}
