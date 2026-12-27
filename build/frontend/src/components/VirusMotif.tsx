// VirusMotif — an ORIGINAL spiked-sphere illustration drawn as inline
// SVG for this project (no image copied from anywhere, no licence
// needed). Orange spikes in the project's risk palette; the body is a
// radial orange gradient. Used as the visual accent on hero cards.
import { useId } from 'react'

export default function VirusMotif({
  size = 120,
  className = '',
}: {
  size?: number
  className?: string
}) {
  const gradId = useId()
  // 18 spikes, evenly spaced; deterministic, no randomness.
  const spikes = Array.from({ length: 18 }, (_, i) => (i * 360) / 18)
  const pt = (angleDeg: number, r: number): [number, number] => {
    const rad = (angleDeg * Math.PI) / 180
    return [60 + Math.cos(rad) * r, 60 + Math.sin(rad) * r]
  }
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 120 120"
      aria-hidden="true"
      className={className}
      role="presentation"
    >
      <defs>
        <radialGradient id={gradId} cx="35%" cy="30%" r="80%">
          <stop offset="0%" stopColor="#fdba74" />
          <stop offset="55%" stopColor="#f97316" />
          <stop offset="100%" stopColor="#c2410c" />
        </radialGradient>
      </defs>
      {spikes.map((a) => {
        const [x1, y1] = pt(a, 30)
        const [x2, y2] = pt(a, 50)
        return (
          <g key={a}>
            <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#d97706" strokeWidth="3" strokeLinecap="round" />
            <circle cx={x2} cy={y2} r="4.5" fill="#f59e0b" />
          </g>
        )
      })}
      <circle cx="60" cy="60" r="34" fill={`url(#${gradId})`} />
      <circle cx="48" cy="46" r="6" fill="#ffffff" opacity="0.25" />
      <circle cx="72" cy="70" r="3.5" fill="#9a3412" opacity="0.45" />
      <circle cx="52" cy="72" r="2.5" fill="#9a3412" opacity="0.4" />
      <circle cx="74" cy="48" r="2.5" fill="#9a3412" opacity="0.35" />
    </svg>
  )
}
