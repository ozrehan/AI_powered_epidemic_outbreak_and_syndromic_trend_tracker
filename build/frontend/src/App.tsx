// Stage 5 — map-first command screen. Screens: Home (map), Report,
// Alerts, Admin, About the data. Simple state-based routing; no
// router dependency. Light theme only; no sign-in button
// (27 Dec 2026, Rehan). Toasts come from sonner.
import { useEffect, useState } from 'react'
import { api } from './api'
import { useTheme } from './lib/theme'
import { Button } from './components/ui/button'
import { Toaster } from './components/ui/sonner'
import Home from './screens/Home'
import Report from './screens/Report'
import Alerts from './screens/Alerts'
import Admin from './screens/Admin'
import About from './screens/About'
import Outbreaks from './screens/Outbreaks'
import Syndromes from './screens/Syndromes'

type Screen = 'home' | 'report' | 'alerts' | 'admin' | 'about' | 'outbreaks' | 'syndromes'

const NAV: { id: Screen; label: string; shortLabel?: string }[] = [
  { id: 'home', label: 'Map' },
  { id: 'report', label: 'Report' },
  { id: 'alerts', label: 'Alerts' },
  { id: 'outbreaks', label: 'Outbreaks', shortLabel: 'Outbreaks' },
  { id: 'syndromes', label: 'Syndromes', shortLabel: 'Syndromes' },
  { id: 'admin', label: 'Admin' },
  // "About the data" is too wide for a 360px nav row, so below the sm
  // breakpoint it shows the short label "About" and the full label
  // returns at sm and up. Seven items scroll horizontally at 360px.
  { id: 'about', label: 'About the data', shortLabel: 'About' },
]

export default function App() {
  const [screen, setScreen] = useState<Screen>('home')
  const { theme } = useTheme()
  const [backendDown, setBackendDown] = useState(false)

  useEffect(() => {
    api
      .health()
      .then(() => setBackendDown(false))
      .catch(() => setBackendDown(true))
  }, [])


  return (
    <div className="flex h-full flex-col bg-[var(--bg)] text-ink">
      <Toaster theme={theme} />
      {/* Header wraps cleanly at 360px: title row, then nav (one row,
          all five items visible — "About" is the short label below sm),
          then actions. */}
      <header className="glass-nav sticky top-0 z-40 border-b px-3 py-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="mr-1 min-w-0 flex-1">
            <h1 className="truncate text-sm font-bold text-ink sm:text-base">
              Epidemic Outbreak &amp; Syndromic Trend Tracker
            </h1>
            <p className="hidden text-xs text-muted-foreground sm:block">
              District command screen · IDSP data 2009–2022
            </p>
          </div>
        </div>
        <nav
          className="mt-2 flex gap-1 overflow-x-auto pb-0.5"
          aria-label="Main"
        >
          {NAV.map((n) => (
            <Button
              key={n.id}
              variant={screen === n.id ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setScreen(n.id)}
              aria-current={screen === n.id ? 'page' : undefined}
              className="shrink-0"
            >
              {n.shortLabel ? (
                <>
                  <span className="sm:hidden">{n.shortLabel}</span>
                  <span className="hidden sm:inline">{n.label}</span>
                </>
              ) : (
                n.label
              )}
            </Button>
          ))}
        </nav>
      </header>

      {backendDown && (
        <div className="border-b border-amber-200 bg-warn-soft px-3 py-2 text-sm text-warn dark:border-amber-900" role="alert">
          Backend not reachable — the map shows district shapes only, and live numbers are
          unavailable. Start the backend (build/backend: uvicorn main:app --reload) to see data.
        </div>
      )}

      <main className="min-h-0 flex-1 overflow-hidden">
        {screen === 'home' && <Home user={null} goAlerts={() => setScreen('alerts')} />}
        {screen === 'report' && (
          <div className="h-full overflow-y-auto">
            <Report />
          </div>
        )}
        {screen === 'alerts' && (
          <div className="h-full overflow-y-auto">
            <Alerts />
          </div>
        )}
        {screen === 'admin' && (
          <div className="h-full overflow-y-auto">
            <Admin />
          </div>
        )}
        {screen === 'outbreaks' && (
          <div className="h-full overflow-y-auto">
            <Outbreaks />
          </div>
        )}
        {screen === 'syndromes' && (
          <div className="h-full overflow-y-auto">
            <Syndromes />
          </div>
        )}
        {screen === 'about' && (
          <div className="h-full overflow-y-auto">
            <About />
          </div>
        )}
      </main>
    </div>
  )
}
