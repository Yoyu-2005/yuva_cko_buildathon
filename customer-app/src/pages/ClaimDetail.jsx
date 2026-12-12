import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, formatDate, formatDateTime, getToken, money } from '../api'
import { Breakdown, Icon, Spinner, StatusChip } from '../ui'

const CLOSED = ['REJECTED', 'SETTLED', 'AUTO_CLOSED', 'WITHDRAWN']
const ESTIMATE_LOCKED = ['FAST_TRACK_APPROVED', 'APPROVED', 'SETTLED', 'REJECTED', 'AUTO_CLOSED', 'WITHDRAWN']

const COMMON_PARTS = [
  { label: 'Bumper', part_type: 'plastic' },
  { label: 'Door', part_type: 'metal' },
  { label: 'Windshield', part_type: 'glass' },
  { label: 'Headlight', part_type: 'plastic' },
  { label: 'Fender', part_type: 'metal' },
  { label: 'Paint', part_type: 'paint' },
  { label: 'Labour', part_type: 'labour' },
]

const STATUS_SENTENCES = {
  SUBMITTED: 'Filed and waiting for a claims specialist',
  DOCS_PENDING: 'Waiting for documents from you',
  MANUAL_REVIEW: 'A claims specialist started reviewing',
  SENIOR_REVIEW: 'Sent for a senior review',
  CUSTOMER_CONFIRMATION_PENDING: 'We asked you to choose between the payout and your bonus',
  FAST_TRACK_APPROVED: 'Approved',
  APPROVED: 'Approved',
  REJECTED: 'Not covered',
  SETTLED: 'Settled and paid',
  AUTO_CLOSED: 'Closed because documents did not arrive',
  WITHDRAWN: 'Withdrawn by you',
}

function stageIndex(status) {
  if (status === 'SETTLED') return 3
  if (['FAST_TRACK_APPROVED', 'APPROVED', 'REJECTED', 'AUTO_CLOSED', 'WITHDRAWN'].includes(status))
    return 2
  if (
    ['MANUAL_REVIEW', 'SENIOR_REVIEW', 'REJECT_RECOMMENDED', 'CUSTOMER_CONFIRMATION_PENDING'].includes(
      status,
    )
  ) {
    return 1
  }
  return 0
}

const STAGES = ['Filed', 'In review', 'Decision', 'Settled']

export default function ClaimDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const [search] = useSearchParams()
  const [claim, setClaim] = useState(null)
  const [meta, setMeta] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [justFiled, setJustFiled] = useState(search.get('filed') === '1')
  const [uploadFailures, setUploadFailures] = useState(location.state?.uploadFailures || [])
  const [messages, setMessages] = useState([])
  const [messageBody, setMessageBody] = useState('')
  const [sendingMessage, setSendingMessage] = useState(false)
  const [confirmWithdraw, setConfirmWithdraw] = useState(false)
  const [withdrawing, setWithdrawing] = useState(false)
  const [decisionBusy, setDecisionBusy] = useState('')
  const [reminderBusy, setReminderBusy] = useState(false)

  async function refresh() {
    const data = await api(`/api/customer/claims/${id}`)
    setClaim(data)
    return data
  }

  useEffect(() => {
    if (!getToken()) {
      navigate('/', { replace: true })
      return
    }
    Promise.all([
      refresh(),
      api('/api/meta').then((res) => setMeta(res)),
      api(`/api/customer/claims/${id}/messages`)
        .then((res) => setMessages(res.items || []))
        .catch(() => {}),
    ]).catch((err) => {
      setError(err.message)
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, navigate])

  // Keep the tracking page live: ops replies and status changes appear within
  // 15 seconds without the customer reloading.
  useEffect(() => {
    if (!getToken()) return undefined
    const timer = setInterval(() => {
      refresh().catch(() => {})
      api(`/api/customer/claims/${id}/messages`)
        .then((res) => setMessages(res.items || []))
        .catch(() => {})
    }, 15000)
    return () => clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  const requiredDocs = useMemo(() => {
    if (!meta || !claim) return []
    const type = meta.claim_types.find((item) => item.value === claim.claim_type)
    return type?.documents || []
  }, [meta, claim])

  async function upload(docCode, file) {
    if (!file) return
    setBusy(docCode)
    setError('')
    setUploadFailures([])
    try {
      const data = new FormData()
      data.append('doc_type', docCode)
      data.append('file', file)
      await api(`/api/customer/claims/${id}/documents/upload`, { method: 'POST', form: data })
      await refresh()
    } catch (err) {
      setError(`${file.name}: ${err.message}`)
    } finally {
      setBusy('')
    }
  }

  async function markReady(docCode) {
    setBusy(docCode)
    setError('')
    try {
      await api(`/api/customer/claims/${id}/documents`, {
        method: 'POST',
        body: { doc_type: docCode },
      })
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  async function sendMessage(event) {
    event.preventDefault()
    if (!messageBody.trim()) return
    setSendingMessage(true)
    setError('')
    try {
      const message = await api(`/api/customer/claims/${id}/messages`, {
        method: 'POST',
        body: { body: messageBody },
      })
      setMessages((prev) => [...prev, message])
      setMessageBody('')
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setSendingMessage(false)
    }
  }

  async function withdrawClaim() {
    setWithdrawing(true)
    setError('')
    try {
      const data = await api(`/api/customer/claims/${id}/withdraw`, { method: 'POST' })
      setClaim(data)
      setConfirmWithdraw(false)
    } catch (err) {
      setError(err.message)
    } finally {
      setWithdrawing(false)
    }
  }

  async function decide(choice) {
    setDecisionBusy(choice)
    setError('')
    try {
      const data = await api(`/api/customer/claims/${id}/decision`, {
        method: 'POST',
        body: { choice },
      })
      setClaim(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setDecisionBusy('')
    }
  }

  async function setRenewalReminder(optIn) {
    setReminderBusy(true)
    setError('')
    try {
      await api(`/api/customer/claims/${id}/renewal-reminder`, {
        method: 'POST',
        body: { opt_in: optIn },
      })
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setReminderBusy(false)
    }
  }

  if (error && !claim) {
    return (
      <div className="container narrow">
        <div className="error-box">{error}</div>
        <Link className="button ghost" to="/claims">
          Back to my claims
        </Link>
      </div>
    )
  }

  if (!claim) {
    return (
      <div className="container narrow center pad">
        <Spinner />
        <p className="muted">Loading your claim…</p>
      </div>
    )
  }

  const stage = stageIndex(claim.status)
  const closed = CLOSED.includes(claim.status)
  const amount = claim.approved_amount_inr ?? claim.estimated_payable_inr
  const presentDocs = new Set((claim.documents || []).map((doc) => doc.doc_type))
  const policyEnd = claim.policy?.end_date
  let renewalDays = null
  if (policyEnd) {
    const end = new Date(`${policyEnd}T00:00:00`)
    const todayDate = new Date()
    todayDate.setHours(0, 0, 0, 0)
    renewalDays = Math.ceil((end.getTime() - todayDate.getTime()) / 86400000)
  }
  const renewingSoon = renewalDays !== null && renewalDays >= 0 && renewalDays <= 30
  const hasEstimate =
    claim.claim_type === 'theft' ||
    (claim.estimates || []).length > 0 ||
    Number(claim.payout?.gross_estimate_inr || 0) > 0

  return (
    <div className="container detail">
      {justFiled && (
        <div className="success-banner">
          <span className="success-icon">
            <Icon name="check" size={20} />
          </span>
          <div>
            <strong>Claim filed. We're on it.</strong>
            <p>{claim.next_step}</p>
          </div>
          <button className="linkish" onClick={() => setJustFiled(false)}>
            Dismiss
          </button>
        </div>
      )}

      {uploadFailures.length > 0 && (
        <div className="error-box">
          <strong>Your claim was filed, but some files didn't upload:</strong>
          <ul>
            {uploadFailures.map((failure) => (
              <li key={failure}>{failure}</li>
            ))}
          </ul>
          <button className="linkish" onClick={() => setUploadFailures([])}>
            Dismiss
          </button>
        </div>
      )}

      <div className="detail-head">
        <div>
          <Link className="back-link" to="/claims">
            <Icon name="back" size={16} /> All claims
          </Link>
          <div className="detail-title">
            <h1>{claim.claim_id}</h1>
            <StatusChip status={claim.status} />
          </div>
          <p className="muted">
            {claim.claim_type_label} · {formatDate(claim.incident_date)} ·{' '}
            {claim.garage?.name || 'No garage selected'}
          </p>
        </div>
        <div className="detail-amount">
          <span className="muted">{claim.status === 'SETTLED' ? 'Settled amount' : 'Estimated payout'}</span>
          <strong>{hasEstimate ? money(amount) : 'To be worked out'}</strong>
        </div>
      </div>

      <section className="card updates-card">
        <div className="card-head">
          <div>
            <span className="eyebrow">Updates</span>
            <h2>What's happened so far</h2>
            <p className="muted">
              {(claim.notifications || []).length > 0
                ? 'Newest first.'
                : 'Nothing yet — we’ll post here when your claim moves.'}
            </p>
          </div>
        </div>
        {(claim.notifications || []).length > 0 && (
          <ul className="updates-list">
            {claim.notifications.map((item, index) => (
              <li key={item.id || index}>
                <span className="update-dot" />
                <div>
                  <strong>{item.text || 'Your claim was updated'}</strong>
                  <span className="muted">{formatDateTime(item.created_at)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ol className="flow">
        {STAGES.map((label, index) => (
          <li
            key={label}
            className={index < stage ? 'done' : index === stage ? 'current' : ''}
          >
            <span className="flow-dot">
              {index < stage ? <Icon name="check" size={13} /> : index + 1}
            </span>
            <span>{label}</span>
          </li>
        ))}
      </ol>

      <div className="next-banner tone-amber">
        <div className="next-icon">
          <Icon name={claim.status === 'DOCS_PENDING' ? 'doc' : 'info'} size={20} />
        </div>
        <div>
          <strong>What's next</strong>
          <p>{claim.next_step}</p>
        </div>
      </div>

      {claim.status === 'REJECTED' && (
        <div className="next-banner tone-red">
          <div className="next-icon">
            <Icon name="info" size={20} />
          </div>
          <div>
            <strong>Why this claim isn't covered</strong>
            <p>
              {claim.rejection_reason ||
                'Our claims team marked this claim as not covered. Contact us and we can explain the decision.'}
            </p>
          </div>
        </div>
      )}

      {claim.status === 'CUSTOMER_CONFIRMATION_PENDING' && (
        <section className="card decision-card">
          <div className="card-head">
            <div>
              <span className="eyebrow">Your decision</span>
              <h2>Go ahead with the claim, or keep your bonus?</h2>
              <p className="muted">
                The payout is lower than the no-claim bonus you'd give up. Both options are shown
                side by side — nothing happens until you choose.
              </p>
            </div>
          </div>
          <div className="decision-grid">
            <div className="decision-option">
              <span className="muted">If you go ahead</span>
              <strong>{money(claim.estimated_payable_inr)}</strong>
              <small>paid to you for this claim</small>
              <button
                type="button"
                className="button primary"
                onClick={() => decide('PROCEED')}
                disabled={Boolean(decisionBusy)}
              >
                {decisionBusy === 'PROCEED' ? 'Continuing…' : 'Go ahead with my claim'}
              </button>
            </div>
            <div className="decision-option keep">
              <span className="muted">If you keep your bonus</span>
              <strong>{money(claim.ncb?.at_stake_inr || 0)}</strong>
              <small>no-claim bonus kept at renewal</small>
              <button
                type="button"
                className="button ghost"
                onClick={() => decide('KEEP_BONUS')}
                disabled={Boolean(decisionBusy)}
              >
                {decisionBusy === 'KEEP_BONUS' ? 'Withdrawing…' : 'Keep my bonus'}
              </button>
            </div>
          </div>
        </section>
      )}

      {renewingSoon && !closed && claim.policy?.zero_dep_addon === false && (
        <div className="next-banner tone-blue renewal-banner">
          <div className="next-icon">
            <Icon name="spark" size={20} />
          </div>
          <div>
            <strong>Your policy renews soon</strong>
            <p>
              Cover ends {formatDate(policyEnd)}. Ask us about adding zero-dep cover before the
              renewal so future repairs are paid in full.
            </p>
          </div>
        </div>
      )}

      {error && <div className="error-box">{error}</div>}

      <div className="detail-grid">
        <div className="detail-main">
          <section className="card">
            <div className="card-head">
              <div>
                <h2>Documents</h2>
                <p className="muted">Only the documents needed for this claim type are shown.</p>
              </div>
              <span className="progress-pill">
                {presentDocs.size}/{requiredDocs.length || '—'} ready
              </span>
            </div>
            <div className="doc-list">
              {requiredDocs.map((doc) => {
                const uploaded = (claim.documents || []).find((item) => item.doc_type === doc.code)
                const isBusy = busy === doc.code
                const addedAfterFiling =
                  uploaded?.uploaded_at &&
                  claim.created_at &&
                  uploaded.uploaded_at > claim.created_at
                return (
                  <div className={`doc-row ${uploaded ? 'has' : ''}`} key={doc.code}>
                    <span className="doc-icon">
                      <Icon name={uploaded ? 'check' : 'doc'} size={18} />
                    </span>
                    <div className="doc-main">
                      <strong>{doc.label}</strong>
                      <span className="muted">
                        {uploaded?.file_name
                          ? uploaded.file_name
                          : uploaded
                            ? 'Marked ready'
                            : 'Needed for this claim'}
                      </span>
                      {addedAfterFiling && <span className="added-tag">Added after filing</span>}
                    </div>
                    {!closed && !uploaded && (
                      <div className="doc-actions">
                        <label className={`button tiny soft`}>
                          {isBusy ? 'Uploading…' : 'Add document'}
                          <input
                            type="file"
                            accept=".jpg,.jpeg,.png,.pdf"
                            hidden
                            disabled={isBusy}
                            onChange={(event) => {
                              upload(doc.code, event.target.files?.[0])
                              event.target.value = ''
                            }}
                          />
                        </label>
                        <button
                          type="button"
                          className="button tiny ghost"
                          disabled={isBusy}
                          onClick={() => markReady(doc.code)}
                        >
                          I have it
                        </button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </section>

          <EstimateCard
            claim={claim}
            meta={meta}
            id={id}
            closed={closed}
            onSaved={refresh}
            setError={setError}
          />

          <section className="card chat-card">
            <div className="card-head">
              <div>
                <h2>Message the claims team</h2>
                <p className="muted">Typically replies within a few hours.</p>
              </div>
            </div>
            <div className="chat-thread">
              {messages.length === 0 ? (
                <p className="muted chat-empty">
                  No messages yet. Ask us anything about this claim.
                </p>
              ) : (
                messages.map((message) => (
                  <div
                    key={message.id}
                    className={`chat-bubble ${message.sender === 'customer' ? 'mine' : 'theirs'}`}
                  >
                    <span className="chat-meta">
                      {message.sender === 'customer' ? 'You' : 'Claims team'} ·{' '}
                      {formatDateTime(message.created_at)}
                    </span>
                    <p>{message.body}</p>
                  </div>
                ))
              )}
            </div>
            {!closed && (
              <form className="chat-form" onSubmit={sendMessage}>
                <textarea
                  rows={2}
                  maxLength={2000}
                  value={messageBody}
                  onChange={(event) => setMessageBody(event.target.value)}
                  placeholder="Type your message…"
                />
                <button
                  type="submit"
                  className="button primary small"
                  disabled={sendingMessage || !messageBody.trim()}
                >
                  {sendingMessage ? 'Sending…' : 'Send'}
                </button>
              </form>
            )}
          </section>

          <section className="card">
            <h2>Activity</h2>
            <ul className="timeline">
              {(claim.audit || []).map((event) => (
                <li key={event.id}>
                  <span className="timeline-dot" />
                  <div>
                    <strong>{describeEvent(event)}</strong>
                    <span className="muted">{formatDateTime(event.created_at)}</span>
                    {event.note && <p className="muted">{event.note}</p>}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside className="detail-side">
          <div className="card payout-card">
            <h2>Payout preview</h2>
            {claim.payout && hasEstimate ? (
              <Breakdown
                payout={claim.payout}
                ncb={claim.ncb}
                compact
                policy={claim.policy}
                claimType={claim.claim_type}
                claimId={id}
                renewalReminder={claim.renewal_reminder}
                onRenewalReminder={setRenewalReminder}
              />
            ) : (
              <p className="muted">
                We'll work out your amount once the repair estimate is in. You can add it above.
              </p>
            )}
          </div>

          <div className="card">
            <h2>Claim details</h2>
            <dl className="facts">
              <div>
                <dt>Policy</dt>
                <dd>{claim.policy_no}</dd>
              </div>
              <div>
                <dt>Vehicle</dt>
                <dd>{claim.make_model || claim.policy?.vehicle?.make_model || '—'}</dd>
              </div>
              <div>
                <dt>Registration</dt>
                <dd>{claim.reg_no || claim.policy?.vehicle?.reg_no || '—'}</dd>
              </div>
              <div>
                <dt>Incident date</dt>
                <dd>{formatDate(claim.incident_date)}</dd>
              </div>
              <div>
                <dt>Reported</dt>
                <dd>{formatDateTime(claim.reported_at)}</dd>
              </div>
              {claim.garage && (
                <div>
                  <dt>Garage</dt>
                  <dd>
                    {claim.garage.name}
                    {claim.garage.city ? <span className="muted"> · {claim.garage.city}</span> : null}
                    {claim.garage.custom && <span className="added-tag">Out of network</span>}
                  </dd>
                </div>
              )}
            </dl>
            {claim.description && (
              <div className="desc-box">
                <span className="muted">What you told us</span>
                <p>{claim.description}</p>
              </div>
            )}
          </div>

          {claim.withdrawable && (
            <div className="card withdraw-card">
              <h2>Withdraw this claim</h2>
              <p className="muted">
                If you no longer want to claim, you can withdraw before settlement and keep your
                no-claim bonus.
              </p>
              <button
                type="button"
                className="button ghost small"
                onClick={() => setConfirmWithdraw(true)}
              >
                Withdraw claim
              </button>
            </div>
          )}

          <div className="help-card">
            <Icon name="info" size={18} />
            <div>
              <strong>Questions about this claim?</strong>
              <p>
                Quote <strong>{claim.claim_id}</strong> and email{' '}
                <a href="mailto:support@claimdesk.example">support@claimdesk.example</a>.
              </p>
            </div>
          </div>
        </aside>
      </div>

      {confirmWithdraw && (
        <div className="modal-backdrop" role="dialog" aria-modal="true">
          <div className="modal-card">
            <span className="eyebrow">Withdraw claim</span>
            <h2>Withdraw this claim?</h2>
            <div className="withdraw-compare">
              <div>
                <span className="muted">You give up</span>
                <strong>{money(amount)}</strong>
                <small>estimated payout</small>
              </div>
              <div>
                <span className="muted">You keep</span>
                <strong>{money(claim.ncb?.at_stake_inr || 0)}</strong>
                <small>no-claim bonus at renewal</small>
              </div>
            </div>
            <p className="muted">
              You'd give up {money(amount)} but keep your{' '}
              {money(claim.ncb?.at_stake_inr || 0)} no-claim bonus at renewal. This cannot be
              undone.
            </p>
            <div className="button-row">
              <button
                type="button"
                className="button ghost"
                onClick={() => setConfirmWithdraw(false)}
                disabled={withdrawing}
              >
                Keep claim
              </button>
              <button
                type="button"
                className="button primary"
                onClick={withdrawClaim}
                disabled={withdrawing}
              >
                {withdrawing ? 'Withdrawing…' : 'Yes, withdraw'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function describeEvent(event) {
  if (event.action === 'STATUS_CHANGED') {
    return STATUS_SENTENCES[event.to_status] || 'Your claim moved to a new stage'
  }
  const map = {
    CLAIM_FILED: 'You filed this claim',
    DOCUMENT_ADDED: 'A document was added to your claim',
    ESTIMATE_UPDATED: 'The repair estimate was updated',
    CLAIM_WITHDRAWN: 'You withdrew this claim',
    MESSAGE_SENT: 'A message was added to this claim',
    REMINDER_SENT: 'We reminded you about a missing document',
    RENEWAL_REMINDER_SET: 'You asked to be reminded about zero-dep cover',
    RENEWAL_REMINDER_DISMISSED: 'You dismissed the zero-dep reminder',
  }
  return map[event.action] || 'Your claim was updated'
}

function EstimateCard({ claim, id, closed, onSaved, setError }) {
  const [editing, setEditing] = useState(false)
  const [lines, setLines] = useState([])
  const [saving, setSaving] = useState(false)

  const current = claim.estimates || []
  const total = current.reduce((sum, line) => sum + Number(line.amount_inr || 0), 0)
  const theft = claim.claim_type === 'theft'
  const locked = closed || ESTIMATE_LOCKED.includes(claim.status)

  function startEdit() {
    setLines(
      current.length > 0
        ? current.map((line) => ({ ...line }))
        : [{ item: '', part_type: 'labour', amount_inr: '' }],
    )
    setEditing(true)
  }

  function update(index, patch) {
    setLines((prev) => prev.map((line, i) => (i === index ? { ...line, ...patch } : line)))
  }

  function addPart(part) {
    setLines((prev) => [...prev, { item: part.label, part_type: part.part_type, amount_inr: '' }])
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
      await api(`/api/customer/claims/${id}/estimate`, {
        method: 'POST',
        body: { lines: payload },
      })
      setEditing(false)
      await onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  if (theft) {
    return (
      <section className="card">
        <div className="card-head">
          <div>
            <h2>How a theft claim is paid</h2>
            <p className="muted">
              There are no repair items to list. We settle at your insured value minus the ₹1,000
              compulsory deductible.
            </p>
          </div>
        </div>
        <div className="theft-payout">
          <span className="muted">Insured value</span>
          <strong>{money(claim.policy?.idv_inr || 0)}</strong>
          <span className="muted">Compulsory deductible</span>
          <strong>− {money(1000)}</strong>
          <span>Estimated payout</span>
          <strong className="theft-total">
            {money(Math.max(0, (claim.policy?.idv_inr || 0) - 1000))}
          </strong>
        </div>
      </section>
    )
  }

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>Repair estimate</h2>
          <p className="muted">
            {locked
              ? 'Your claim has been decided, so the estimate is locked.'
              : current.length === 0
                ? "No estimate yet. We'll work out your amount once it's in."
                : `${current.length} item${current.length === 1 ? '' : 's'} · ${money(total)}`}
          </p>
        </div>
        {!locked && !editing && (
          <button type="button" className="button ghost small" onClick={startEdit}>
            {current.length === 0 ? 'Add estimate' : 'Edit'}
          </button>
        )}
      </div>

      {!editing && current.length > 0 && (
        <div className="estimate-view">
          {current.map((line, index) => (
            <div className="estimate-line" key={index}>
              <span className="estimate-name">{line.item || 'Repair item'}</span>
              <strong>{money(line.amount_inr)}</strong>
            </div>
          ))}
          <div className="estimate-line total">
            <span className="estimate-name">Total estimate</span>
            <strong>{money(total)}</strong>
          </div>
        </div>
      )}

      {editing && (
        <div className="estimate-editor">
          <div className="part-picker">
            {COMMON_PARTS.map((part) => (
              <button
                key={part.label}
                type="button"
                className="chip-button"
                onClick={() => addPart(part)}
              >
                + {part.label}
              </button>
            ))}
          </div>
          {lines.map((line, index) => (
            <div className="est-row" key={index}>
              <input
                placeholder="Part or work"
                value={line.item}
                onChange={(event) => update(index, { item: event.target.value })}
              />
              <input
                type="number"
                min="0"
                placeholder="₹ amount"
                value={line.amount_inr}
                onChange={(event) => update(index, { amount_inr: event.target.value })}
              />
              <button
                type="button"
                className="linkish"
                onClick={() => setLines((prev) => prev.filter((_, i) => i !== index))}
              >
                Remove
              </button>
            </div>
          ))}
          <div className="button-row">
            <button
              type="button"
              className="button ghost small"
              onClick={() => setLines((prev) => [...prev, { item: '', part_type: 'labour', amount_inr: '' }])}
            >
              + Add another item
            </button>
            <button type="button" className="button soft small" onClick={() => setEditing(false)}>
              Cancel
            </button>
            <button type="button" className="button primary small" onClick={save} disabled={saving}>
              {saving ? 'Saving…' : 'Save estimate'}
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
