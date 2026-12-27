// Alerts — filter, acknowledge, investigate, close, false alarm.
// Acknowledge / close / investigate / false-alarm are saved on the
// SERVER (POST /alerts/v2/{id}/...); the server status is the source
// of truth. Only if the server call fails does the action fall back
// to this device, and the screen says so.
import { useEffect, useMemo, useState } from 'react'
import { toast } from 'sonner'
import { api, apiV2, DISEASES, fmtDate, type AlertItem, type AlertV2 } from '../api'
import HeroCard from '../components/HeroCard'
import RiskBadge from '../components/RiskBadge'
import { Alert, AlertDescription } from '../components/ui/alert'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '../components/ui/alert-dialog'
import { Badge } from '../components/ui/badge'
import { Button } from '../components/ui/button'
import { Card, CardContent } from '../components/ui/card'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select'
import { Skeleton } from '../components/ui/skeleton'
import { Textarea } from '../components/ui/textarea'

type RowStatus = 'active' | 'acknowledged' | 'closed'

type Row = {
  key: string
  id: number | string
  level: string
  district: string | null
  state: string
  disease: string
  date: string
  cases: number
  threshold: number
  message: string
  delivery: string | null
  status: RowStatus
  beds?: {
    hospital: string
    free_beds: number
    total_beds: number
    free_pct: number | null
  } | null
}

const ACK_KEY = 'tracker_alert_local_status'

function loadLocal(): Record<string, RowStatus> {
  try {
    return JSON.parse(localStorage.getItem(ACK_KEY) ?? '{}') as Record<string, RowStatus>
  } catch {
    return {}
  }
}

function toRow(a: AlertV2): Row {
  return {
    key: String(a.id),
    id: a.id,
    level: a.level,
    district: a.district ?? null,
    state: a.state,
    disease: a.disease,
    date: a.alert_date,
    cases: a.cases,
    threshold: a.threshold,
    message: a.message,
    delivery: a.delivery ? deliveryText(a.delivery) : null,
    status: a.status ?? 'active',
    beds: a.beds ?? null,
  }
}

export default function Alerts() {
  const [rows, setRows] = useState<Row[]>([])
  const [state, setState] = useState<'loading' | 'ok' | 'unavailable'>('loading')
  const [note, setNote] = useState('')
  const [disease, setDisease] = useState('Dengue')
  const [levelFilter, setLevelFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [local, setLocal] = useState<Record<string, RowStatus>>(loadLocal)
  const [localFallback, setLocalFallback] = useState(false)
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [closeTarget, setCloseTarget] = useState<Row | null>(null)
  const [settings, setSettings] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('tracker_alert_settings') ?? '{}') as {
        recipients?: string
        thresholdMultiplier?: string
      }
    } catch {
      return {}
    }
  })
  const [settingsSaved, setSettingsSaved] = useState(false)

  useEffect(() => {
    setState('loading')
    apiV2
      .alertsV2(undefined, disease)
      .then((list: AlertV2[]) => {
        setRows(list.map(toRow))
        setState('ok')
        setNote('Source: GET /alerts/v2')
      })
      .catch(() =>
        api
          .alerts(undefined, disease)
          .then((list: AlertItem[]) => {
            setRows(
              list.map((a) => ({
                key: String(a.id),
                id: a.id,
                level: a.forecast_cases > a.threshold ? 'high' : 'watch',
                district: a.district ?? null,
                state: a.state,
                disease: a.disease,
                date: a.alert_date,
                cases: a.forecast_cases,
                threshold: a.threshold,
                message: a.message,
                delivery: null,
                status: 'active' as RowStatus,
              })),
            )
            setState('ok')
            setNote('Source: GET /alerts (v2 feed not live yet — delivery status unavailable)')
          })
          .catch((e: Error) => {
            setState('unavailable')
            setNote(e.message)
          }),
      )
  }, [disease])

  const statusOf = (r: Row): RowStatus => local[r.key] ?? r.status

  const saveLocal = (key: string, s: RowStatus) => {
    const next = { ...local, [key]: s }
    setLocal(next)
    try {
      localStorage.setItem(ACK_KEY, JSON.stringify(next))
    } catch {
      // ignore
    }
    setLocalFallback(true)
  }

  /** Run a server action; fall back to this device only on failure. */
  const runAction = async (
    row: Row,
    action: 'acknowledge' | 'investigate' | 'close' | 'false-alarm',
    verb: string,
  ) => {
    setBusyKey(row.key)
    try {
      const call =
        action === 'acknowledge'
          ? apiV2.acknowledgeAlert
          : action === 'investigate'
            ? apiV2.investigateAlert
            : action === 'close'
              ? apiV2.closeAlert
              : apiV2.falseAlarmAlert
      const updated = await call(row.id)
      setRows((rs) => rs.map((r) => (r.key === row.key ? toRow(updated) : r)))
      setLocal((prev) => {
        const next = { ...prev }
        delete next[row.key]
        return next
      })
      toast.success(`Alert ${verb} on the server.`)
    } catch (e) {
      // Server did not confirm — keep the action on this device only,
      // and say so.
      const fallback: RowStatus = action === 'acknowledge' ? 'acknowledged' : 'closed'
      saveLocal(row.key, fallback)
      toast.error(
        `Server did not confirm — saved on this device only. ${e instanceof Error ? e.message : ''}`,
      )
    } finally {
      setBusyKey(null)
    }
  }

  const filtered = useMemo(
    () =>
      rows.filter(
        (r) =>
          (levelFilter === 'all' || r.level === levelFilter) &&
          (statusFilter === 'all' || statusOf(r) === statusFilter),
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, levelFilter, statusFilter, local],
  )

  const saveSettings = () => {
    try {
      localStorage.setItem('tracker_alert_settings', JSON.stringify(settings))
      setSettingsSaved(true)
    } catch {
      setSettingsSaved(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-5xl space-y-5 p-4 sm:p-6">
      <HeroCard
        eyebrow="Alerts & actions"
        pill={disease}
        title="Alerts"
        text="Acknowledge, investigate or close alerts. Actions are saved on the server — the status shown is the server's."
      />

      {localFallback && (
        <Alert>
          <AlertDescription>
            One or more actions could not reach the server and are saved on this device only.
            They will not show on another device.
          </AlertDescription>
        </Alert>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Select value={disease} onValueChange={setDisease}>
          <SelectTrigger className="w-40" aria-label="Disease">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="Beds">Beds</SelectItem>
            {DISEASES.map((d) => (
              <SelectItem key={d} value={d}>
                {d}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={levelFilter} onValueChange={setLevelFilter}>
          <SelectTrigger className="w-32" aria-label="Filter by level">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All levels</SelectItem>
            <SelectItem value="high">High</SelectItem>
            <SelectItem value="watch">Watch</SelectItem>
            <SelectItem value="low">Low</SelectItem>
          </SelectContent>
        </Select>
        <Select value={statusFilter} onValueChange={setStatusFilter}>
          <SelectTrigger className="w-36" aria-label="Filter by status">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="active">Active</SelectItem>
            <SelectItem value="acknowledged">Acknowledged</SelectItem>
            <SelectItem value="closed">Closed</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {state === 'loading' && (
        <div className="space-y-2">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      )}
      {state === 'unavailable' && (
        <Alert variant="destructive">
          <AlertDescription>Alerts not available: {note}</AlertDescription>
        </Alert>
      )}
      {state === 'ok' && filtered.length === 0 && (
        <p className="text-sm text-muted-foreground">No alerts match these filters.</p>
      )}
      <div className="space-y-2">
        {filtered.map((r) => {
          const st = statusOf(r)
          const statusMeta = {
            active: { label: 'Active' },
            acknowledged: { label: 'Acknowledged' },
            closed: { label: 'Closed' },
          } as const
          const busy = busyKey === r.key
          return (
            <Card key={r.key}>
              <CardContent className="p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <RiskBadge level={r.level === 'high' ? 'high' : r.level === 'watch' ? 'watch' : 'low'} />
                  <Badge variant={st === 'active' ? 'secondary' : 'outline'}>{statusMeta[st].label}</Badge>
                  <span className="ml-auto text-xs text-muted-foreground">{fmtDate(r.date)}</span>
                </div>
                <p className="mt-1 text-sm font-medium text-ink">
                  {r.district ? `${r.district}, ` : ''}
                  {r.state} — {r.disease}
                </p>
                <p className="text-sm text-ink-soft">{r.message}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {r.beds ? (
                    <>
                      {r.beds.hospital} — {r.beds.free_beds} free of {r.beds.total_beds} beds
                      {r.beds.free_pct !== null ? ` (${r.beds.free_pct}%)` : ''}
                    </>
                  ) : (
                    <>
                      {r.cases} cases vs threshold {r.threshold}
                    </>
                  )}
                  {r.delivery ? ` · Delivery: ${r.delivery}` : ' · Delivery status not reported'}
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {st === 'active' && (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={busy}
                      onClick={() => void runAction(r, 'acknowledge', 'acknowledged')}
                    >
                      Acknowledge
                    </Button>
                  )}
                  {st !== 'closed' && (
                    <>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={busy}
                        onClick={() => void runAction(r, 'investigate', 'marked as investigating')}
                      >
                        Investigate
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={busy}
                        onClick={() => void runAction(r, 'false-alarm', 'marked as a false alarm')}
                      >
                        False alarm
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={busy}
                        onClick={() => setCloseTarget(r)}
                      >
                        Close
                      </Button>
                    </>
                  )}
                </div>
              </CardContent>
            </Card>
          )
        })}
      </div>
      {state === 'ok' && <p className="text-xs text-muted-foreground">{note}</p>}

      {/* Admin-only settings, kept on this device for now */}
      <Card>
        <CardContent className="space-y-3 p-4">
          <h2 className="text-sm font-semibold text-ink">Alert settings (admin)</h2>
          <p className="text-xs text-muted-foreground">
            Device draft — no server settings endpoint exists yet, so these are saved on this
            device only.
          </p>
          <div className="space-y-1.5">
            <Label htmlFor="alert-recipients">Recipients (email or phone, one per line)</Label>
            <Textarea
              id="alert-recipients"
              rows={3}
              value={settings.recipients ?? ''}
              onChange={(e) => setSettings({ ...settings, recipients: e.target.value })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="alert-threshold">Alert threshold — multiple of the prior 4-week average</Label>
            <Input
              id="alert-threshold"
              type="number"
              min={1}
              step={0.5}
              value={settings.thresholdMultiplier ?? '2'}
              onChange={(e) => setSettings({ ...settings, thresholdMultiplier: e.target.value })}
              className="w-32"
            />
          </div>
          <div>
            <Button variant="outline" onClick={saveSettings}>
              Save settings on this device
            </Button>
            {settingsSaved && <p className="mt-1 text-xs text-ok">Saved on this device.</p>}
          </div>
        </CardContent>
      </Card>

      <AlertDialog open={closeTarget !== null} onOpenChange={(o) => !o && setCloseTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Close this alert?</AlertDialogTitle>
            <AlertDialogDescription>
              {closeTarget
                ? `${closeTarget.district ? `${closeTarget.district}, ` : ''}${closeTarget.state} — ${closeTarget.disease}, ${fmtDate(closeTarget.date)}. Closing marks it resolved on the server.`
                : ''}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (closeTarget) void runAction(closeTarget, 'close', 'closed')
                setCloseTarget(null)
              }}
            >
              Close alert
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

function deliveryText(d: NonNullable<AlertV2['delivery']>): string {
  const parts: string[] = []
  if (d.channels.email.status !== 'not_configured') parts.push(`email ${d.channels.email.status}`)
  if (d.channels.sms.status !== 'not_configured') parts.push(`SMS ${d.channels.sms.status}`)
  parts.push(`dashboard ${d.channels.dashboard.status}`)
  return parts.join(', ') || 'not reported'
}
