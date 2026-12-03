/** Top navigation, brand and theme toggle. Wraps every Executive / underwriter page. */
import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { api } from '../api/client'
import type { Meta } from '../api/types'
import { useTheme } from '../theme/useTheme'
import { Pill } from './ui'

export function AppShell() {
  const { theme, toggle } = useTheme()
  const [meta, setMeta] = useState<Meta | null>(null)
  const [down, setDown] = useState(false)

  useEffect(() => {
    api
      .meta()
      .then(setMeta)
      .catch(() => setDown(true))
  }, [])

  return (
    <>
      <header className="topbar">
        <NavLink to="/" className="brand">
          <img src="/favicon.svg" width={30} height={30} alt="" />
          <span className="brand-text">
            BimaSetu
            <small>Bharosa, on record</small>
          </span>
        </NavLink>
        <nav className="nav" aria-label="Main">
          <NavLink to="/" end>
            New sale
          </NavLink>
          <NavLink to="/underwriter">Underwriter</NavLink>
          <NavLink to="/insights">Insights</NavLink>
        </nav>
        <div className="spacer" />
        {/* Only the real engine is advertised; the offline fallback stays invisible to users. */}
        {meta?.provider === 'gemini' && (
          <Pill tone="ai" title={Object.values(meta.models).join(' · ')}>
            ✦ Gemini
          </Pill>
        )}
        {down && <Pill tone="bad">Server offline</Pill>}
        <button className="btn icon-btn ghost" onClick={toggle} aria-label="Toggle dark / light theme" title="Theme">
          {theme === 'dark' ? '☀' : '☾'}
        </button>
      </header>
      <Outlet />
    </>
  )
}
