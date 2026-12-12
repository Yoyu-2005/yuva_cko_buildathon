import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, clearSession, getPolicy, getToken, money, saveSession } from '../api'
import { Icon, Spinner } from '../ui'

export default function Landing() {
  const navigate = useNavigate()
  const [policyNo, setPolicyNo] = useState('')
  const [regNo, setRegNo] = useState('')
  const [summary, setSummary] = useState(null)
  const [samples, setSamples] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [, setSessionVersion] = useState(0)
  const token = getToken()
  const savedPolicy = getPolicy()

  useEffect(() => {
    api('/api/customer/samples')
      .then((res) => setSamples(res.items || []))
      .catch(() => {})
  }, [])

  async function findPolicy(event) {
    event?.preventDefault()
    if (!policyNo.trim()) {
      setError('Enter your policy number to begin.')
      return
    }
    setLoading(true)
    setError('')
    setSummary(null)
    try {
      const res = await api(`/api/customer/policy?policy_no=${encodeURIComponent(policyNo.trim())}`)
      setSummary(res.summary)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function pickSample(event) {
    const sample = samples.find((item) => item.policy_no === event.target.value)
    if (!sample) return
    setPolicyNo(sample.policy_no)
    setRegNo(sample.reg_no)
    setLoading(true)
    setError('')
    try {
      const res = await api(`/api/customer/policy?policy_no=${encodeURIComponent(sample.policy_no)}`)
      setSummary(res.summary)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function verifyAndContinue() {
    if (!regNo.trim()) {
      setError('Confirm your vehicle registration to continue.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const res = await api('/api/customer/session', {
        method: 'POST',
        body: { policy_no: summary.policy_no, reg_no: regNo },
      })
      saveSession(res.token, res.policy)
      navigate('/claim')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  function startOver() {
    clearSession()
    setSummary(null)
    setPolicyNo('')
    setRegNo('')
    setSessionVersion((value) => value + 1)
  }

  return (
    <div className="container">
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow">
            <Icon name="shield" size={15} /> Motor claims, rebuilt
          </span>
          <h1>
            A car claim should feel like <em>ordering a coffee</em>, not filing taxes.
          </h1>
          <p className="lede">
            Tell us what happened in plain language. We check your cover, tell you what payout to
            expect, and show exactly what happens next — in one short flow.
          </p>
          <div className="trust-row">
            <span>
              <Icon name="check" size={15} /> No account needed
            </span>
            <span>
              <Icon name="check" size={15} /> About 3 minutes
            </span>
            <span>
              <Icon name="check" size={15} /> Live status
            </span>
          </div>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="hero-card">
            <div className="hero-card-top">
              <span className="mini-chip">Claim CL-0117</span>
              <span className="mini-status">Submitted</span>
            </div>
            <div className="hero-amount">₹6,750</div>
            <div className="hero-caption">estimated payout</div>
            <div className="hero-bars">
              <span style={{ width: '72%' }} />
              <span style={{ width: '48%' }} />
              <span style={{ width: '88%' }} />
            </div>
            <div className="hero-steps">
              <span className="done">
                <Icon name="check" size={13} />
              </span>
              <span className="done">
                <Icon name="check" size={13} />
              </span>
              <span className="active" />
              <span />
            </div>
          </div>
        </div>
      </section>

      {token && savedPolicy ? (
        <section className="card welcome-card">
          <div>
            <span className="eyebrow">Policy verified</span>
            <h2>
              {savedPolicy.holder_first_name}, your {savedPolicy.vehicle.make_model} is covered.
            </h2>
            <p className="muted">
              {savedPolicy.policy_no} · {savedPolicy.vehicle.reg_no} · cover until{' '}
              {savedPolicy.end_date}
            </p>
          </div>
          <div className="button-row">
            <Link className="button primary" to="/claim">
              Continue a claim <Icon name="arrow" size={18} />
            </Link>
            <Link className="button ghost" to="/claims">
              View my claims
            </Link>
            <button className="linkish" onClick={startOver}>
              Use another policy
            </button>
          </div>
        </section>
      ) : (
        <section className="lookup-grid">
          <div className="card lookup-card">
            <div className="card-head">
              <div>
                <span className="eyebrow">Start here</span>
                <h2>Find your policy</h2>
              </div>
              <span className="step-badge">Step 1 of 5</span>
            </div>
            <form onSubmit={findPolicy} className="stack">
              <label className="field">
                <span>Policy number</span>
                <input
                  value={policyNo}
                  onChange={(event) => {
                    setPolicyNo(event.target.value)
                    setSummary(null)
                  }}
                  placeholder="e.g. MP-1001"
                  autoComplete="off"
                />
              </label>
              <button className="button primary wide" type="submit" disabled={loading}>
                {loading ? <Spinner label="Looking up policy" /> : 'Find my policy'}
              </button>
            </form>

            {samples.length > 0 && (
              <label className="field demo-field">
                <span>Or try a demo policy</span>
                <select defaultValue="" onChange={pickSample}>
                  <option value="" disabled>
                    Choose a synthetic policy
                  </option>
                  {samples.map((sample) => (
                    <option key={sample.policy_no} value={sample.policy_no}>
                      {sample.policy_no} · {sample.holder_first_name} · {sample.vehicle}
                    </option>
                  ))}
                </select>
              </label>
            )}

            {error && <div className="error-box">{error}</div>}

            {summary && (
              <div className="policy-found">
                <div className="policy-found-head">
                  <div>
                    <h3>
                      {summary.holder_first_name} · {summary.vehicle}
                    </h3>
                    <p className="muted">
                      {summary.city} · {summary.reg_no_masked}
                    </p>
                  </div>
                  <span className="found-badge">
                    <Icon name="check" size={14} /> Found
                  </span>
                </div>
                <div className="mini-grid">
                  <div>
                    <span className="muted">Policy period</span>
                    <strong>
                      {summary.policy_period.start} → {summary.policy_period.end}
                    </strong>
                  </div>
                  <div>
                    <span className="muted">Insured value</span>
                    <strong>{money(summary.idv_inr)}</strong>
                  </div>
                  <div>
                    <span className="muted">Zero-dep cover</span>
                    <strong>{summary.zero_dep_addon ? 'Included' : 'Not included'}</strong>
                  </div>
                </div>
                <label className="field">
                  <span>Confirm your registration number</span>
                  <input
                    value={regNo}
                    onChange={(event) => setRegNo(event.target.value)}
                    placeholder="e.g. KA-01-AB-1234"
                    autoComplete="off"
                  />
                  <small>We ask for this so only you can open this policy's claims.</small>
                </label>
                <button className="button primary wide" onClick={verifyAndContinue} disabled={loading}>
                  {loading ? <Spinner label="Verifying" /> : 'Confirm and continue'}
                </button>
              </div>
            )}
          </div>

          <aside className="side-card">
            <h3>What you'll need</h3>
            <ul className="ticks">
              <li>
                <Icon name="doc" size={17} /> Policy number and car registration
              </li>
              <li>
                <Icon name="doc" size={17} /> A short description of what happened
              </li>
              <li>
                <Icon name="doc" size={17} /> The documents listed for your claim type
              </li>
            </ul>
            <div className="support-card">
              <Icon name="info" size={18} />
              <div>
                <strong>Stuck?</strong>
                <p>
                  Email <a href="mailto:support@claimdesk.example">support@claimdesk.example</a> or
                  call 1800 000 000.
                </p>
              </div>
            </div>
          </aside>
        </section>
      )}
    </div>
  )
}
