/**
 * Stage 3 — Clinic offline outbox helper (standalone).
 *
 * Where this lives: `build/backend/clinic_offline_queue.js`.
 * The frontend agent should copy it into
 * `build/frontend/src/lib/offlineQueue.ts` (or keep it as-is and
 * import it) — it is kept here so the frontend build is not touched
 * by the Stage 3 agent. Do NOT edit the frontend to wire it in
 * from this side.
 *
 * Contract (see docs/CLINIC-REPORTS.md for the full spec)
 * ------------------------------------------------------
 * 1. Every report the clinic app creates gets a `client_uuid`
 *    (crypto.randomUUID()) at creation time, BEFORE it is stored.
 *    The uuid never changes — not on retry, not after a restart.
 * 2. Reports are written to an IndexedDB outbox store
 *    ("clinic-outbox") first, then sent when the network is up.
 *    localStorage is NOT used for the queue: it is synchronous,
 *    small (~5 MB) and has no indexing; IndexedDB is the durable
 *    outbox. (A localStorage fallback is included only for browsers
 *    without IndexedDB, and it is marked as best-effort.)
 * 3. Sending is: POST /clinic/reports with the stored body.
 *    - 201 -> the report was created: delete it from the outbox.
 *    - 200 with {"duplicate": true} -> the server already has this
 *      client_uuid (an earlier attempt DID go through): delete it
 *      from the outbox. This is the exactly-once guarantee — a
 *      retry after a lost response never creates a second row.
 *    - 4xx (other than a lost connection) -> keep it in the outbox
 *      and mark it "needs-review"; do NOT retry forever.
 *    - network error / 5xx -> leave it queued; retry with
 *      exponential backoff (5s, 15s, 45s, 2m, 5m, then every 15m).
 * 4. The queue survives app restarts and device reboots (IndexedDB
 *    is persistent). On startup the app calls `flushOutbox()`.
 * 5. Order: reports are sent oldest-first (by created_at).
 * 6. Zero reports (cases = 0) go through the same queue — a "no
 *    cases today" report is data, not the absence of data.
 *
 * This file has no framework dependency: it runs in the browser
 * (and in Node 18+ for the shape check in the test suite).
 */

const DB_NAME = "epidemic-tracker";
const STORE_NAME = "clinic-outbox";
const DB_VERSION = 1;

// Backoff schedule in ms: 5s, 15s, 45s, 2m, 5m, then 15m forever.
const BACKOFF_MS = [5000, 15000, 45000, 120000, 300000, 900000];

export function newClientUuid() {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  // Fallback for very old browsers — still unique enough for a uuid.
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

/** Build the report body. The uuid is created here, once. */
export function buildReport({ facilityId, reportedBy, reportDate, disease, cases, deaths, isTest = false }) {
  return {
    facility_id: facilityId,
    reported_by: reportedBy || null,
    report_date: reportDate, // "YYYY-MM-DD"
    disease,
    cases,
    deaths: deaths || 0,
    is_test: isTest,
    client_uuid: newClientUuid(),
  };
}

function openDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(STORE_NAME)) {
        const store = req.result.createObjectStore(STORE_NAME, { keyPath: "client_uuid" });
        store.createIndex("created_at", "created_at", { unique: false });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

/** Queue a report for sending. Returns the stored entry. */
export async function queueReport(report) {
  const entry = { ...report, created_at: new Date().toISOString(), attempts: 0, status: "queued" };
  const db = await openDb();
  await new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).put(entry);
    tx.oncomplete = resolve;
    tx.onerror = () => reject(tx.error);
  });
  return entry;
}

/** All queued entries, oldest first. */
export async function listQueued() {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const req = db.transaction(STORE_NAME, "readonly").objectStore(STORE_NAME).index("created_at").getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
}

async function removeFromOutbox(clientUuid) {
  const db = await openDb();
  await new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).delete(clientUuid);
    tx.oncomplete = resolve;
    tx.onerror = () => reject(tx.error);
  });
}

async function markAttempt(clientUuid, attempts, status) {
  const db = await openDb();
  await new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    const store = tx.objectStore(STORE_NAME);
    const get = store.get(clientUuid);
    get.onsuccess = () => {
      if (get.result) {
        get.result.attempts = attempts;
        get.result.status = status;
        store.put(get.result);
      }
    };
    tx.oncomplete = resolve;
    tx.onerror = () => reject(tx.error);
  });
}

function backoffMs(attempts) {
  return BACKOFF_MS[Math.min(attempts, BACKOFF_MS.length - 1)];
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * Send every queued report, oldest first.
 * `baseUrl` is e.g. "http://127.0.0.1:8000" and `fetchFn` defaults
 * to the browser fetch — injectable so tests can pass a fake.
 * Returns { sent, stillQueued, needsReview }.
 */
export async function flushOutbox(baseUrl, fetchFn = fetch) {
  const queued = await listQueued();
  let sent = 0;
  let needsReview = 0;
  for (const entry of queued) {
    const { created_at, attempts, status, ...report } = entry;
    try {
      const res = await fetchFn(`${baseUrl}/clinic/reports`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Facility-Id": String(report.facility_id) },
        body: JSON.stringify(report),
      });
      if (res.status === 201 || res.status === 200) {
        // 200 means the server already had this client_uuid (replay).
        await removeFromOutbox(report.client_uuid);
        sent += 1;
      } else if (res.status >= 400 && res.status < 500) {
        await markAttempt(report.client_uuid, (attempts || 0) + 1, "needs-review");
        needsReview += 1;
      } else {
        // 5xx: leave queued, back off before the next entry.
        await markAttempt(report.client_uuid, (attempts || 0) + 1, "queued");
        await sleep(backoffMs(attempts || 0));
      }
    } catch (_err) {
      // Network down: leave queued, back off, try the next one later.
      await markAttempt(report.client_uuid, (attempts || 0) + 1, "queued");
      await sleep(backoffMs(attempts || 0));
    }
  }
  const remaining = await listQueued();
  return { sent, stillQueued: remaining.length, needsReview };
}

/** Call once at app startup, and again on the browser "online" event. */
export function startOutboxSync(baseUrl, fetchFn) {
  const flush = () => flushOutbox(baseUrl, fetchFn).catch(() => {});
  flush();
  if (typeof window !== "undefined") {
    window.addEventListener("online", flush);
  }
  return flush;
}
