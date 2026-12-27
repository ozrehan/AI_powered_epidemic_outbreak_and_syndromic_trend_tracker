// Minimal SVG line chart — no chart library needed for a 12-week trend.
import type { TrendWeek } from '../api'

export default function TrendSpark({ weeks, height = 96 }: { weeks: TrendWeek[]; height?: number }) {
  const w = 320
  const h = height
  const pad = 6
  if (weeks.length < 2) {
    return (
      <p className="text-xs text-muted-foreground">
        {weeks.length === 1 ? 'Only one week of data — no trend line to draw.' : 'No weekly data.'}
      </p>
    )
  }
  const max = Math.max(...weeks.map((x) => x.cases), 1)
  const pts = weeks.map((x, i) => {
    const px = pad + (i * (w - pad * 2)) / (weeks.length - 1)
    const py = h - pad - (x.cases / max) * (h - pad * 2)
    return `${px},${py}`
  })
  const last = weeks[weeks.length - 1]
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="w-full"
      role="img"
      aria-label={`Weekly cases trend, latest week ${last.date}: ${last.cases} cases`}
    >
      <polyline
        points={pts.join(' ')}
        fill="none"
        stroke="#1d6fb8"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      {weeks.map((x, i) => {
        const px = pad + (i * (w - pad * 2)) / (weeks.length - 1)
        const py = h - pad - (x.cases / max) * (h - pad * 2)
        return <circle key={x.date} cx={px} cy={py} r="2.5" fill="#1d6fb8" />
      })}
      <text x={pad} y={h - 1} fontSize="9" fill="#64748b">
        {weeks[0].date}
      </text>
      <text x={w - pad} y={h - 1} fontSize="9" fill="#64748b" textAnchor="end">
        {last.date}
      </text>
    </svg>
  )
}
