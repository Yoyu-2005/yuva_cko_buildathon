import { useEffect, useMemo, useState } from 'react'
import { formatDate, formatDateTime, money, ops } from '../api'
import { EmptyState, Icon, Spinner } from '../ui'

const STATES = {
  NEW: { label: 'New', tone: 'amber' },
  REVIEWED: { label: 'Reviewed', tone: 'blue' },
  CLOSED_FOR_RECORD: { label: 'Closed for record', tone: 'grey' },
}

const REASON_LABELS = {
  POLICY_INACTIVE: 'Policy inactive',
  EXCLUSION: 'Policy exclusion',
  NOT_ELIGIBLE: 'Not eligible',
}

const CAUSE_LABELS = {
  collision: 'Collision',
  theft: 'Theft',
  fire: 'Fire',
  flood: 'Flood or water damage',
  natural_calamity: 'Natural calamity',
  mechanical_breakdown: 'Mechanical breakdown',
  electrical_breakdown: 'Electrical breakdown',
  wear_and_tear: 'Wear and tear',
  other: 'Other',
}

const DOC_LABELS = {
  RC: 'Registration certificate',
  DRIVING_LICENCE: 'Driving licence',
  REPAIR_ESTIMATE: 'Repair estimate',
  PHOTOS: 'Photos of damage',
  FIR: 'Police FIR',
  BOTH_KEYS: 'Both keys',
  GLASS_PHOTOS: 'Glass photos',
}

export default function Intakes() {
  const [items, setItems] = useState(null)
  const [filter, setFilter] = useState('ALL')
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    ops('/api/ops/intakes')
      .then((res) => setItems(res.items || []))
      .catch((err) => setError(err.message))
  }, [])

  const counts = useMemo(() => {
    const base = { ALL: items?.length || 0 }
    for (const state of Object.keys(STATES)) {
      base[state] = (items || []).filter((item) => item.ops_state === state).length
    }
    return base
  }, [items])

  const visible = (items || []).filter(
    (item) => filter === 'ALL' || item.ops_state === filter,
  )

  function onUpdated(updated) {
    setItems((prev) => prev.map((item) => (item.intake_id === updated.intake_id ? updated : item)))
    setSelected(updated)
  }

  return (
    <div className="page">
      <div className="ops-head">
        <div>
          <span className="eyebrow">Documentation only</span>
          <h1>Invalid intakes</h1>
          <p className="muted">
            Attempts that failed the intake guardrail. These never enter the claims queue — they're
            kept for audit and follow-up.
          </p>
        </div>
      </div>

      <div className="queue-card">
        <div className="status-tabs">
          {['ALL', 'NEW', 'REVIEWED', 'CLOSED_FOR_RECORD'].map((state) => (
            <button
              key={state}
              type="button"
              className={`status-tab ${filter === state ? 'active' : ''}`}
              onClick={() => setFilter(state)}
            >
              {state === 'ALL' ? 'All intakes' : STATES[state].label}
              <span>{counts[state] || 0}</span>
            </button>
          ))}
        </div>

        {error && <div className="error-box">{error}</div>}

        {items === null && (
          <div className="loading-row">
            <Spinner /> Loading intakes…
          </div>
        )}

        {items !== null && visible.length === 0 && (
          <EmptyState
            title="No invalid intakes here"
            body="When someone tries to file a claim the policy can't cover, it will be recorded here."
          />
        )}

        {visible.length > 0 && (
          <div className="table-wrap">
            <table className="claims-table">
              <thead>
                <tr>
                  <th>Intake</th>
                  <th>Policy / vehicle</th>
                  <th>Claim type</th>
                  <th>Reason</th>
                  <th>State</th>
                  <th>Logged</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {visible.map((item) => {
                  const meta = STATES[item.ops_state] || STATES.NEW
                  return (
                    <tr key={item.intake_id} onClick={() => setSelected(item)}>
                      <td>
                        <div className="cell-stack">
                          <strong>{item.intake_id}</strong>
                          <span className="muted">{formatDate(item.incident_date)}</span>
                        </div>
                      </td>
                      <td>
                        <div className="cell-stack">
                          <strong>{item.policy_no}</strong>
                          <span className="muted">{item.reg_no}</span>
                        </div>
                      </td>
                      <td>
                        <div className="cell-stack">
                          <strong>{item.claim_type_label}</strong>
                          <span className="muted">
                            {money(item.payload?.estimate?.reduce((sum, line) => sum + line.amount_inr, 0))}
                          </span>
                        </div>
                      </td>
                      <td>
                        <div className="cell-stack">
                          <span className={`reason-code ${item.reason_code.toLowerCase()}`}>
                            {REASON_LABELS[item.reason_code] || item.reason_code}
                          </span>
                          <span className="muted clamp">{item.reason_text}</span>
                        </div>
                      </td>
                      <td>
                        <span className={`chip chip-${meta.tone}`}>
                          <span className="chip-dot" />
                          {meta.label}
                        </span>
                      </td>
                      <td className="muted">{formatDateTime(item.created_at)}</td>
                      <td className="row-arrow">
                        <Icon name="arrow" size={16} />
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selected && (
        <IntakeDrawer
          intake={selected}
          onClose={() => setSelected(null)}
          onUpdated={onUpdated}
        />
      )}
    </div>
  )
}

function IntakeDrawer({ intake, onClose, onUpdated }) {
  const [state, setState] = useState(intake.ops_state)
  const [note, setNote] = useState(intake.ops_note || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const declarations = intake.declarations || {}
  const payload = intake.payload || {}

  async function save() {
    setSaving(true)
    setError('')
    try {
      const data = await ops(`/api/ops/intakes/${intake.intake_id}`, {
        method: 'PATCH',
        body: { ops_state: state, ops_note: note || null },
      })
      onUpdated(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="drawer-overlay" onClick={onClose}>
      <aside className="drawer" onClick={(event) => event.stopPropagation()}>
        <div className="drawer-head">
          <div>
            <span className="eyebrow">Invalid intake</span>
            <h2>{intake.intake_id}</h2>
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            ✕
          </button>
        </div>

        <div className={`reason-banner ${intake.reason_code.toLowerCase()}`}>
          <strong>{REASON_LABELS[intake.reason_code] || intake.reason_code}</strong>
          <p>{intake.reason_text}</p>
        </div>

        <div className="drawer-section">
          <h3>At a glance</h3>
          <dl className="facts">
            <div>
              <dt>Policy</dt>
              <dd>{intake.policy_no}</dd>
            </div>
            <div>
              <dt>Registration</dt>
              <dd>{intake.reg_no}</dd>
            </div>
            <div>
              <dt>Claim type</dt>
              <dd>{intake.claim_type_label}</dd>
            </div>
            <div>
              <dt>Incident date</dt>
              <dd>{formatDate(intake.incident_date)}</dd>
            </div>
            <div>
              <dt>Reported at</dt>
              <dd>{formatDateTime(intake.reported_at)}</dd>
            </div>
            <div>
              <dt>Logged at</dt>
              <dd>{formatDateTime(intake.created_at)}</dd>
            </div>
            <div>
              <dt>Garage</dt>
              <dd>{intake.garage?.name || payload.garage?.name || 'Not selected'}</dd>
            </div>
          </dl>
        </div>

        {intake.description && (
          <div className="drawer-section">
            <h3>Description</h3>
            <p className="drawer-text">{intake.description}</p>
          </div>
        )}

        <div className="drawer-section">
          <h3>Declarations</h3>
          <div className="decl-grid">
            <div className={`decl-item ${declarations.driver_had_valid_licence === false ? 'bad' : 'ok'}`}>
              <span>Licence</span>
              <strong>{declarations.driver_had_valid_licence === false ? 'Not valid' : 'Valid'}</strong>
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
              <span>Cause</span>
              <strong>{CAUSE_LABELS[declarations.cause] || declarations.cause || '—'}</strong>
            </div>
          </div>
        </div>

        <div className="drawer-section">
          <h3>Estimate submitted</h3>
          {(payload.estimate || []).length === 0 ? (
            <p className="muted">No estimate was attached.</p>
          ) : (
            <div className="est-table">
              {payload.estimate.map((line, index) => (
                <div className="est-line" key={index}>
                  <span className="part-tag">{line.part_type}</span>
                  <span className="est-name">{line.item || line.part_type}</span>
                  <strong>{money(line.amount_inr)}</strong>
                </div>
              ))}
            </div>
          )}
          <div className="doc-tags">
            {(payload.documents_submitted || []).map((doc) => (
              <span className="doc-tag" key={doc}>
                {DOC_LABELS[doc] || doc}
              </span>
            ))}
            {(payload.documents_submitted || []).length === 0 && (
              <span className="muted">No documents submitted.</span>
            )}
          </div>
        </div>

        <div className="drawer-section">
          <h3>Record keeping</h3>
          {error && <div className="error-box">{error}</div>}
          <label className="field">
            <span>State</span>
            <select value={state} onChange={(event) => setState(event.target.value)}>
              {Object.entries(STATES).map(([value, meta]) => (
                <option key={value} value={value}>
                  {meta.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Internal note</span>
            <textarea
              rows={3}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Follow-up, customer contact, or reason for closing."
            />
          </label>
          <button className="button primary wide" onClick={save} disabled={saving}>
            {saving ? 'Saving…' : 'Save record'}
          </button>
        </div>
      </aside>
    </div>
  )
}
