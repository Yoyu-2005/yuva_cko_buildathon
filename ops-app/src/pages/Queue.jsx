import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ageLabel, formatDate, money, ops } from '../api'
import { EmptyState, Icon, Spinner, StatusChip, STATUS_LIST, statusLabel } from '../ui'

const TABS = ['ALL', 'DOCS_PENDING', 'SUBMITTED', 'MANUAL_REVIEW', 'SENIOR_REVIEW', 'SETTLED']

export default function Queue() {
  const navigate = useNavigate()
  const [summary, setSummary] = useState(null)
  const [data, setData] = useState(null)
  const [status, setStatus] = useState('ALL')
  const [claimType, setClaimType] = useState('ALL')
  const [sort, setSort] = useState('activity')
  const [search, setSearch] = useState('')
  const [debounced, setDebounced] = useState('')
  const [error, setError] = useState('')
  const [reminders, setReminders] = useState([])

  useEffect(() => {
    ops('/api/ops/summary').then(setSummary).catch(() => {})
    ops('/api/ops/renewal-reminders')
      .then((res) => setReminders(res.items || []))
      .catch(() => {})
  }, [])

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search.trim()), 300)
    return () => clearTimeout(timer)
  }, [search])

  useEffect(() => {
    let active = true
    const params = new URLSearchParams()
    if (status !== 'ALL') params.set('status', status)
    if (claimType !== 'ALL') params.set('claim_type', claimType)
    if (sort) params.set('sort', sort)
    if (debounced) params.set('q', debounced)
    setData(null)
    ops(`/api/ops/claims?${params.toString()}`)
      .then((res) => {
        if (active) setData(res)
      })
      .catch((err) => {
        if (active) setError(err.message)
      })
    return () => {
      active = false
    }
  }, [status, claimType, sort, debounced])

  const items = data?.items || []
  const counts = data?.counts || {}

  return (
    <div className="page">
      <div className="ops-head">
        <div>
          <span className="eyebrow">Claims queue</span>
          <h1>Everything in flight</h1>
          <p className="muted">
            Recent customer activity first. Claims with unread messages or missing documents are
            flagged.
          </p>
        </div>
        <div className="refresh-note">
          <Icon name="clock" size={15} /> Auto-refreshes on action
        </div>
      </div>

      <div className="stat-grid">
        <StatCard label="Total claims" value={summary?.counts?.ALL ?? '—'} icon="inbox" />
        <StatCard
          label="Needs action"
          value={summary?.needs_action ?? '—'}
          hint="Submitted or docs pending"
          icon="alert"
          tone="amber"
        />
        <StatCard
          label="In review"
          value={
            summary
              ? (summary.counts?.MANUAL_REVIEW || 0) +
                (summary.counts?.SENIOR_REVIEW || 0) +
                (summary.counts?.REJECT_RECOMMENDED || 0)
              : '—'
          }
          icon="clock"
          tone="violet"
        />
        <StatCard
          label="New invalid intakes"
          value={summary?.intake_new ?? '—'}
          hint={`${summary?.intake_total ?? 0} recorded in total`}
          icon="alert"
          tone="red"
        />
      </div>

      <div className="queue-card">
        <div className="status-tabs">
          {TABS.map((tab) => (
            <button
              key={tab}
              type="button"
              className={`status-tab ${status === tab ? 'active' : ''}`}
              onClick={() => setStatus(tab)}
            >
              {tab === 'ALL' ? 'All claims' : statusLabel(tab)}
              <span>{tab === 'ALL' ? counts.ALL || items.length : counts[tab] || 0}</span>
            </button>
          ))}
        </div>

        <div className="filter-row">
          <label className="search-field">
            <Icon name="search" size={17} />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search claim, policy, reg, customer…"
            />
          </label>
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="ALL">All statuses</option>
            {STATUS_LIST.map((item) => (
              <option key={item} value={item}>
                {statusLabel(item)}
              </option>
            ))}
          </select>
          <select value={claimType} onChange={(event) => setClaimType(event.target.value)}>
            <option value="ALL">All types</option>
            <option value="accident">Accident</option>
            <option value="theft">Theft</option>
            <option value="flood">Flood</option>
            <option value="glass">Glass</option>
          </select>
          <select value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="activity">Recent customer activity</option>
            <option value="newest">Newest</option>
            <option value="oldest">Oldest</option>
            <option value="sla">Oldest status change</option>
            <option value="payout_desc">Payout high → low</option>
            <option value="payout_asc">Payout low → high</option>
          </select>
        </div>

        {error && <div className="error-box">{error}</div>}

        {data === null && (
          <div className="loading-row">
            <Spinner /> Loading claims…
          </div>
        )}

        {data !== null && items.length === 0 && (
          <EmptyState
            title="No claims match these filters"
            body="Try clearing the search or switching to All claims."
          />
        )}

        {items.length > 0 && (
          <div className="table-wrap">
            <table className="claims-table">
              <thead>
                <tr>
                  <th>Claim</th>
                  <th>Customer</th>
                  <th>Vehicle</th>
                  <th>Status</th>
                  <th className="num">Payout</th>
                  <th>Age</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((claim) => (
                  <tr key={claim.claim_id} onClick={() => navigate(`/claims/${claim.claim_id}`)}>
                    <td>
                      <Link className="row-link" to={`/claims/${claim.claim_id}`}>
                        <span className="claim-id-line">
                          <strong>{claim.claim_id}</strong>
                          {claim.unread_messages > 0 && (
                            <span className="unread-badge">
                              <Icon name="chat" size={11} /> {claim.unread_messages}
                            </span>
                          )}
                        </span>
                        <span className="muted">{claim.claim_type_label}</span>
                      </Link>
                    </td>
                    <td>
                      <div className="cell-stack">
                        <strong>{claim.holder_first_name || '—'}</strong>
                        <span className="muted">{claim.city || '—'}</span>
                      </div>
                    </td>
                    <td>
                      <div className="cell-stack">
                        <strong>{claim.reg_no || '—'}</strong>
                        <span className="muted">{claim.make_model || '—'}</span>
                      </div>
                    </td>
                    <td>
                      <div className="cell-stack">
                        <StatusChip status={claim.status} />
                        {claim.new_activity && (
                          <span className="activity-chip">
                            <Icon name="chat" size={11} /> New activity
                          </span>
                        )}
                        {claim.missing_documents?.length > 0 && (
                          <span className="doc-flag">
                            <Icon name="doc" size={12} /> {claim.missing_documents.length} missing
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="num">
                      <strong>{money(claim.approved_amount_inr ?? claim.estimated_payable_inr)}</strong>
                      <span className="muted">{formatDate(claim.incident_date)}</span>
                    </td>
                    <td className="muted">{ageLabel(claim.created_at)}</td>
                    <td className="row-arrow">
                      <Link to={`/claims/${claim.claim_id}`} aria-label={`Open ${claim.claim_id}`}>
                        <Icon name="arrow" size={17} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <section className="panel renewal-panel">
        <div className="panel-head">
          <h2>Renewal reminders</h2>
          <span className="muted small">{reminders.length} active</span>
        </div>
        {reminders.length === 0 ? (
          <p className="muted">No active renewal reminders yet.</p>
        ) : (
          <ul className="renewal-list">
            {reminders.map((reminder) => (
              <li key={reminder.id}>
                <strong>{reminder.policy_no}</strong>
                <span>{reminder.holder_first_name || '—'}</span>
                <span className="muted">due {formatDate(reminder.due_date)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

function StatCard({ label, value, hint, icon, tone }) {
  return (
    <div className={`stat-card ${tone ? `tone-${tone}` : ''}`}>
      <span className="stat-icon">
        <Icon name={icon} size={19} />
      </span>
      <div>
        <span className="stat-label">{label}</span>
        <strong className="stat-value">{value}</strong>
        {hint && <span className="stat-hint">{hint}</span>}
      </div>
    </div>
  )
}
