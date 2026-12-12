import { useState } from 'react'
import { clearOpsKey, ops, setOpsKey } from '../api'
import { Icon } from '../ui'

export default function Login({ onSuccess }) {
  const [key, setKey] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(event) {
    event.preventDefault()
    if (!key.trim()) {
      setError('Enter the ops passcode.')
      return
    }
    setLoading(true)
    setError('')
    setOpsKey(key.trim())
    try {
      await ops('/api/ops/me')
      onSuccess()
    } catch (err) {
      clearOpsKey()
      setError(err.status === 401 ? "That passcode doesn't match." : err.message)
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-brand-panel">
        <div className="login-brand">
          <span className="side-mark">
            <Icon name="shield" size={20} />
          </span>
          <span>
            ClaimDesk
            <small>Claims operations</small>
          </span>
        </div>
        <div className="login-copy">
          <span className="login-eyebrow">Internal console</span>
          <h1>Every claim, one calm queue.</h1>
          <p>
            Review new claims, follow deterministic payouts, request missing documents, and record
            out-of-policy attempts — all from a single workspace.
          </p>
          <ul className="login-points">
            <li>
              <Icon name="check" size={16} /> Policy snapshots travel with each claim
            </li>
            <li>
              <Icon name="check" size={16} /> Same payout engine as the customer preview
            </li>
            <li>
              <Icon name="check" size={16} /> Invalid intakes logged separately
            </li>
          </ul>
        </div>
        <div className="login-foot">Synthetic buildathon data · no real customer records</div>
      </div>

      <div className="login-form-panel">
        <form className="login-form" onSubmit={submit}>
          <span className="login-eyebrow">Sign in</span>
          <h2>Open the claims desk</h2>
          <p className="muted">Use the shared ops passcode for this workspace.</p>
          <label className="field">
            <span>Ops passcode</span>
            <input
              type="password"
              value={key}
              onChange={(event) => setKey(event.target.value)}
              placeholder="ops passcode"
              autoFocus
              autoComplete="current-password"
            />
          </label>
          {error && <div className="error-box">{error}</div>}
          <button className="button primary wide" type="submit" disabled={loading}>
            {loading ? 'Checking…' : 'Enter console'}
          </button>
          <div className="demo-hint">
            <Icon name="info" size={15} /> Demo passcode: <code>ops-demo</code>
          </div>
        </form>
      </div>
    </div>
  )
}
