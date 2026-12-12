import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, formatDate, getPolicy, getToken, money } from '../api'
import { EmptyState, Icon, Spinner, StatusChip } from '../ui'

const CLOSED = ['REJECTED', 'SETTLED', 'AUTO_CLOSED']

export default function Claims() {
  const navigate = useNavigate()
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')
  const policy = getPolicy()

  useEffect(() => {
    if (!getToken()) {
      navigate('/', { replace: true })
      return
    }
    api('/api/customer/claims')
      .then((res) => setItems(res.items || []))
      .catch((err) => {
        setError(err.message)
        setItems([])
      })
  }, [navigate])

  const open = (items || []).filter((claim) => !CLOSED.includes(claim.status))
  const closed = (items || []).filter((claim) => CLOSED.includes(claim.status))

  return (
    <div className="container">
      <div className="page-head">
        <div>
          <span className="eyebrow">Your claims</span>
          <h1>{policy ? `${policy.holder_first_name}'s claims` : 'My claims'}</h1>
          <p className="muted">
            {policy?.vehicle?.make_model} · {policy?.vehicle?.reg_no}
          </p>
        </div>
        <Link className="button primary" to="/claim">
          <Icon name="doc" size={18} /> File a new claim
        </Link>
      </div>

      {error && <div className="error-box">{error}</div>}

      {items === null && (
        <div className="center pad">
          <Spinner />
          <p className="muted">Loading your claims…</p>
        </div>
      )}

      {items !== null && items.length === 0 && (
        <EmptyState
          icon="shield"
          title="No claims yet"
          body="When something happens to your car, you can file a claim here in about three minutes."
          action={
            <Link className="button primary" to="/claim">
              Start a claim <Icon name="arrow" size={17} />
            </Link>
          }
        />
      )}

      {open.length > 0 && (
        <section className="claim-group">
          <h2 className="group-title">
            Active <span className="count">{open.length}</span>
          </h2>
          <div className="claim-cards">
            {open.map((claim) => (
              <ClaimCard key={claim.claim_id} claim={claim} />
            ))}
          </div>
        </section>
      )}

      {closed.length > 0 && (
        <section className="claim-group">
          <h2 className="group-title">
            Closed <span className="count">{closed.length}</span>
          </h2>
          <div className="claim-cards">
            {closed.map((claim) => (
              <ClaimCard key={claim.claim_id} claim={claim} />
            ))}
          </div>
        </section>
      )}

      <div className="help-strip">
        <Icon name="info" size={18} />
        <span>
          Something not right?{' '}
          <a href="mailto:support@claimdesk.example">support@claimdesk.example</a> · 1800 000 000
        </span>
      </div>
    </div>
  )
}

function ClaimCard({ claim }) {
  const amount = claim.approved_amount_inr ?? claim.estimated_payable_inr
  const hasEstimate =
    claim.claim_type === 'theft' || Number(claim.gross_estimate_inr || 0) > 0
  return (
    <Link to={`/claims/${claim.claim_id}`} className="claim-card">
      <div className="claim-card-top">
        <div className="claim-id">
          <Icon name="car" size={18} />
          <span>{claim.claim_id}</span>
          {claim.missing_documents?.length > 0 && (
            <span className="mini-flag">docs needed</span>
          )}
        </div>
        <StatusChip status={claim.status} />
      </div>
      <div className="claim-card-main">
        <div>
          <h3>{claim.claim_type_label || claim.claim_type}</h3>
          <p className="muted">
            {formatDate(claim.incident_date)} · {claim.city || ''}
          </p>
        </div>
        <div className="claim-amount">
          <span className="muted">{claim.status === 'SETTLED' ? 'Settled' : 'Est. payout'}</span>
          <strong>{hasEstimate ? money(amount) : 'To be worked out'}</strong>
        </div>
      </div>
      <div className="claim-card-foot">
        <span className="muted">Open to see what's next</span>
        <Icon name="arrow" size={17} />
      </div>
    </Link>
  )
}
