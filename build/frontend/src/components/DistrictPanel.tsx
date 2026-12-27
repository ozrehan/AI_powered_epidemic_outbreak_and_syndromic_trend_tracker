// District side panel: trend, reason, freshness, next action, beds.
// Opens as a shadcn Sheet when a district is clicked on the map —
// right side, 380px on desktop; full-width bottom sheet on mobile.
// Esc closes it (Radix). Beds shown here are ONLY hospital-reported
// free beds with a timestamp (GET /api/v2/beds). The old "beds needed
// from forecast" number is never rendered, even though GET /beds
// still returns it.
import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import {
  api,
  apiV2,
  fmtDate,
  freshness,
  RISK_META,
  type AuthUser,
  type BedsV2Response,
  type DistrictRisk,
  type LabResultInput,
  type TrendResponse,
} from '../api'
import { Alert, AlertDescription } from '../components/ui/alert'
import { Button } from '../components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '../components/ui/dialog'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from '../components/ui/sheet'
import { Skeleton } from '../components/ui/skeleton'
import RiskBadge from '../components/RiskBadge'
import TrendSpark from './TrendSpark'
import VirusMotif from './VirusMotif'

interface Props {
  district: string
  state: string
  disease: string
  risk: DistrictRisk | null
  user: AuthUser | null
  onClose: () => void
}

const canWriteLab = (u: AuthUser | null) => u?.role === 'admin' || u?.role === 'state_officer'

function nextAction(risk: DistrictRisk | null): string {
  if (!risk) return 'No risk assessment for this district — verify with the district surveillance officer before acting.'
  if (risk.level === 'high') return 'Act now: alert the district surveillance officer and check hospital readiness today.'
  if (risk.level === 'watch') return 'Watch: ask the district team to confirm this week’s reports and re-check in 7 days.'
  if (risk.level === 'low') return 'No action needed — routine weekly monitoring.'
  return 'No data for this district — treat as unknown, not safe. Ask the district team to report.'
}

export default function DistrictPanel({ district, state, disease, risk, user, onClose }: Props) {
  const [trend, setTrend] = useState<TrendResponse | null>(null)
  const [trendError, setTrendError] = useState<string | null>(null)
  // State trend shown ONLY when the district trend is missing, and
  // always labelled as a state trend — never as the district trend.
  const [stateTrend, setStateTrend] = useState<TrendResponse | null>(null)
  // Plain-language forecast reasons (the model's inputs in words).
  // When the district-disease has no reports at all, the endpoint
  // returns an empty list plus a note saying so — show the note,
  // so "no reasons" never looks like a loading failure.
  const [reasons, setReasons] = useState<string[]>([])
  const [reasonsNote, setReasonsNote] = useState<string | null>(null)
  const [beds, setBeds] = useState<BedsV2Response | null>(null)
  const [bedsState, setBedsState] = useState<'loading' | 'ok' | 'unavailable'>('loading')
  // TEST bed reports are NEVER in the live view. This toggle is the
  // test view: it asks for ?include_test=true and labels every TEST
  // row, so test counts are never mistaken for real beds.
  const [showTestBeds, setShowTestBeds] = useState(false)
  const [labOpen, setLabOpen] = useState(false)
  const [labMsg, setLabMsg] = useState<string | null>(null)
  const [lab, setLab] = useState<LabResultInput>({
    district,
    disease,
    week: '',
    samples_tested: 0,
    positives: 0,
    confirmation_status: 'suspected',
    lab_name: '',
    reference: '',
    state_ut: state,
  })

  useEffect(() => {
    setTrend(null)
    setTrendError(null)
    setStateTrend(null)
    api
      .trend(state, disease, 12, district)
      .then(setTrend)
      .catch((e: Error) => {
        setTrendError(e.message)
        // Fallback: the state trend, labelled as state — the district
        // name on the map and in EpiClim do not always match (renames,
        // e.g. Ahmadnagar/Ahmednagar), so a district can genuinely
        // have no trend while its state does.
        api
          .trend(state, disease, 12)
          .then(setStateTrend)
          .catch(() => setStateTrend(null))
      })
    setReasons([])
    setReasonsNote(null)
    apiV2
      .forecastReasons(state, district, disease)
      .then((r) => {
        setReasons(r.reasons ?? [])
        setReasonsNote(r.reasons?.length ? null : (r.note ?? null))
      })
      .catch(() => {
        setReasons([])
        setReasonsNote(null)
      })
    setBedsState('loading')
    apiV2
      .bedsV2(state, district, showTestBeds)
      .then((b) => {
        setBeds(b)
        setBedsState('ok')
      })
      .catch(() => {
        setBedsState('unavailable')
      })
  }, [district, state, disease, showTestBeds])

  const fresh = freshness(risk?.data_date ?? trend?.weeks?.[(trend.weeks?.length ?? 0) - 1]?.date ?? null)
  const level = risk?.level ?? 'no-data'

  const submitLab = async () => {
    setLabMsg(null)
    try {
      await api.submitLabResult(lab)
      setLabOpen(false)
      toast.success('Lab result saved.')
    } catch (e) {
      setLabMsg(e instanceof Error ? e.message : 'Could not save the lab result.')
    }
  }

  return (
    <Sheet
      open
      onOpenChange={(o) => {
        if (!o) onClose()
      }}
    >
      <SheetContent
        side="right"
        aria-label={`Details for ${district} district`}
        className="district-panel flex w-full flex-col gap-0 overflow-hidden border-l-0 border-t p-0 inset-x-0 bottom-0 top-auto h-[70vh] sm:inset-y-0 sm:bottom-auto sm:left-auto sm:right-0 sm:top-0 sm:h-full sm:w-[380px] sm:max-w-[380px] sm:border-l sm:border-t-0"
      >
        {/* Black hero header: district, pill, short line, motif. */}
        <div className="hero-card relative flex items-start gap-3 overflow-hidden px-5 py-4">
          <div className="min-w-0 flex-1">
            <SheetTitle className="text-lg font-bold leading-tight text-white">{district}</SheetTitle>
            <SheetDescription className="text-sm text-white/80">
              {state} · {disease}
            </SheetDescription>
            <div className="mt-2 flex items-center gap-2">
              <RiskBadge level={level} />
              <span className="text-xs text-white/70">{RISK_META[level].label}</span>
            </div>
          </div>
          <VirusMotif size={64} className="shrink-0" />
        </div>

        <div className="thin-scroll flex-1 space-y-4 overflow-y-auto px-4 py-4">
          {risk?.reason && <p className="text-sm text-ink-soft">{risk.reason}</p>}
          {reasons.length > 0 && (
            <div className="mt-2">
              <p className="text-sm font-medium">Why this forecast — the model&apos;s inputs, in words</p>
              <ul className="list-disc pl-5 text-sm text-ink-soft">
                {reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
              <p className="text-xs text-muted-foreground">
                These are reporting facts, not causes — and not SHAP values.
              </p>
            </div>
          )}
          {reasons.length === 0 && reasonsNote && (
            <p className="mt-2 text-sm text-ink-soft">{reasonsNote}</p>
          )}

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Cases — last 12 weeks</CardTitle>
            </CardHeader>
            <CardContent>
              {trendError ? (
                stateTrend ? (
                  <>
                    <Alert>
                      <AlertDescription>
                        District trend not available for {district} ({trendError}).
                        Showing the state trend instead — this is {state} as a whole, not {district}.
                      </AlertDescription>
                    </Alert>
                    <TrendSpark weeks={stateTrend.weeks} />
                    <p className="mt-1 text-sm text-ink">
                      {stateTrend.total_cases.toLocaleString('en-IN')} cases in {stateTrend.weeks_returned}{' '}
                      {stateTrend.weeks_returned === 1 ? 'week' : 'weeks'} — state trend for {state}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Source: EpiClim (IDSP weekly reports)
                      {stateTrend.weeks?.[(stateTrend.weeks?.length ?? 0) - 1]?.date
                        ? ` · ${stateTrend.weeks[(stateTrend.weeks.length ?? 0) - 1].date}`
                        : ''}
                    </p>
                  </>
                ) : (
                  <Alert variant="destructive">
                    <AlertDescription>Trend not available: {trendError}</AlertDescription>
                  </Alert>
                )
              ) : !trend ? (
                <Skeleton className="h-16 w-full" />
              ) : (
                <>
                  <TrendSpark weeks={trend.weeks} />
                  <p className="mt-1 text-sm text-ink">
                    {trend.total_cases.toLocaleString('en-IN')} cases in {trend.weeks_returned}{' '}
                    {trend.weeks_returned === 1 ? 'week' : 'weeks'}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Source: EpiClim (IDSP weekly reports)
                    {trend.weeks?.[(trend.weeks?.length ?? 0) - 1]?.date
                      ? ` · ${trend.weeks[(trend.weeks.length ?? 0) - 1].date}`
                      : ''}
                  </p>
                </>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Data freshness</CardTitle>
            </CardHeader>
            <CardContent>
              <p className={`text-sm font-medium ${fresh.stale ? 'text-danger' : 'text-ok'}`}>{fresh.label}</p>
              <p className="text-xs text-muted-foreground">
                Source: Risk map feed
                {risk?.data_date ? ` · ${risk.data_date}` : ''}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Next action</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-ink-soft">{nextAction(risk)}</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Total hospital beds in the state — real, published</CardTitle>
            </CardHeader>
            <CardContent>
              {bedsState === 'loading' && <Skeleton className="h-10 w-full" />}
              {bedsState === 'ok' && beds?.infrastructure ? (
                <>
                  <p className="text-sm">
                    <span className="font-medium text-ink">
                      {beds.infrastructure.total_beds.toLocaleString('en-IN')} beds
                    </span>{' '}
                    <span className="text-ink-soft">in {beds.infrastructure.state}</span>
                  </p>
                  <ul className="mt-1 space-y-0.5">
                    {beds.infrastructure.breakdown.map((b) => (
                      <li key={b.facility_type} className="flex justify-between gap-2 text-sm">
                        <span className="text-ink-soft">{b.facility_type}</span>
                        <span className="font-medium text-ink">{b.total_beds.toLocaleString('en-IN')}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Source: {beds.infrastructure.source} · as on {fmtDate(beds.infrastructure.as_on_date)}. State
                    total only — no district-level bed data exists publicly, so this is NOT the district&apos;s beds.
                    These are total beds, not free beds.
                  </p>
                </>
              ) : (
                bedsState === 'ok' && (
                  <p className="text-sm text-muted-foreground">
                    No verified state bed data loaded — no number is shown rather than an estimate.
                  </p>
                )
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Free hospital beds — reported by hospitals</CardTitle>
            </CardHeader>
            <CardContent>
              {bedsState === 'loading' && <Skeleton className="h-10 w-full" />}
              {bedsState === 'unavailable' && (
                <Alert>
                  <AlertDescription>
                    Bed reports not available — the hospital bed feed is not live yet. No bed
                    number is shown rather than an estimate.
                  </AlertDescription>
                </Alert>
              )}
              {bedsState === 'ok' && beds && (
                <>
                  <label className="mb-2 flex items-start gap-2 text-xs text-muted-foreground">
                    <input
                      type="checkbox"
                      checked={showTestBeds}
                      onChange={(e) => setShowTestBeds(e.target.checked)}
                      className="mt-0.5"
                    />
                    <span>
                      Show TEST bed reports (labelled TEST — test counts, never real beds).
                    </span>
                  </label>
                  {(beds.hospitals ?? []).length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      {showTestBeds
                        ? 'No hospital has reported free beds for this district — not even a TEST report.'
                        : 'No hospital has reported free beds for this district.'}
                    </p>
                  ) : (
                    <ul className="space-y-1">
                      {(beds.hospitals ?? []).map((h) => (
                        <li key={h.hospital} className="flex justify-between gap-2 text-sm">
                          <span className="text-ink-soft">
                            {h.hospital}
                            {h.is_test && (
                              <span className="ml-1 rounded bg-amber-100 px-1 text-[10px] font-semibold text-amber-800">
                                TEST
                              </span>
                            )}
                            <span className="block text-xs text-muted-foreground">
                              Reported {fmtDate(h.reported_at)}
                              {h.icu_free_beds != null ? ` · ICU free ${h.icu_free_beds}` : ''}
                              {h.duplicate_flag ? ' · flagged as a possible duplicate' : ''}
                            </span>
                          </span>
                          <span className="font-medium text-ink">
                            {h.free_beds} free <span className="text-xs text-muted-foreground">of {h.total_beds}</span>
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="mt-1 text-xs text-muted-foreground">
                    Source: {beds.source} · {fmtDate(beds.as_of)}
                    {showTestBeds ? ' · TEST view — test rows included' : ' · live view — TEST reports excluded'}
                  </p>
                </>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Lab results</CardTitle>
            </CardHeader>
            <CardContent>
              {canWriteLab(user) ? (
                <Dialog open={labOpen} onOpenChange={setLabOpen}>
                  <DialogTrigger asChild>
                    <Button variant="outline">Enter lab result</Button>
                  </DialogTrigger>
                  <DialogContent className="sm:max-w-md">
                    <DialogHeader>
                      <DialogTitle>Enter lab result</DialogTitle>
                      <DialogDescription>
                        {district}, {state} · {disease}
                      </DialogDescription>
                    </DialogHeader>
                    <div className="space-y-3">
                      <div className="space-y-1.5">
                        <Label htmlFor="lab-week">Week (Monday date)</Label>
                        <Input
                          id="lab-week"
                          type="date"
                          value={lab.week}
                          onChange={(e) => setLab({ ...lab, week: e.target.value })}
                        />
                      </div>
                      <div className="grid grid-cols-2 gap-3">
                        <div className="space-y-1.5">
                          <Label htmlFor="lab-samples">Samples tested</Label>
                          <Input
                            id="lab-samples"
                            type="number"
                            min={0}
                            value={lab.samples_tested}
                            onChange={(e) => setLab({ ...lab, samples_tested: Number(e.target.value) })}
                          />
                        </div>
                        <div className="space-y-1.5">
                          <Label htmlFor="lab-positives">Positives</Label>
                          <Input
                            id="lab-positives"
                            type="number"
                            min={0}
                            value={lab.positives}
                            onChange={(e) => setLab({ ...lab, positives: Number(e.target.value) })}
                          />
                        </div>
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="lab-confirmation">Confirmation</Label>
                        <Select
                          value={lab.confirmation_status}
                          onValueChange={(v) => setLab({ ...lab, confirmation_status: v })}
                        >
                          <SelectTrigger id="lab-confirmation">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="suspected">Suspected</SelectItem>
                            <SelectItem value="presumptive">Presumptive</SelectItem>
                            <SelectItem value="lab-confirmed">Lab-confirmed</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="lab-name">Lab name</Label>
                        <Input
                          id="lab-name"
                          value={lab.lab_name}
                          onChange={(e) => setLab({ ...lab, lab_name: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="lab-ref">Reference</Label>
                        <Input
                          id="lab-ref"
                          value={lab.reference}
                          onChange={(e) => setLab({ ...lab, reference: e.target.value })}
                        />
                      </div>
                      <Button onClick={submitLab} className="w-full">
                        Save lab result
                      </Button>
                      {labMsg && <p className="text-xs text-muted-foreground">{labMsg}</p>}
                    </div>
                  </DialogContent>
                </Dialog>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Lab entry is for authorised officers only. Sign in as a state officer or admin
                  to enter results.
                </p>
              )}
            </CardContent>
          </Card>
        </div>
      </SheetContent>
    </Sheet>
  )
}
