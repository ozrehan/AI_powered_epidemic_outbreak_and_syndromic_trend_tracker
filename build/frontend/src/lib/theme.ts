import { useEffect } from 'react'

export type Theme = 'light'

/**
 * Light theme only (27 Dec 2026, Rehan: "remove the dark theme
 * only keep light theme"). Stored/system dark preference is
 * ignored and cleared; the pure-black glass navbar/banners stay
 * as the design accent inside the light theme.
 */
export function useTheme(): { theme: Theme; toggle: () => void } {
  useEffect(() => {
    document.documentElement.classList.remove('dark')
    try {
      localStorage.removeItem('tracker_theme')
    } catch {
      // ignore
    }
  }, [])
  return { theme: 'light', toggle: () => {} }
}
