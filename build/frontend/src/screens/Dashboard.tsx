// Landing dashboard matching Rehan's reference layout (27 Dec 2026):
// hero, 4 stat cards, Together card, India Outbreak Map + Recent
// Alerts, Epidemic Trends + State-wise Overview + Insights.
// Every number is real backend data — no fabricated deltas/times.
// Data is IDSP 2009–2022; the week shown is the real data week.
import { useEffect, useMemo, useState } from 'react'
import {
  api,
  apiV2,
  RISK_META,
  type DistrictRisk,
  type NipahCluster,
  type RiskLevel,
  type TrendWeek,
} from '../api'
import RiskMap from '../components/RiskMap'
import DistrictPanel from '../components/DistrictPanel'

const TOTAL_DISTRICTS = 786

export default function Dashboard({
  goAlerts,
  goAbout,
  search,
}: {
  goAlerts: () => void
  goAbout: () => void
  search: string
}) {
  const [risks, setRisks] = useState<DistrictRisk[]>([])
  const [week, setWeek] = useState<string>('')
  const [riskOk, setRiskOk] = useState(true)
  const [clusters, setClusters] = useState<NipahCluster[]>([])
  const [alertCount, setAlertCount] = useState<number | null>(null)
  const [trend, setTrend] = useState<TrendWeek[]>([])
  const [selected, setSelected] = useState<{ district: string; state: string } | null>(null)

  useEffect(() => {
    apiV2
      .riskMap('Dengue')
      .then((r) => {
        setRisks(r.districts)
        setWeek(r.week)
        setRiskOk(true)
      })
      .catch(() => setRiskOk(false))
    api.nipahClusters().then(setClusters).catch(() => setClusters([]))
    api.alerts().then((a) => setAlertCount(a.length)).catch(() => setAlertCount(null))
    api
      .trend('Maharashtra', 'Dengue', 52)
      .then((t) => setTrend(t.weeks))
      .catch(() => setTrend([]))
  }, [])

  const counts = useMemo(() => {
    const c: Record<RiskLevel, number> = { high: 0, watch: 0, low: 0, 'no-data': 0 }
    for (const r of risks) c[r.level] += 1
    c['no-data'] = Math.max(0, TOTAL_DISTRICTS - risks.length)
    return c
  }, [risks])
  const coverage = risks.length
    ? Math.round(((TOTAL_DISTRICTS - counts['no-data']) / TOTAL_DISTRICTS) * 1000) / 10
    : null
  const weekLabel = week
    ? new Date(`${week}T00:00:00`).toLocaleDateString('en-GB', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
      })
    : '—'
  const topHigh = risks.filter((r) => r.level === 'high')
  const searchHits = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (q.length < 2) return []
    return risks
      .filter(
        (r) =>
          r.district.toLowerCase().includes(q) || r.state.toLowerCase().includes(q),
      )
      .slice(0, 6)
  }, [search, risks])

  // Trend line (real Maharashtra Dengue weekly cases).
  const trendPath = useMemo(() => {
    if (trend.length < 2) return ''
    const max = Math.max(...trend.map((t) => t.cases), 1)
    return trend
      .map(
        (t, i) =>
          `${i === 0 ? 'M' : 'L'}${(i / (trend.length - 1)) * 560},${150 - (t.cases / max) * 130}`,
      )
      .join(' ')
  }, [trend])

  // Donut segments from real counts.
  const donut = useMemo(() => {
    const order: RiskLevel[] = ['high', 'watch', 'low', 'no-data']
    let acc = 0
    return order.map((level) => {
      const frac = counts[level] / TOTAL_DISTRICTS
      const seg = { level, frac, start: acc }
      acc += frac
      return seg
    })
  }, [counts])

  if (selected) {
    return (
      <DistrictPanel
        district={selected.district}
        state={selected.state}
        disease="Dengue"
        risk={risks.find((r) => r.district === selected.district) ?? null}
        user={null}
        onClose={() => setSelected(null)}
      />
    )
  }

  const card =
    'rounded-3xl bg-white shadow-[0_8px_30px_rgba(0,0,0,0.06)] border border-neutral-100'

  return (
    <div className="w-full space-y-5 p-4 sm:p-6">
      {searchHits.length > 0 && (
        <div className={`${card} p-3`} role="listbox" aria-label="Search results">
          {searchHits.map((r) => (
            <button
              key={`${r.district}-${r.state}`}
              type="button"
              className="flex w-full items-center justify-between rounded-2xl px-3 py-2 text-left text-sm hover:bg-neutral-100"
              onClick={() => setSelected({ district: r.district, state: r.state })}
            >
              <span>
                <b>{r.district}</b>, {r.state}
              </span>
              <span style={{ color: RISK_META[r.level].colour }}>{RISK_META[r.level].text}</span>
            </button>
          ))}
        </div>
      )}

      {/* Hero + Together card */}
      <div className="grid items-stretch gap-5 lg:grid-cols-3">
        <section className="relative lg:col-span-2">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-black">
            India Epidemic Monitor
          </p>
          <h1 className="mt-2 text-4xl font-bold leading-[1.08] text-slate-900 sm:text-[42px]">
            Track. Analyze. <span className="text-black">Stay Ahead.</span>
          </h1>
          <img
            src="/vaccine-vial.webp"
            alt="Gloved hand holding a vaccine vial"
            className="pointer-events-none absolute -top-2 right-0 hidden w-44 drop-shadow-xl xl:block"
          />
          <p className="mt-3 max-w-xl text-base text-slate-500">
            Monitoring of epidemics and health trends across India — IDSP district data
            2009–2022, latest week {weekLabel}.
          </p>

          <div className="mt-6 grid grid-cols-2 gap-4 xl:grid-cols-4">
            {[
              { label: 'States & UTs', value: '36', sub: 'All India coverage' },
              { label: 'Districts Monitored', value: '786', sub: 'LGD district shapes' },
              {
                label: 'Active Alerts',
                value: alertCount === null ? '—' : String(alertCount),
                sub: 'From the alert feed',
              },
              {
                label: 'Data Coverage',
                value: coverage === null ? '—' : `${coverage}%`,
                sub: 'Districts with risk data',
              },
            ].map((s) => (
              <div key={s.label} className={`${card} p-4`}>
                <p className="text-[30px] font-bold leading-none text-slate-900">{s.value}</p>
                <p className="mt-2 text-sm font-medium text-slate-700">{s.label}</p>
                <p className="text-[13px] text-slate-500">{s.sub}</p>
              </div>
            ))}
          </div>
        </section>

        <section className={`${card} relative overflow-hidden p-5`}>
          <div className="relative z-10 max-w-[62%]">
            <h2 className="text-xl font-bold leading-snug text-slate-900">
              Together for a Healthier India
            </h2>
            <p className="mt-2 text-sm text-slate-500">
              Early signals, district by district — so response starts before outbreaks grow.
            </p>
            <button
              type="button"
              onClick={goAbout}
              className="glass-btn glass-btn-primary mt-4 px-4 py-1.5 text-[13px] font-medium"
            >
              Learn More
            </button>
          </div>
          <img
            src="/coronavirus-particle.webp"
            alt="Photorealistic coronavirus particle"
            className="pointer-events-none absolute -bottom-6 -right-6 w-44 opacity-95 drop-shadow-xl"
          />
        </section>
      </div>

      {/* Map + Recent Alerts */}
      <div className="grid items-stretch gap-5 lg:grid-cols-3">
        <section className={`${card} overflow-hidden lg:col-span-2`}>
          <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-4">
            <h2 className="text-lg font-bold text-slate-900">India Outbreak Map</h2>
            <div className="flex flex-wrap gap-3 text-[13px] text-slate-500">
              {(['high', 'watch', 'low', 'no-data'] as RiskLevel[]).map((l) => (
                <span key={l} className="flex items-center gap-1.5">
                  <span
                    className="inline-block h-2.5 w-2.5 rounded-full"
                    style={{ background: RISK_META[l].colour }}
                  />
                  {RISK_META[l].text}
                </span>
              ))}
            </div>
          </div>
          <div className="h-[520px] p-3">
            <div className="h-full overflow-hidden rounded-2xl">
              <RiskMap
                risks={risks}
                riskAvailable={riskOk}
                selected={null}
                onSelect={(district, state) => setSelected({ district, state })}
                onMapError={() => setRiskOk(false)}
                focusRequest={null}
                disease="Dengue"
                weekLabel={`Week of ${weekLabel}`}
              />
            </div>
          </div>
        </section>

        <section className={`${card} p-5`}>
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold text-slate-900">Recent Alerts</h2>
            <button type="button" onClick={goAlerts} className="text-[13px] font-medium text-black">
              View All
            </button>
          </div>
          <p className="mt-1 text-[13px] text-slate-500">Nipah / AES clusters flagged for investigation</p>
          <ul className="mt-4 space-y-3">
            {clusters.slice(0, 5).map((c) => (
              <li key={`${c.district}-${c.week}`} className="rounded-2xl bg-slate-50 px-4 py-3">
                <p className="text-[15px] font-semibold text-slate-800">
                  {c.district}, {c.state}
                </p>
                <p className="text-[13px] text-slate-500">
                  {c.cases} cases ·{' '}
                  {new Date(`${c.week}T00:00:00`).toLocaleDateString('en-GB', {
                    day: 'numeric',
                    month: 'short',
                    year: 'numeric',
                  })}{' '}
                  · baseline {c.baseline_8w}
                </p>
              </li>
            ))}
            {clusters.length === 0 && (
              <li className="text-sm text-slate-500">Cluster feed not available right now.</li>
            )}
          </ul>
        </section>
      </div>

      {/* Trends + Overview + Insights */}
      <div className="grid items-stretch gap-5 lg:grid-cols-3">
        <section className={`${card} flex h-full flex-col p-5`}>
          <h2 className="text-lg font-bold text-slate-900">Epidemic Trends</h2>
          <p className="text-[13px] text-slate-500">Maharashtra · Dengue · last 52 weeks of data</p>
          {trendPath ? (
            <svg viewBox="0 0 560 170" className="mt-3 w-full" role="img" aria-label="Dengue trend line chart">
              <path d={trendPath} fill="none" stroke="#111827" strokeWidth="2.5" />
            </svg>
          ) : (
            <p className="mt-4 text-sm text-slate-500">Trend not available right now.</p>
          )}
          <p className="text-[13px] text-slate-500">
            {trend.length > 0
              ? `${trend[0].date} → ${trend[trend.length - 1].date}`
              : ''}
          </p>
        </section>

        <section className={`${card} flex h-full flex-col p-5`}>
          <h2 className="text-lg font-bold text-slate-900">State-wise Overview</h2>
          <p className="text-[13px] text-slate-500">District risk mix · week of {weekLabel}</p>
          <div className="mt-3 flex flex-1 items-center gap-5">
            <svg viewBox="0 0 120 120" className="h-32 w-32 shrink-0" role="img" aria-label="Risk mix donut chart">
              {donut.map((s) => {
                const r = 48
                const c = 2 * Math.PI * r
                return (
                  <circle
                    key={s.level}
                    cx="60"
                    cy="60"
                    r={r}
                    fill="none"
                    stroke={RISK_META[s.level].colour}
                    strokeWidth="16"
                    strokeDasharray={`${Math.max(0, s.frac * c - 2)} ${c}`}
                    strokeDashoffset={-s.start * c}
                    transform="rotate(-90 60 60)"
                  />
                )
              })}
              <text x="60" y="57" textAnchor="middle" fontSize="17" fontWeight="700" fill="#0f172a">
                786
              </text>
              <text x="60" y="73" textAnchor="middle" fontSize="9" fill="#64748b">
                districts
              </text>
            </svg>
            <ul className="space-y-2 text-sm text-slate-600">
              {donut.map((s) => (
                <li key={s.level} className="flex items-center gap-2">
                  <span
                    className="inline-block h-2.5 w-2.5 rounded-full"
                    style={{ background: RISK_META[s.level].colour }}
                  />
                  {RISK_META[s.level].text}: {counts[s.level]} (
                  {Math.round(s.frac * 1000) / 10}%)
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className={`${card} flex h-full flex-col p-5`}>
          <h2 className="text-lg font-bold text-slate-900">Insights</h2>
          <p className="mt-3 flex-1 text-[15px] leading-relaxed text-slate-600">
            {risks.length
              ? `${counts.high} district${counts.high === 1 ? '' : 's'} at High risk and ${counts.watch} on Watch for Dengue in the week of ${weekLabel}${
                  topHigh.length
                    ? ` — highest attention: ${topHigh.slice(0, 3).map((r) => `${r.district} (${r.state})`).join(', ')}.`
                    : '.'
                } ${counts['no-data']} districts have no data — grey means no data, never safe.`
              : 'Risk data not available right now.'}
          </p>
          <button
            type="button"
            onClick={goAlerts}
            className="glass-btn glass-btn-primary mt-4 px-4 py-1.5 text-[13px] font-medium"
          >
            View Detailed Report
          </button>
        </section>
      </div>

    </div>
  )
}
