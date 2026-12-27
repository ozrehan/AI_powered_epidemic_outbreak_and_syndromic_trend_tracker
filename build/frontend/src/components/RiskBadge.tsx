// RiskBadge — the real shadcn Badge, tinted by risk level. Colour is
// always paired with a label; grey is no data, never "safe".
import { Badge } from './ui/badge'
import { RISK_META, type RiskLevel } from '../api'

export default function RiskBadge({ level }: { level: RiskLevel }) {
  const tones: Record<RiskLevel, string> = {
    high: 'border-red-200 bg-danger-soft text-danger dark:border-red-900',
    watch: 'border-amber-200 bg-warn-soft text-warn dark:border-amber-900',
    low: 'border-green-200 bg-ok-soft text-ok dark:border-green-900',
    'no-data': 'border-line bg-surface-muted text-muted-foreground',
  }
  return <Badge className={tones[level]}>{RISK_META[level].text}</Badge>
}
