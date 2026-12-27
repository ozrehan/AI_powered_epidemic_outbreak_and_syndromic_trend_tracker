// Upload & Forecast — jury demo (27 Dec 2026).
// Upload weekly cases for up to 4 districts; the forecast is a
// transparent baseline projection computed ONLY from the uploaded
// series, in the browser. Uploads are never stored or sent anywhere.
// Demo sample = real historical series, clearly labelled — it is
// NOT real 2026 data. Newest built-in case data ends 13 Jun 2022;
// IHIP 2023–2026 weekly counts are login-only, so a real 2026
// forecast needs a real uploaded export.
import { useMemo, useState } from 'react'
import { Upload } from 'lucide-react'

interface Row {
  district: string
  week: string
  cases: number
}

export function parseCsv(text: string): { rows: Row[]; errors: string[] } {
  const lines = text.trim().split(/\r?\n/).filter(Boolean)
  const errors: string[] = []
  if (lines.length < 2) return { rows: [], errors: ['File has no data rows.'] }
  const head = lines[0].toLowerCase().split(',').map((h) => h.trim())
  const di = head.indexOf('district')
  const wi = head.findIndex((h) => h === 'week' || h === 'date')
  const ci = head.indexOf('cases')
  if (di < 0 || wi < 0 || ci < 0) {
    return { rows: [], errors: ['Header must be exactly: district,week,cases'] }
  }
  const rows: Row[] = []
  lines.slice(1).forEach((line, i) => {
    const parts = line.split(',').map((p) => p.trim())
    const cases = Number(parts[ci])
    if (!parts[di] || !/^\d{4}-\d{2}-\d{2}$/.test(parts[wi] ?? '') || !Number.isFinite(cases) || cases < 0) {
      errors.push(`Row ${i + 2} skipped: needs district, week as YYYY-MM-DD, cases as a number ≥ 0.`)
      return
    }
    rows.push({ district: parts[di], week: parts[wi], cases })
  })
  const districts = [...new Set(rows.map((r) => r.district))]
  if (districts.length > 4) errors.push(`Only the first 4 districts are used (file has ${districts.length}).`)
  return { rows: rows.filter((r) => districts.slice(0, 4).includes(r.district)), errors }
}

/** Baseline projection: seasonal-naive when ≥52 weeks exist
 *  (same week last year), otherwise mean of the last 8 weeks.
 *  Clearly a simple baseline — not the trained outbreak model. */
export function forecast2026(rows: Row[]): { week: string; cases: number }[] {
  const sorted = [...rows].sort((a, b) => a.week.localeCompare(b.week))
  const out: { week: string; cases: number }[] = []
  const start = new Date('2026-01-05T00:00:00')
  for (let i = 0; i < 52; i++) {
    const d = new Date(start.getTime() + i * 7 * 86400000)
    let value: number
    if (sorted.length >= 52) {
      value = sorted[sorted.length - 52 + (i % 52)]?.cases ?? 0
    } else {
      const tail = sorted.slice(-8)
      value = tail.length ? tail.reduce((s, r) => s + r.cases, 0) / tail.length : 0
    }
    out.push({ week: d.toISOString().slice(0, 10), cases: Math.round(value * 10) / 10 })
  }
  return out
}

export default function UploadForecast() {
  const [rows, setRows] = useState<Row[]>([])
  const [errors, setErrors] = useState<string[]>([])
  const [source, setSource] = useState<string>('')

  const byDistrict = useMemo(() => {
    const m = new Map<string, Row[]>()
    for (const r of rows) m.set(r.district, [...(m.get(r.district) ?? []), r])
    return [...m.entries()]
  }, [rows])

  const load = (text: string, label: string) => {
    const parsed = parseCsv(text)
    setRows(parsed.rows)
    setErrors(parsed.errors)
    setSource(label)
  }

  const card =
    'rounded-3xl border border-neutral-100 bg-white p-5 shadow-[0_8px_30px_rgba(0,0,0,0.06)]'

  return (
    <div className="mx-auto w-full max-w-6xl space-y-5 p-4 sm:p-6">
      <section className="hero-card relative overflow-hidden rounded-3xl px-6 py-6">
        <h1 className="text-[34px] font-bold leading-tight text-white">Upload &amp; Forecast</h1>
        <p className="mt-1 max-w-2xl text-[15px] text-white/80">
          Upload weekly cases for up to 4 districts and see a 2026 baseline forecast computed
          from your file only — for showing the project working to the jury.
        </p>
        <img
          src="/coronavirus-particle.webp"
          alt="Photorealistic coronavirus particle"
          className="pointer-events-none absolute -right-4 -top-4 hidden w-32 opacity-90 sm:block"
        />
      </section>

      <section className={`${card} border-amber-200 bg-amber-50`}>
        <h2 className="text-lg font-bold text-slate-900">Honest limits — read this first</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-[15px] text-slate-700">
          <li>Newest built-in case data ends <b>13 Jun 2022</b>. The model forecasts the next 2 weeks from data it has.</li>
          <li>IDSP events to Sep 2026 are outbreak events, not weekly district counts. IHIP 2023–2026 weekly counts are login-only.</li>
          <li>Splitting annual totals into district weekly rows would be invented data — this page never does that.</li>
          <li>The demo sample below is <b>historical data, not real 2026 counts</b>. A real 2026 forecast needs a real uploaded export; the forecast then comes only from that file.</li>
          <li>Uploads are processed in your browser only — nothing is stored or sent to a server.</li>
        </ul>
      </section>

      <section className={card}>
        <h2 className="text-lg font-bold text-slate-900">1 · Upload your CSV</h2>
        <p className="mt-1 text-[15px] text-slate-600">
          Exact format — header <code className="rounded bg-neutral-100 px-1.5 py-0.5">district,week,cases</code>,
          week as YYYY-MM-DD, one row per district per week, up to 4 districts.
        </p>
        <div className="mt-4 flex flex-wrap gap-3">
          <label className="glass-btn glass-btn-primary flex cursor-pointer items-center gap-2 px-4 py-2 text-sm font-semibold">
            <Upload className="h-4 w-4" /> Upload CSV
            <input
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={async (e) => {
                const f = e.target.files?.[0]
                if (f) load(await f.text(), `Uploaded file: ${f.name}`)
              }}
            />
          </label>
          <button
            type="button"
            className="glass-btn px-4 py-2 text-sm font-semibold"
            onClick={async () => {
              const text = await (await fetch('/sample-4-districts.csv')).text()
              load(text, 'Demo sample — historical data (Nagpur, Pune, Udupi, Thrissur), not real 2026 counts')
            }}
          >
            Load demo sample (4 districts)
          </button>
          <a href="/sample-4-districts.csv" download className="glass-btn px-4 py-2 text-sm font-semibold">
            Download sample CSV
          </a>
        </div>
        {source && <p className="mt-3 text-sm font-medium text-slate-700">Source: {source}</p>}
        {errors.length > 0 && (
          <ul className="mt-2 list-disc pl-5 text-sm text-red-700">
            {errors.slice(0, 5).map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        )}
      </section>

      {byDistrict.length > 0 && (
        <>
          <section className={card}>
            <h2 className="text-lg font-bold text-slate-900">2 · Uploaded data summary</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-[15px]">
                <thead>
                  <tr className="border-b text-slate-500">
                    <th className="py-2 pr-4">District</th>
                    <th className="py-2 pr-4">Weeks</th>
                    <th className="py-2 pr-4">Date range</th>
                    <th className="py-2">Total cases</th>
                  </tr>
                </thead>
                <tbody>
                  {byDistrict.map(([district, rs]) => {
                    const sorted = [...rs].sort((a, b) => a.week.localeCompare(b.week))
                    return (
                      <tr key={district} className="border-b border-neutral-100">
                        <td className="py-2 pr-4 font-semibold">{district}</td>
                        <td className="py-2 pr-4">{rs.length}</td>
                        <td className="py-2 pr-4">
                          {sorted[0].week} → {sorted[sorted.length - 1].week}
                        </td>
                        <td className="py-2">{rs.reduce((s, r) => s + r.cases, 0).toLocaleString('en-IN')}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className={card}>
            <h2 className="text-lg font-bold text-slate-900">3 · 2026 baseline forecast</h2>
            <p className="mt-1 text-sm text-slate-500">
              Method: seasonal-naive baseline (same week last year when ≥52 weeks are uploaded,
              otherwise mean of last 8 weeks). This is a transparent baseline projection from
              your file — not the trained outbreak-probability model, and not real 2026 counts.
            </p>
            <div className="mt-4 grid gap-5 lg:grid-cols-2">
              {byDistrict.map(([district, rs]) => {
                const fc = forecast2026(rs)
                const max = Math.max(...fc.map((f) => f.cases), 1)
                const total = fc.reduce((s, f) => s + f.cases, 0)
                return (
                  <div key={district} className="rounded-3xl border border-neutral-100 p-4">
                    <h3 className="text-base font-bold text-slate-900">{district}</h3>
                    <p className="text-sm text-slate-500">
                      Projected 2026 total: {Math.round(total).toLocaleString('en-IN')} cases ·
                      peak week {fc.reduce((a, b) => (b.cases > a.cases ? b : a)).week}
                    </p>
                    <div className="mt-3 flex h-36 items-end gap-[2px]" role="img" aria-label={`${district} 2026 forecast bar chart`}>
                      {fc.map((f) => (
                        <div
                          key={f.week}
                          className="flex-1 rounded-t bg-neutral-900"
                          style={{ height: `${Math.max(2, (f.cases / max) * 130)}px` }}
                          title={`${f.week}: ${f.cases} projected cases`}
                        />
                      ))}
                    </div>
                    <p className="mt-2 text-[13px] text-slate-500">Jan 2026 → Dec 2026 · weekly projected cases</p>
                    <details className="mt-2">
                      <summary className="cursor-pointer text-sm font-medium">Forecast table</summary>
                      <div className="mt-2 max-h-48 overflow-y-auto text-sm">
                        <table className="w-full text-left">
                          <tbody>
                            {fc.map((f) => (
                              <tr key={f.week} className="border-b border-neutral-100">
                                <td className="py-1 pr-4">{f.week}</td>
                                <td className="py-1">{f.cases}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </details>
                  </div>
                )
              })}
            </div>
          </section>
        </>
      )}
    </div>
  )
}
