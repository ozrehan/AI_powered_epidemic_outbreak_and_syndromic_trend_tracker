// App shell matching Rehan's reference dashboard (27 Dec 2026):
// white left sidebar (shield logo, nav, Stay Safe card), top bar
// with search + Live Updates + data date, light theme only, no
// sign-in button. Landing = Dashboard; Map = existing map page;
// Reports = Report; Alerts; Analytics = Syndromes; Settings =
// Admin; Outbreaks + About the data in the sidebar footer.
import { useEffect, useState } from 'react'
import {
  Activity,
  BarChart3,
  Bell,
  FileText,
  LayoutDashboard,
  Map as MapIcon,
  Search,
  Settings,
  ShieldPlus,
} from 'lucide-react'
import { api } from './api'
import { useTheme } from './lib/theme'
import { Toaster } from './components/ui/sonner'
import Dashboard from './screens/Dashboard'
import Home from './screens/Home'
import Report from './screens/Report'
import Alerts from './screens/Alerts'
import Admin from './screens/Admin'
import About from './screens/About'
import Outbreaks from './screens/Outbreaks'
import Syndromes from './screens/Syndromes'

type Screen =
  | 'dashboard'
  | 'home'
  | 'report'
  | 'alerts'
  | 'admin'
  | 'about'
  | 'outbreaks'
  | 'syndromes'

// Dashboard (new landing) + every old button, exactly as before.
const NAV: { id: Screen; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'home', label: 'Map', icon: MapIcon },
  { id: 'report', label: 'Report', icon: FileText },
  { id: 'alerts', label: 'Alerts', icon: Bell },
  { id: 'outbreaks', label: 'Outbreaks', icon: Activity },
  { id: 'syndromes', label: 'Syndromes', icon: BarChart3 },
  { id: 'admin', label: 'Admin', icon: Settings },
  { id: 'about', label: 'About the data', icon: FileText },
]

export default function App() {
  const [screen, setScreen] = useState<Screen>('dashboard')
  const { theme } = useTheme()
  const [backendDown, setBackendDown] = useState(false)
  const [alertCount, setAlertCount] = useState<number | null>(null)
  const [search, setSearch] = useState('')

  useEffect(() => {
    api
      .health()
      .then(() => setBackendDown(false))
      .catch(() => setBackendDown(true))
    api.alerts().then((a) => setAlertCount(a.length)).catch(() => setAlertCount(null))
  }, [])

  const navButton = (n: (typeof NAV)[number]) => {
    const Icon = n.icon
    const active = screen === n.id
    return (
      <button
        key={n.id}
        type="button"
        onClick={() => setScreen(n.id)}
        aria-current={active ? 'page' : undefined}
        className={
          active
            ? 'flex w-full shrink-0 items-center gap-3 rounded-2xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-[0_8px_20px_rgba(37,99,235,0.35)]'
            : 'flex w-full shrink-0 items-center gap-3 rounded-2xl px-4 py-2.5 text-sm font-medium text-slate-500 transition hover:bg-blue-50 hover:text-slate-800'
        }
      >
        <Icon className="h-[18px] w-[18px] shrink-0" />
        <span className="hidden sm:inline lg:inline">{n.label}</span>
        {n.id === 'alerts' && alertCount !== null && alertCount > 0 && (
          <span className="ml-auto hidden rounded-full bg-red-500 px-2 py-0.5 text-[11px] font-bold text-white lg:inline">
            {alertCount}
          </span>
        )}
      </button>
    )
  }

  return (
    <div className="flex h-full bg-[#f4f8ff] text-slate-900">
      <Toaster theme={theme} />

      {/* Sidebar */}
      <aside className="sticky top-0 flex h-full w-[68px] shrink-0 flex-col border-r border-blue-50 bg-white px-3 py-5 lg:w-[248px] lg:px-5">
        <button
          type="button"
          onClick={() => setScreen('dashboard')}
          className="flex items-center gap-2.5 text-left"
          aria-label="Epidemic Tracker home"
        >
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-blue-600 text-white shadow-[0_8px_20px_rgba(37,99,235,0.35)]">
            <ShieldPlus className="h-5 w-5" />
          </span>
          <span className="hidden text-[17px] font-bold leading-tight lg:block">
            Epidemic
            <br />
            Tracker
          </span>
        </button>

        <nav className="mt-8 flex flex-col gap-1.5" aria-label="Main">
          {NAV.map(navButton)}
        </nav>


        <div className="mt-auto hidden rounded-3xl bg-gradient-to-b from-blue-50 to-white p-4 text-center lg:block">
          <img
            src="/coronavirus-particle.webp"
            alt="Photorealistic coronavirus particle"
            className="mx-auto w-20 drop-shadow-lg"
          />
          <p className="mt-2 text-sm font-bold text-slate-800">
            Stay Safe
            <br />
            Stay Informed
          </p>
          <button
            type="button"
            onClick={() => setScreen('about')}
            className="glass-btn glass-btn-primary mt-3 px-4 py-1.5 text-[13px] font-medium"
          >
            Learn More
          </button>
        </div>
      </aside>

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-40 flex items-center gap-3 border-b border-blue-50 bg-white/85 px-4 py-3 backdrop-blur-xl sm:px-6">
          <label className="flex min-w-0 flex-1 items-center gap-2 rounded-full border border-blue-100 bg-white px-4 py-2 shadow-sm sm:max-w-md">
            <Search className="h-4 w-4 shrink-0 text-slate-400" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                if (screen !== 'dashboard') setScreen('dashboard')
              }}
              placeholder="Search states, districts..."
              className="w-full min-w-0 bg-transparent text-sm outline-none placeholder:text-slate-400"
              aria-label="Search states and districts"
            />
          </label>
          <span className="ml-auto hidden items-center gap-2 text-[13px] font-medium text-slate-600 sm:flex">
            <span className={`h-2 w-2 rounded-full ${backendDown ? 'bg-red-500' : 'bg-emerald-500'}`} />
            {backendDown ? 'Backend not reachable' : 'Live Updates'}
          </span>
          <span className="hidden rounded-full bg-blue-50 px-3 py-1.5 text-[13px] font-medium text-slate-600 md:block">
            Data week: 13 Jun 2022
          </span>
        </header>

        {backendDown && (
          <div className="border-b border-amber-200 bg-warn-soft px-4 py-2 text-sm text-warn" role="alert">
            Backend not reachable right now — live numbers are unavailable until it answers.
          </div>
        )}

        <main className="min-h-0 flex-1 overflow-y-auto">
          {screen === 'dashboard' && (
            <Dashboard
              goAlerts={() => setScreen('alerts')}
              goAbout={() => setScreen('about')}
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
          {screen === 'about' && <About />}
        </main>
      </div>
    </div>
  )
}
