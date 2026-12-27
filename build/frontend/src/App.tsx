// Stage 5 — map-first command screen. Screens: Home (map), Report,
// Alerts, Admin, About the data. Simple state-based routing; no
// router dependency. Light and dark themes via a toggle.
// Sign-in is a shadcn Dialog; toasts come from sonner.
import { useEffect, useState } from 'react'
import { Moon, Sun } from 'lucide-react'
import { toast } from 'sonner'
import { api, clearLogin, getStoredUser, saveLogin, type AuthUser } from './api'
import { useTheme } from './lib/theme'
import { Button } from './components/ui/button'
import { Input } from './components/ui/input'
import { Label } from './components/ui/label'
import { Toaster } from './components/ui/sonner'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from './components/ui/dialog'
import { Alert, AlertDescription } from './components/ui/alert'
import VirusMotif from './components/VirusMotif'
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
  const { theme, toggle } = useTheme()
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser())
  const [loginOpen, setLoginOpen] = useState(false)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loginMsg, setLoginMsg] = useState<string | null>(null)
  const [backendDown, setBackendDown] = useState(false)

  useEffect(() => {
    api
      .health()
      .then(() => setBackendDown(false))
      .catch(() => setBackendDown(true))
  }, [])

  const doLogin = async () => {
    setLoginMsg(null)
    try {
      const res = await api.login(username, password)
      setUser(saveLogin(res))
      setLoginOpen(false)
      setPassword('')
      toast.success(`Signed in as ${res.username} (${res.role}).`)
    } catch (e) {
      setLoginMsg(e instanceof Error ? e.message : 'Sign-in failed.')
    }
  }

  const doLogout = () => {
    clearLogin()
    setUser(null)
    toast('Signed out.')
  }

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
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={toggle}
              aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
            >
              {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
              <span className="hidden sm:inline">{theme === 'light' ? 'Dark' : 'Light'}</span>
            </Button>
            {user ? (
              <>
                <span className="hidden text-xs text-muted-foreground md:inline">
                  {user.username} · {user.role}
                </span>
                <Button variant="outline" size="sm" onClick={doLogout}>
                  Sign out
                </Button>
              </>
            ) : (
              <Dialog open={loginOpen} onOpenChange={setLoginOpen}>
                <DialogTrigger asChild>
                  <Button variant="outline" size="sm">
                    Sign in
                  </Button>
                </DialogTrigger>
                <DialogContent className="sm:max-w-md">
                  <div className="hero-card -mx-6 -mt-6 flex items-center gap-3 overflow-hidden rounded-t-lg px-6 py-4">
                    <div className="min-w-0 flex-1">
                      <DialogTitle className="text-lg font-bold text-white">Sign in</DialogTitle>
                      <DialogDescription className="text-sm text-white/80">
                        Officers and admins sign in to report cases and act on alerts.
                      </DialogDescription>
                    </div>
                    <VirusMotif size={56} className="shrink-0" />
                  </div>
                  <div className="space-y-3 pt-1">
                    <div className="space-y-1.5">
                      <Label htmlFor="login-username">Username</Label>
                      <Input
                        id="login-username"
                        value={username}
                        onChange={(e) => setUsername(e.target.value)}
                        autoComplete="username"
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="login-password">Password</Label>
                      <Input
                        id="login-password"
                        type="password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        autoComplete="current-password"
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') void doLogin()
                        }}
                      />
                    </div>
                    {loginMsg && (
                      <Alert variant="destructive">
                        <AlertDescription>{loginMsg}</AlertDescription>
                      </Alert>
                    )}
                    <Button onClick={() => void doLogin()} className="w-full">
                      Sign in
                    </Button>
                  </div>
                </DialogContent>
              </Dialog>
            )}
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
        {screen === 'home' && <Home user={user} goAlerts={() => setScreen('alerts')} />}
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
