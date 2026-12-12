import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { formatDate, formatDateTime, money, ops } from '../api'
import {
  FlagChips,
  Icon,
  PayoutBreakdown,
  Spinner,
  StatusChip,
  bucketLabel,
  flagLabel,
  statusAge,
  statusLabel,
} from '../ui'

const CAUSE_LABELS = {
  collision: 'Collision',
  theft: 'Theft',
  fire: 'Fire',
  flood: 'Flood',
  natural_calamity: 'Natural calamity',
  mechanical_breakdown: 'Mechanical breakdown',
  electrical_breakdown: 'Electrical breakdown',
  wear_and_tear: 'Wear and tear',
}

const AMOUNT_STATUSES = ['APPROVED', 'FAST_TRACK_APPROVED', 'SETTLED']

export default function ClaimDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [claim, setClaim] = useState(null)
  const [meta, setMeta] = useState(null)
  const [error, setError] = useState('')
  const [flash, setFlash] = useState('')
  const [target, setTarget] = useState('')
  const [note, setNote] = useState('')
  const [amount, setAmount] = useState('')
  const [saving, setSaving] = useState(false)
  const [messages, setMessages] = useState([])
  const [messageBody, setMessageBody] = useState('')
  const [sendingMessage, setSendingMessage] = useState(false)
  const [nudging, setNudging] = useState(false)
  const [nextId, setNextId] = useState('')

  async function refresh() {
    const data = await ops(`/api/ops/claims/${id}`)
    setClaim(data)
    return data
  }

  useEffect(() => {
    setNextId('')
    Promise.all([
      refresh(),
      fetch('/api/meta').then((res) => res.json()).then(setMeta),
      ops(`/api/ops/claims/${id}/messages`)
        .then((res) => setMessages(res.items || []))
        .catch(() => {}),
    ]).catch((err) => setError(err.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  useEffect(() => {
    if (!flash) return undefined
    const timer = setTimeout(() => setFlash(''), 4000)
    return () => clearTimeout(timer)
  }, [flash])

  const requiredDocs = useMemo(() => {
    if (!meta || !claim) return []
    const type = meta.claim_types.find((item) => item.value === claim.claim_type)
    return type?.documents || []
  }, [meta, claim])

  async function applyStatus(event) {
    event.preventDefault()
    if (!target) {
      setError('Choose a status to move this claim to.')
      return
    }
    setSaving(true)
    setError('')
    try {
      const data = await ops(`/api/ops/claims/${id}`, {
        method: 'PATCH',
        body: {
          status: target,
          note: note || null,
          approved_amount_inr: amount === '' ? null : Number(amount),
        },
      })
      setClaim(data)
      setFlash(`Claim moved to ${statusLabel(target)}. The customer now sees this update.`)
      setTarget('')
      setNote('')
      setAmount('')
      ops('/api/ops/claims?bucket=OPEN&sort=overdue')
        .then((res) => {
          const next = (res.items || []).find(
            (item) => item.claim_id !== id && item.status !== 'CUSTOMER_CONFIRMATION_PENDING',
          )
          setNextId(next?.claim_id || '')
        })
        .catch(() => {})
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function sendMessage(event) {
    event.preventDefault()
    if (!messageBody.trim()) return
    setSendingMessage(true)
    setError('')
    try {
      const message = await ops(`/api/ops/claims/${id}/messages`, {
        method: 'POST',
        body: { body: messageBody },
      })
      setMessages((prev) => [...prev, message])
      setMessageBody('')
      setFlash('Message sent to the customer.')
    } catch (err) {
      setError(err.message)
    } finally {
      setSendingMessage(false)
    }
  }

  async function nudgeCustomer() {
    setNudging(true)
    setError('')
    try {
      const data = await ops(`/api/ops/claims/${id}/nudge`, { method: 'POST' })
      setClaim(data)
      const sent = data.reminders_sent ?? 1
      setFlash(`Reminder ${sent} of 3 sent to the customer.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setNudging(false)
    }
  }

  if (error && !claim) {
    return (
      <div className="page">
        <div className="error-box">{error}</div>
        <Link className="button ghost" to="/">
          Back to queue
        </Link>
      </div>
    )
  }

  if (!claim) {
    return (
      <div className="page loading-row">
        <Spinner /> Loading claim…
      </div>
    )
  }

  const allowed = claim.allowed_transitions || []
  const submitted = new Set((claim.documents || []).map((doc) => doc.doc_type))
  const declarations = claim.declarations || {}
  const payoutForAction = claim.approved_amount_inr ?? claim.estimated_payable_inr ?? 0
  const suggestions =
    {
      MANUAL_REVIEW: [
        { status: 'APPROVED', label: `Approve ${money(payoutForAction)}`, amount: true },
        { status: 'REJECT_RECOMMENDED', label: 'Recommend rejection' },
      ],
      SENIOR_REVIEW: [
        { status: 'APPROVED', label: `Approve ${money(payoutForAction)}`, amount: true },
        { status: 'MANUAL_REVIEW', label: 'Send back to review' },
      ],
      REJECT_RECOMMENDED: [
        { status: 'REJECTED', label: 'Confirm rejection' },
        { status: 'APPROVED', label: 'Approve instead', amount: true },
      ],
      SUBMITTED: [
        { status: 'MANUAL_REVIEW', label: 'Start review' },
        { status: 'APPROVED', label: `Approve ${money(payoutForAction)}`, amount: true },
      ],
    }[claim.status] || []
  const age = statusAge(claim)

  function choose(action) {
    setTarget(action.status)
    setAmount(action.amount ? String(payoutForAction) : '')
  }

  return (
    <div className="page">
      <button className="back-link" onClick={() => navigate('/')}>
        <Icon name="back" size={15} /> Claims queue
      </button>

      {flash && (
        <div className="toast">
          <Icon name="check" size={17} /> {flash}
        </div>
      )}

      {nextId && (
        <div className="next-claim-banner">
          <div>
            <strong>Decision saved.</strong>
            <p>The next open claim is ready when you are.</p>
          </div>
          <button type="button" className="button primary small" onClick={() => navigate(`/claims/${nextId}`)}>
            Next claim <Icon name="arrow" size={15} />
          </button>
        </div>
      )}

      <div className="ops-head">
        <div>
          <div className="title-row">
            <h1>{claim.claim_id}</h1>
            <StatusChip status={claim.status} />
            {claim.bucket && <span className="bucket-pill">{bucketLabel(claim.bucket)}</span>}
            {age && <span className={`sla-age ${age.tone}`}>{age.label}</span>}
            {claim.channel === 'api' && <span className="chan-pill">API</span>}
          </div>
          <p className="muted">
            {claim.claim_type_label} · filed {formatDateTime(claim.created_at)} · last changed{' '}
            {formatDateTime(claim.status_updated_at)}
          </p>
        </div>
        <div className="head-amount">
          <span className="muted">
            {claim.approved_amount_inr != null ? 'Approved amount' : 'Estimated payout'}
          </span>
          <strong>{money(claim.approved_amount_inr ?? claim.estimated_payable_inr)}</strong>
        </div>
      </div>

      {claim.status === 'CUSTOMER_CONFIRMATION_PENDING' && (
        <div className="waiting-banner">
          <Icon name="clock" size={16} />
          <span>
            Waiting on the customer to choose whether to go ahead with the payout or keep their
            no-claim bonus. Their choice updates this claim automatically.
          </span>
        </div>
      )}

      {error && <div className="error-box">{error}</div>}

      <div className="detail-grid">
        <div className="detail-col">
          <section className="panel">
            <div className="panel-head">
              <h2>Claim summary</h2>
              {claim.missing_documents?.length > 0 && (
                <span className="warn-chip">{claim.missing_documents.length} docs missing</span>
              )}
            </div>
            <div className="kv-grid">
              <div>
                <span>Policy</span>
                <strong>{claim.policy_no}</strong>
              </div>
              <div>
                <span>Customer</span>
                <strong>{claim.holder_first_name || '—'}</strong>
              </div>
              <div>
                <span>Vehicle</span>
                <strong>{claim.make_model || '—'}</strong>
              </div>
              <div>
                <span>Registration</span>
                <strong>{claim.reg_no || '—'}</strong>
              </div>
              <div>
                <span>Incident date</span>
                <strong>{formatDate(claim.incident_date)}</strong>
              </div>
              <div>
                <span>City</span>
                <strong>{claim.city || '—'}</strong>
              </div>
              <div>
                <span>Garage</span>
                <strong>
                  {claim.garage ? (
                    claim.garage.custom ? (
                      <>
                        {claim.garage.name}
                        <span className="inline-badge">Customer-provided</span>
                        <span className="out-badge">Out of network</span>
                      </>
                    ) : (
                      `${claim.garage.name} · ${claim.garage.city}`
                    )
                  ) : (
                    'Not selected'
                  )}
                </strong>
              </div>
              <div>
                <span>Channel</span>
                <strong>{claim.channel === 'api' ? 'API / contract' : 'Customer portal'}</strong>
              </div>
            </div>
            {claim.description && (
              <div className="desc-block">
                <span>Customer description</span>
                <p>{claim.description}</p>
              </div>
            )}
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>Triage</h2>
              <span className="bucket-pill">{bucketLabel(claim.bucket || 'B')}</span>
            </div>
            {(claim.flags || []).length === 0 ? (
              <p className="muted">No risk flags on this claim.</p>
            ) : (
              <ul className="flag-list">
                {claim.flags.map((flag) => (
                  <li key={flag}>
                    <span className="flag-chip">{flagLabel(flag)}</span>
                    <span className="muted">{flag}</span>
                  </li>
                ))}
              </ul>
            )}
            {claim.decision_rule && !['SEED', 'IMPORTED'].includes(claim.decision_rule) && (
              <div className="rule-line">
                <span>Why it is here</span>
                <strong>{claim.decision_rule}</strong>
                <p>{claim.decision_reason}</p>
              </div>
            )}
            {claim.duplicate_of && (
              <p className="muted small">
                Possible duplicate of{' '}
                <Link className="row-link" to={`/claims/${claim.duplicate_of}`}>
                  {claim.duplicate_of}
                </Link>
                .
              </p>
            )}
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>Documents</h2>
              <span className="muted small">
                {submitted.size} of {requiredDocs.length} on file
              </span>
            </div>
            <div className="doc-grid">
              {requiredDocs.map((doc) => {
                const present = submitted.has(doc.code)
                const docRow = (claim.documents || []).find((item) => item.doc_type === doc.code)
                const addedAfterFiling =
                  docRow?.uploaded_at &&
                  claim.created_at &&
                  docRow.uploaded_at > claim.created_at
                return (
                  <div className={`doc-cell ${present ? 'present' : ''}`} key={doc.code}>
                    <span className="doc-state">
                      {present ? <Icon name="check" size={15} /> : <Icon name="doc" size={15} />}
                    </span>
                    <span>
                      <strong>{doc.label}</strong>
                      <small>{present ? 'On file' : 'Missing'}</small>
                      {addedAfterFiling && <span className="added-tag">Added after filing</span>}
                      {present && docRow?.url && (
                        <a
                          className="doc-link"
                          href={docRow.url}
                          target="_blank"
                          rel="noreferrer"
                          onClick={(event) => event.stopPropagation()}
                        >
                          Open file
                        </a>
                      )}
                    </span>
                  </div>
                )
              })}
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>Declarations &amp; policy</h2>
            </div>
            <div className="decl-grid">
              <div className="decl-item ok">
                <span>Licence</span>
                <strong>{declarations.driver_had_valid_licence ? 'Valid' : 'Not valid'}</strong>
              </div>
              <div className={`decl-item ${declarations.alcohol_involved ? 'bad' : 'ok'}`}>
                <span>Alcohol / drugs</span>
                <strong>{declarations.alcohol_involved ? 'Involved' : 'None'}</strong>
              </div>
              <div className={`decl-item ${declarations.commercial_use ? 'bad' : 'ok'}`}>
                <span>Commercial use</span>
                <strong>{declarations.commercial_use ? 'Yes' : 'No'}</strong>
              </div>
              <div className="decl-item">
                <span>Reported cause</span>
                <strong>{CAUSE_LABELS[declarations.cause] || declarations.cause || '—'}</strong>
              </div>
            </div>
            {claim.policy && (
              <div className="kv-grid policy-grid">
                <div>
                  <span>IDV</span>
                  <strong>{money(claim.policy.idv_inr)}</strong>
                </div>
                <div>
                  <span>Policy period</span>
                  <strong>
                    {claim.policy.start_date} → {claim.policy.end_date}
                  </strong>
                </div>
                <div>
                  <span>Zero-dep add-on</span>
                  <strong>{claim.policy.zero_dep_addon ? 'Included' : 'Not included'}</strong>
                </div>
                <div>
                  <span>NCB</span>
                  <strong>
                    {claim.policy.ncb_percent}% · {money(claim.policy.base_od_premium_inr)} premium
                  </strong>
                </div>
              </div>
            )}
          </section>

          <EstimatePanel claim={claim} meta={meta} id={id} onSaved={setClaim} setError={setError} />

          <section className="panel">
            <div className="panel-head">
              <h2>Payout engine</h2>
            </div>
            <PayoutBreakdown payout={claim.payout} ncb={claim.ncb} />
            {claim.decision_rule && !['SEED', 'IMPORTED'].includes(claim.decision_rule) && (
              <div className="rule-line">
                <span>Decision rule</span>
                <strong>{claim.decision_rule}</strong>
                <p>{claim.decision_reason}</p>
              </div>
            )}
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>Messages</h2>
              <span className="muted small">Visible to the customer</span>
            </div>
            <div className="chat-thread ops-chat">
              {messages.length === 0 ? (
                <p className="muted chat-empty">No messages yet. Start the conversation.</p>
              ) : (
                messages.map((message) => (
                  <div
                    key={message.id}
                    className={`chat-bubble ${message.sender === 'ops' ? 'mine' : 'theirs'}`}
                  >
                    <span className="chat-meta">
                      {message.sender === 'ops' ? 'Ops' : 'Customer'} ·{' '}
                      {formatDateTime(message.created_at)}
                    </span>
                    <p>{message.body}</p>
                  </div>
                ))
              )}
            </div>
            <form className="chat-form" onSubmit={sendMessage}>
              <textarea
                rows={2}
                maxLength={2000}
                value={messageBody}
                onChange={(event) => setMessageBody(event.target.value)}
                placeholder="Reply to the customer…"
              />
              <button
                type="submit"
                className="button primary small"
                disabled={sendingMessage || !messageBody.trim()}
              >
                {sendingMessage ? 'Sending…' : 'Send'}
              </button>
            </form>
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>Activity</h2>
            </div>
            <ul className="audit">
              {(claim.audit || []).map((event) => (
                <li key={event.id}>
                  <span className="audit-dot" />
                  <div>
                    <strong>
                      {String(event.action).replaceAll('_', ' ').toLowerCase()}
                      {event.to_status ? ` → ${statusLabel(event.to_status)}` : ''}
                    </strong>
                    <span className="muted">
                      {event.actor} · {formatDateTime(event.created_at)}
                    </span>
                    {event.note && <p>{event.note}</p>}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside className="action-col">
          <section className="panel action-panel">
            <div className="panel-head">
              <h2>Take action</h2>
            </div>
            {claim.status === 'CUSTOMER_CONFIRMATION_PENDING' ? (
              <p className="muted">
                Waiting on the customer's choice between the payout and their no-claim bonus. Their
                answer updates this claim automatically — no action needed here.
              </p>
            ) : allowed.length === 0 ? (
              <p className="muted">This claim is in a terminal state. No further transitions.</p>
            ) : (
              <>
                {suggestions.length > 0 && (
                  <div className="next-actions">
                    <span className="muted small">Suggested next step</span>
                    <div className="quick-row">
                      {suggestions.map((action) => (
                        <button
                          key={action.status}
                          type="button"
                          className="quick-btn"
                          onClick={() => choose(action)}
                        >
                          {action.label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                <form onSubmit={applyStatus} className="action-form">
                  <label className="field">
                    <span>Move to</span>
                    <select value={target} onChange={(event) => setTarget(event.target.value)}>
                      <option value="">Choose next status…</option>
                      {allowed.map((status) => (
                        <option key={status} value={status}>
                          {statusLabel(status)}
                        </option>
                      ))}
                    </select>
                  </label>

                  {AMOUNT_STATUSES.includes(target) && (
                    <label className="field">
                      <span>Approved / settled amount (₹)</span>
                      <input
                        type="number"
                        min="0"
                        max={claim.estimated_payable_inr}
                        value={amount}
                        onChange={(event) => setAmount(event.target.value)}
                        placeholder={String(claim.estimated_payable_inr ?? 0)}
                      />
                      <small className="muted">
                        Capped at the estimated payout of {money(claim.estimated_payable_inr)}.
                      </small>
                    </label>
                  )}

                  <label className="field">
                    <span>
                      {target === 'REJECTED'
                        ? 'Rejection reason — the customer will see this (required)'
                        : 'Internal note — not shown to the customer (optional)'}
                    </span>
                    <textarea
                      rows={3}
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      placeholder={
                        target === 'REJECTED'
                          ? 'Explain in plain words why this claim is not covered…'
                          : 'Private note for the claims team…'
                      }
                    />
                  </label>

                  {target === 'REJECTED' && (
                    <div className="note-preview">
                      <span>The customer will be told:</span>
                      <strong>{note.trim() || 'Add a reason before confirming rejection.'}</strong>
                    </div>
                  )}

                  <button className="button primary wide" type="submit" disabled={saving || !target}>
                    {saving ? 'Saving…' : 'Apply status change'}
                  </button>

                  <p className="muted action-hint">
                    Customers see the new status instantly on their tracking page.
                  </p>
                </form>
              </>
            )}
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>Notifications</h2>
            </div>
            {(claim.notifications || []).length === 0 ? (
              <p className="muted">No notifications yet.</p>
            ) : (
              <ul className="notif-list">
                {claim.notifications.map((item, index) => (
                  <li key={index}>
                    <span className="notif-tag">{item.template}</span>
                    <span className="muted">{formatDateTime(item.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {(claim.missing_documents || []).length > 0 && (
            <section className="panel">
              <div className="panel-head">
                <h2>Missing documents</h2>
                <span className="muted small">{claim.reminders_sent || 0} of 3 reminders</span>
              </div>
              <ul className="missing-list">
                {claim.missing_documents.map((code) => (
                  <li key={code}>{meta?.doc_labels?.[code] || code}</li>
                ))}
              </ul>
              <button
                type="button"
                className="button ghost wide"
                onClick={nudgeCustomer}
                disabled={nudging || claim.status !== 'DOCS_PENDING' || (claim.reminders_sent || 0) >= 3}
              >
                {nudging ? 'Sending…' : 'Nudge customer for documents'}
              </button>
              {(claim.reminders_sent || 0) >= 3 && (
                <p className="muted small">
                  Three reminders sent. The SLA job will auto-close this claim after 15 days.
                </p>
              )}
            </section>
          )}
        </aside>
      </div>
    </div>
  )
}

function EstimatePanel({ claim, meta, id, onSaved, setError }) {
  const [editing, setEditing] = useState(false)
  const [lines, setLines] = useState([])
  const [saving, setSaving] = useState(false)

  const partTypes = useMemo(() => {
    if (!meta) return []
    if (claim.claim_type === 'theft') return ['total']
    return meta.part_types.filter((part) => part !== 'total')
  }, [meta, claim.claim_type])

  const current = claim.estimates || []
  const total = current.reduce((sum, line) => sum + Number(line.amount_inr || 0), 0)

  function startEdit() {
    setLines(
      current.length
        ? current.map((line) => ({ ...line }))
        : [{ item: '', part_type: partTypes[0] || 'labour', amount_inr: '' }],
    )
    setEditing(true)
  }

  function update(index, patch) {
    setLines((prev) => prev.map((line, i) => (i === index ? { ...line, ...patch } : line)))
  }

  async function save() {
    setSaving(true)
    setError('')
    try {
      const payload = lines
        .filter((line) => Number(line.amount_inr) > 0)
        .map((line) => ({
          item: line.item || '',
          part_type: line.part_type,
          amount_inr: Number(line.amount_inr),
        }))
      const data = await ops(`/api/ops/claims/${id}/estimate`, {
        method: 'POST',
        body: { lines: payload },
      })
      onSaved(data)
      setEditing(false)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Repair estimate</h2>
        {!editing && (
          <button className="button tiny ghost" type="button" onClick={startEdit}>
            {current.length ? 'Edit' : 'Add estimate'}
          </button>
        )}
      </div>

      {!editing && (
        <>
          {current.length === 0 ? (
            <p className="muted">No estimate lines on file.</p>
          ) : (
            <div className="est-table">
              {current.map((line, index) => (
                <div className="est-line" key={index}>
                  <span className="part-tag">{line.part_type}</span>
                  <span className="est-name">{line.item || line.part_type}</span>
                  <strong>{money(line.amount_inr)}</strong>
                </div>
              ))}
              <div className="est-line total">
                <span className="est-name">Total</span>
                <strong>{money(total)}</strong>
              </div>
            </div>
          )}
        </>
      )}

      {editing && (
        <div className="est-editor">
          {lines.map((line, index) => (
            <div className="est-edit-row" key={index}>
              <input
                placeholder="Item"
                value={line.item}
                onChange={(event) => update(index, { item: event.target.value })}
              />
              <select
                value={line.part_type}
                onChange={(event) => update(index, { part_type: event.target.value })}
              >
                {partTypes.map((part) => (
                  <option key={part} value={part}>
                    {part}
                  </option>
                ))}
              </select>
              <input
                type="number"
                min="0"
                placeholder="₹"
                value={line.amount_inr}
                onChange={(event) => update(index, { amount_inr: event.target.value })}
              />
              <button
                type="button"
                className="linkish"
                onClick={() => setLines((prev) => prev.filter((_, i) => i !== index))}
              >
                ×
              </button>
            </div>
          ))}
          <div className="button-row">
            <button
              type="button"
              className="button tiny ghost"
              onClick={() =>
                setLines((prev) => [
                  ...prev,
                  { item: '', part_type: partTypes[0] || 'labour', amount_inr: '' },
                ])
              }
            >
              + Line
            </button>
            <button type="button" className="button tiny ghost" onClick={() => setEditing(false)}>
              Cancel
            </button>
            <button type="button" className="button primary tiny" onClick={save} disabled={saving}>
              {saving ? 'Saving…' : 'Save estimate'}
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
