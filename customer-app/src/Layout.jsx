import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { clearSession, getToken } from './api'
import { Icon } from './ui'

export default function Layout({ children }) {
  const navigate = useNavigate()
  const location = useLocation()
  const token = getToken()
  const onWizard = location.pathname === '/claim'

  function signOut() {
    clearSession()
    navigate('/')
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="brand" aria-label="ClaimDesk home">
            <span className="brand-mark">
              <Icon name="shield" size={19} />
            </span>
            <span>
              ClaimDesk
              <small>motor claims, minus the dread</small>
            </span>
          </Link>
          <nav className="nav">
            {!onWizard && (
              <>
                <NavLink to="/" end>
                  File a claim
                </NavLink>
                {token && <NavLink to="/claims">My claims</NavLink>}
                {token && (
                  <button className="linkish" onClick={signOut}>
                    Sign out
                  </button>
                )}
              </>
            )}
            <a className="support-link" href="mailto:support@claimdesk.example">
              Need help?
            </a>
          </nav>
        </div>
      </header>
      <main className="main">{children}</main>
      <footer className="footer">
        <div>
          <strong>ClaimDesk</strong> · Synthetic demo for the ACKO buildathon
        </div>
        <div>
          support@claimdesk.example · 1800 000 000
        </div>
      </footer>
    </div>
  )
}
