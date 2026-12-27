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
  type RiskLevel,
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
import { ArrowLeft } from 'lucide-react'
import { Skeleton } from '../components/ui/skeleton'
import RiskBadge from '../components/RiskBadge'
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
  const [stateMix, setStateMix] = useState<Record<RiskLevel, number> | null>(null)
  useEffect(() => {
    let live = true
    apiV2
      .riskMap(disease)
      .then((r) => {
        if (!live) return
        const c: Record<RiskLevel, number> = { high: 0, watch: 0, low: 0, 'no-data': 0 }
        for (const d of r.districts) if (d.state === state) c[d.level] += 1
        setStateMix(c)
      })
      .catch(() => live && setStateMix(null))
    return () => {
      live = false
    }
  }, [disease, state])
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

  const chartWeeks = (trend ?? stateTrend)?.weeks?.slice(-12) ?? []
  const chartMax = Math.max(...chartWeeks.map((w) => w.cases), 1)
  const mixTotal = stateMix
    ? stateMix.high + stateMix.watch + stateMix.low + stateMix['no-data']
    : 0
  let mixAcc = 0
  const mixSegs = stateMix
    ? (['high', 'watch', 'low', 'no-data'] as RiskLevel[]).map((level) => {
        const frac = mixTotal ? stateMix[level] / mixTotal : 0
        const seg = { level, frac, start: mixAcc, count: stateMix[level] }
        mixAcc += frac
        return seg
      })
    : []

  return (
    <div className="mx-auto max-w-[1100px] space-y-4 p-4 sm:p-6" aria-label={`Details for ${district} district`}>
      <button
        type="button"
        onClick={onClose}
        className="glass-btn glass-btn-primary flex items-center gap-2 px-4 py-2 text-sm font-semibold"
      >
        <ArrowLeft className="h-4 w-4" /> Back to map
      </button>
        {/* Black hero header: district, pill, short line, motif. */}
        <div className="hero-card relative flex items-start gap-3 overflow-hidden rounded-3xl px-6 py-6">
          <div className="min-w-0 flex-1">
            <h1 className="text-[34px] font-bold leading-tight text-white">{district}</h1>
            <p className="text-sm text-white/80">
              {state} · {disease}
            </p>
            <div className="mt-2 flex items-center gap-2">
              <RiskBadge level={level} />
              <span className="text-xs text-white/70">{RISK_META[level].label}</span>
            </div>
          </div>
          <VirusMotif size={110} className="shrink-0" />
        </div>

        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {[
              { label: 'Risk level', value: RISK_META[level].text },
              { label: 'Recent cases (12 wks)', value: trend ? String(trend.total_cases) : stateTrend ? `${stateTrend.total_cases} (state)` : '—' },
              { label: 'Data date', value: risk?.data_date ?? 'No date reported' },
              { label: 'Freshness', value: fresh.label },
            ].map((st) => (
              <div key={st.label} className="rounded-3xl border border-neutral-100 bg-white p-4 shadow-[0_8px_30px_rgba(0,0,0,0.06)]">
                <p className="text-lg font-bold leading-snug text-slate-900">{st.value}</p>
                <p className="mt-1 text-[13px] text-slate-400">{st.label}</p>
              </div>
            ))}
          </div>

          <div className="rounded-3xl border border-neutral-100 bg-white p-5 shadow-[0_8px_30px_rgba(0,0,0,0.06)]">
            {risk?.reason && <p className="text-[15px] leading-relaxed text-slate-700">{risk.reason}</p>}
            {reasons.length > 0 && (
              <div className="mt-3">
                <h2 className="text-lg font-bold text-slate-900">Why this forecast — the model&apos;s inputs, in words</h2>
                <ul className="mt-2 space-y-1.5 text-[15px] text-slate-600">
                  {reasons.map((r) => (
                    <li key={r} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-black" />{r}</li>
                  ))}
                </ul>
                <p className="mt-3 text-[13px] text-slate-400">
                  These are reporting facts, not causes — and not SHAP values.
                </p>
              </div>
            )}
            {reasons.length === 0 && reasonsNote && (
              <p className="mt-2 text-[15px] text-slate-600">{reasonsNote}</p>
            )}
          </div>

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


          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  Cases bar graph — last 12 weeks{trend ? '' : stateTrend ? ` (${state} state trend)` : ''}
                </CardTitle>
              </CardHeader>
              <CardContent>
                {chartWeeks.length ? (
                  <>
                    <div className="flex h-40 items-end gap-1.5" role="img" aria-label="Weekly cases bar graph">
                      {chartWeeks.map((w) => (
                        <div key={w.date} className="flex flex-1 flex-col items-center gap-1">
                          <span className="text-[10px] font-medium text-slate-500">{w.cases}</span>
                          <div
                            className="w-full rounded-t-md bg-neutral-900"
                            style={{ height: `${Math.max(3, (w.cases / chartMax) * 110)}px` }}
                            title={`${w.date}: ${w.cases} cases`}
                          />
                          <span className="text-[9px] text-slate-400">{w.date.slice(5)}</span>
                        </div>
                      ))}
                    </div>
                    <p className="mt-2 text-xs text-muted-foreground">
                      Weekly {disease} cases · {chartWeeks[0].date} → {chartWeeks[chartWeeks.length - 1].date} · Source: EpiClim (IDSP)
                    </p>
                  </>
                ) : (
                  <p className="text-sm text-muted-foreground">Bar graph not available — no trend data returned.</p>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Risk-zone pie — {state} districts ({disease})</CardTitle>
              </CardHeader>
              <CardContent>
                {stateMix && mixTotal ? (
                  <div className="flex items-center gap-5">
                    <svg viewBox="0 0 120 120" className="h-36 w-36 shrink-0" role="img" aria-label="Risk zone pie chart">
                      {mixSegs.map((seg) => {
                        const r = 48
                        const c = 2 * Math.PI * r
                        return (
                          <circle key={seg.level} cx="60" cy="60" r={r} fill="none"
                            stroke={RISK_META[seg.level].colour} strokeWidth="20"
                            strokeDasharray={`${Math.max(0, seg.frac * c - 2)} ${c}`}
                            strokeDashoffset={-seg.start * c} transform="rotate(-90 60 60)" />
                        )
                      })}
                      <text x="60" y="57" textAnchor="middle" fontSize="17" fontWeight="700" fill="#0f172a">{mixTotal}</text>
                      <text x="60" y="73" textAnchor="middle" fontSize="9" fill="#64748b">districts</text>
                    </svg>
                    <ul className="space-y-2 text-[13px] text-slate-600">
                      {mixSegs.map((seg) => (
                        <li key={seg.level} className="flex items-center gap-2">
                          <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: RISK_META[seg.level].colour }} />
                          {RISK_META[seg.level].text}: {seg.count} ({Math.round(seg.frac * 1000) / 10}%)
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">Pie chart not available — risk map did not answer.</p>
                )}
              </CardContent>
            </Card>
          </div>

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
    </div>
  )
}
