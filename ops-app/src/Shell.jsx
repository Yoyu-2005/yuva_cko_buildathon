import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { ops } from './api'
import { Icon } from './ui'

export default function Shell({ children, onSignOut }) {
  const [summary, setSummary] = useState(null)

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const data = await ops('/api/ops/summary')
        if (active) setSummary(data)
      } catch {
        /* A transient refresh failure shouldn't break navigation. */
      }
    }
    load()
    const timer = setInterval(load, 20000)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])

  return (
    <div className="ops-shell">
      <aside className="sidebar">
        <div className="side-brand">
          <span className="side-mark">
            <Icon name="shield" size={20} />
          </span>
          <span>
            ClaimDesk
            <small>Claims operations</small>
          </span>
        </div>

        <nav className="side-nav">
          <NavLink to="/" end className="side-link">
            <Icon name="grid" size={18} />
            <span>Claims queue</span>
            {summary?.needs_action > 0 && (
              <span className="side-badge">{summary.needs_action}</span>
            )}
          </NavLink>
          <NavLink to="/intakes" className="side-link">
            <Icon name="alert" size={18} />
            <span>Invalid intakes</span>
            {summary?.intake_new > 0 && (
              <span className="side-badge amber">{summary.intake_new}</span>
            )}
          </NavLink>
        </nav>

        <div className="side-foot">
          <div className="env-pill">Phase 1 · synthetic data</div>
          <div className="side-user">
            <span className="avatar">KO</span>
            <span>
              Claims ops
              <small>Shared workspace</small>
            </span>
            <button className="icon-btn" onClick={onSignOut} title="Sign out">
              <Icon name="logout" size={17} />
            </button>
          </div>
        </div>
      </aside>

      <div className="ops-main">
        <header className="ops-topbar">
          <span className="topbar-title">Claims operations console</span>
          <span className="topbar-meta">
            {summary ? `${summary.counts?.ALL ?? 0} claims · ${summary.intake_new ?? 0} new intakes` : 'Loading…'}
          </span>
        </header>
        <main className="ops-content">{children}</main>
      </div>
    </div>
  )
}
