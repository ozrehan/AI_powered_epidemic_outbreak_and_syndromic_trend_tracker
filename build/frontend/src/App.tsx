// App shell: HORIZONTAL top navbar on every page (27 Dec 2026,
// Rehan removed the side navbar and the About the data page).
// Logo left, nav centre, search + Data week right. Light only,
// no sign-in, no Live Updates claim.
import { useEffect, useState } from 'react'
import { Menu, Search, ShieldPlus, X } from 'lucide-react'
import { api } from './api'
import { useTheme } from './lib/theme'
import { Toaster } from './components/ui/sonner'
import Dashboard from './screens/Dashboard'
import Home from './screens/Home'
import Report from './screens/Report'
import Alerts from './screens/Alerts'
import Admin from './screens/Admin'
import Outbreaks from './screens/Outbreaks'
import Syndromes from './screens/Syndromes'
import UploadForecast from './screens/UploadForecast'

type Screen =
  | 'dashboard'
  | 'home'
  | 'report'
  | 'alerts'
  | 'admin'
  | 'outbreaks'
  | 'syndromes'
  | 'upload'

const NAV: { id: Screen; label: string }[] = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'home', label: 'Map' },
  { id: 'report', label: 'Report' },
  { id: 'alerts', label: 'Alerts' },
  { id: 'outbreaks', label: 'Outbreaks' },
  { id: 'syndromes', label: 'Syndromes' },
  { id: 'admin', label: 'Admin' },
  { id: 'upload', label: 'Upload & Forecast' },
]

export default function App() {
  const [screen, setScreen] = useState<Screen>('dashboard')
  const { theme } = useTheme()
  const [backendDown, setBackendDown] = useState(false)
  const [alertCount, setAlertCount] = useState<number | null>(null)
  const [search, setSearch] = useState('')
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    api
      .health()
      .then(() => setBackendDown(false))
      .catch(() => setBackendDown(true))
    api.alerts().then((a) => setAlertCount(a.length)).catch(() => setAlertCount(null))
  }, [])

  const go = (id: Screen) => {
    setScreen(id)
    setMenuOpen(false)
  }

  const navItems = (
    <>
      {NAV.map((n) => (
        <button
          key={n.id}
          type="button"
          onClick={() => go(n.id)}
          aria-current={screen === n.id ? 'page' : undefined}
          className={
            screen === n.id
              ? 'rounded-[10px] bg-black px-3.5 py-2 text-[15px] font-semibold text-white'
              : 'rounded-[10px] px-3.5 py-2 text-[15px] font-medium text-slate-600 transition hover:bg-neutral-100 hover:text-black'
          }
        >
          {n.label}
          {n.id === 'alerts' && alertCount !== null && alertCount > 0 && (
            <span className="ml-1.5 rounded-full bg-red-500 px-1.5 py-0.5 text-[11px] font-bold text-white">
              {alertCount}
            </span>
          )}
        </button>
      ))}
    </>
  )

  return (
    <div className="flex min-h-dvh flex-col bg-[#f4f8ff] text-slate-900">
      <Toaster theme={theme} />

      <header className="sticky top-0 z-40 border-b border-neutral-100 bg-white/90 backdrop-blur-xl">
        <div className="flex items-center gap-3 px-4 py-3 sm:px-6">
          <button
            type="button"
            onClick={() => go('dashboard')}
            className="flex shrink-0 items-center gap-2.5 text-left"
            aria-label="Epidemic Tracker home"
          >
            <span className="flex h-10 w-10 items-center justify-center rounded-[10px] bg-black text-white">
              <ShieldPlus className="h-5 w-5" />
            </span>
            <span className="text-lg font-bold leading-tight">
              Epidemic Tracker
            </span>
          </button>

          <nav className="mx-auto hidden items-center gap-1 xl:flex" aria-label="Main">
            {navItems}
          </nav>

          <label className="ml-auto flex min-w-0 items-center gap-2 rounded-full border border-neutral-200 bg-white px-4 py-2 shadow-sm xl:ml-0 xl:w-64">
            <Search className="h-4 w-4 shrink-0 text-slate-500" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                if (screen !== 'dashboard') setScreen('dashboard')
              }}
              placeholder="Search states, districts..."
              className="w-full min-w-0 bg-transparent text-[15px] outline-none placeholder:text-slate-500"
              aria-label="Search states and districts"
            />
          </label>
          <span className="hidden shrink-0 rounded-full bg-neutral-100 px-3 py-1.5 text-[13px] font-medium text-slate-600 md:block">
            Data week: 13 Jun 2022
          </span>
          <button
            type="button"
            className="rounded-[10px] border border-neutral-200 p-2 xl:hidden"
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            onClick={() => setMenuOpen((o) => !o)}
          >
            {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
        {menuOpen && (
          <nav className="flex flex-wrap gap-1 border-t border-neutral-100 px-4 py-3 xl:hidden" aria-label="Main mobile">
            {navItems}
          </nav>
        )}
      </header>

      {backendDown && (
        <div className="border-b border-amber-200 bg-warn-soft px-4 py-2 text-sm text-warn" role="alert">
          Backend not reachable right now — it may be waking up; numbers load automatically when it answers.
        </div>
      )}

      <main className="min-h-0 flex-1 overflow-y-auto">
        {screen === 'dashboard' && (
          <Dashboard
            goAlerts={() => setScreen('alerts')}
            goAbout={() => setScreen('upload')}
            search={search}
          />
        )}
        {screen === 'home' && (
          <div className="h-full">
            <Home user={null} goAlerts={() => setScreen('alerts')} />
          </div>
        )}
        {screen === 'report' && <Report />}
        {screen === 'alerts' && <Alerts />}
        {screen === 'admin' && <Admin />}
        {screen === 'outbreaks' && <Outbreaks />}
        {screen === 'syndromes' && <Syndromes />}
        {screen === 'upload' && <UploadForecast />}
      </main>
    </div>
  )
}
