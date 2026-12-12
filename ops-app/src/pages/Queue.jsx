import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ageLabel, formatDate, money, ops } from '../api'
import {
  EmptyState,
  FlagChips,
  Icon,
  Spinner,
  StatusChip,
  STATUS_LIST,
  bucketLabel,
  bucketMeta,
  statusAge,
  statusLabel,
} from '../ui'

const BUCKET_TABS = ['OPEN', 'B', 'A', 'C', 'DOCS', 'CLOSED', 'ALL']
const DEFAULT_BUCKET = 'OPEN'
const DEFAULT_SORT = 'overdue'

export default function Queue() {
  const navigate = useNavigate()
  const [summary, setSummary] = useState(null)
  const [data, setData] = useState(null)
  const [bucket, setBucket] = useState(DEFAULT_BUCKET)
  const [status, setStatus] = useState('ALL')
  const [claimType, setClaimType] = useState('ALL')
  const [sort, setSort] = useState(DEFAULT_SORT)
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
    if (bucket !== 'ALL') params.set('bucket', bucket)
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
  }, [bucket, status, claimType, sort, debounced])

  const items = data?.items || []
  const buckets = data?.buckets || summary?.buckets || {}
  const counts = data?.counts || summary?.counts || {}
  const current = bucketMeta(bucket)

  return (
    <div className="page">
      <div className="ops-head">
        <div>
          <span className="eyebrow">Claims queue</span>
          <h1>Open claims, overdue first</h1>
          <p className="muted">
            Every open claim is here with a one-line reason. Start at the top: oldest overdue
            claims come first, then the rest.
          </p>
        </div>
        <div className="refresh-note">
          <Icon name="clock" size={15} /> Auto-refreshes on action
        </div>
      </div>

      <div className="stat-grid">
        <StatCard
          label="Open claims"
          value={buckets.OPEN ?? '—'}
          hint="Everything still live"
          icon="inbox"
          tone="violet"
          active={bucket === 'OPEN'}
          onClick={() => setBucket('OPEN')}
        />
        <StatCard
          label="Overdue"
          value={buckets.OVERDUE ?? '—'}
          hint="Past SLA, oldest first"
          icon="alert"
          tone="amber"
          active={bucket === 'OPEN' && sort === 'overdue'}
          onClick={() => {
            setBucket('OPEN')
            setSort('overdue')
          }}
        />
        <StatCard
          label="Needs decision"
          value={buckets.B ?? '—'}
          hint="Ops decision required"
          icon="shield"
          tone="violet"
          active={bucket === 'B'}
          onClick={() => setBucket('B')}
        />
        <StatCard
          label="Chasing docs"
          value={buckets.DOCS ?? '—'}
          hint="Waiting on the customer"
          icon="doc"
          tone="green"
          active={bucket === 'DOCS'}
          onClick={() => setBucket('DOCS')}
        />
      </div>

      <div className="queue-card">
        <div className="status-tabs">
          {BUCKET_TABS.map((tab) => {
            const meta = bucketMeta(tab)
            return (
              <button
                key={tab}
                type="button"
                className={`status-tab ${bucket === tab ? 'active' : ''}`}
                onClick={() => setBucket(tab)}
              >
                {tab === 'ALL' ? 'All claims' : `${meta.letter} — ${meta.label}`}
                <span>{tab === 'ALL' ? buckets.ALL ?? items.length : buckets[tab] ?? 0}</span>
              </button>
            )
          })}
        </div>

        <div className="bucket-head">
          <div>
            <strong>{bucketLabel(bucket)}</strong>
            <span className="muted">
              {current.hint} · {items.length} {items.length === 1 ? 'claim' : 'claims'}
            </span>
          </div>
          {bucket !== DEFAULT_BUCKET && (
            <button
              type="button"
              className="button ghost small"
              onClick={() => setBucket(DEFAULT_BUCKET)}
            >
              Back to open queue
            </button>
          )}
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
            <option value="overdue">Overdue first</option>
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
            title={
              bucket === 'ALL' ? 'No claims match these filters' : `Nothing in ${bucketLabel(bucket)}`
            }
            body={
              bucket === 'ALL'
                ? 'Try clearing the search or switching buckets.'
                : 'Other buckets may still have claims that need attention.'
            }
          />
        )}

        {items.length > 0 && (
          <div className="table-wrap">
            <table className="claims-table">
              <thead>
                <tr>
                  <th>Claim</th>
                  <th>Customer</th>
                  <th>Status &amp; flags</th>
                  <th>Why it's here</th>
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
                        <span className="muted">{claim.reg_no || '—'}</span>
                      </div>
                    </td>
                    <td>
                      <div className="cell-stack">
                        <StatusChip status={claim.status} />
                        {statusAge(claim) && (
                          <span className={`sla-age ${statusAge(claim).tone}`}>
                            {statusAge(claim).label}
                          </span>
                        )}
                        <FlagChips flags={claim.flags} limit={2} />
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
                    <td>
                      <div className="cell-stack">
                        {claim.overdue && <span className="overdue-chip">Overdue</span>}
                        <strong className="queue-reason">{claim.queue_reason || '—'}</strong>
                        <span className="muted">{formatDate(claim.incident_date)}</span>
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

function StatCard({ label, value, hint, icon, tone, onClick, active }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`stat-card ${tone ? `tone-${tone}` : ''} ${active ? 'active' : ''}`}
      aria-pressed={active}
    >
      <span className="stat-icon">
        <Icon name={icon} size={19} />
      </span>
      <div>
        <span className="stat-label">{label}</span>
        <strong className="stat-value">{value}</strong>
        {hint && <span className="stat-hint">{hint}</span>}
      </div>
    </button>
  )
}
