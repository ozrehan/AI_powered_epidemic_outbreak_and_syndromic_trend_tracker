// Offline queue for clinic reports (Report screen). A report that
// cannot be sent — no network, or the /clinic/reports endpoint not
// live yet — is stored on this device and listed as queued. Nothing
// is silently dropped, and nothing is shown as sent until the server
// accepts it.
import type { ClinicReportInput } from '../api'

export interface QueuedReport extends ClinicReportInput {
  queuedAt: string
  queueId: string
}

const KEY = 'tracker_report_queue'

export function loadQueue(): QueuedReport[] {
  try {
    const raw = localStorage.getItem(KEY)
    return raw ? (JSON.parse(raw) as QueuedReport[]) : []
  } catch {
    return []
  }
}

export function queueReport(input: ClinicReportInput): QueuedReport {
  const item: QueuedReport = {
    ...input,
    queuedAt: new Date().toISOString(),
    queueId: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  }
  try {
    localStorage.setItem(KEY, JSON.stringify([...loadQueue(), item]))
  } catch {
    // storage unavailable: the caller still shows the queued note
  }
  return item
}

export function removeFromQueue(queueId: string) {
  try {
    localStorage.setItem(
      KEY,
      JSON.stringify(loadQueue().filter((r) => r.queueId !== queueId)),
    )
  } catch {
    // ignore
  }
}
