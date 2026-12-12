import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, formatDate, getPolicy, getToken, money } from '../api'
import { Breakdown, Icon, Spinner } from '../ui'

const TYPE_ICONS = { accident: 'car', theft: 'key', flood: 'drop', glass: 'glass' }

function today() {
  return new Date().toISOString().slice(0, 10)
}

function localNow() {
  const d = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(
    d.getMinutes(),
  )}:${pad(d.getSeconds())}`
}

function initialForm() {
  return {
    claim_type: 'accident',
    incident_date: today(),
    description: '',
    declarations: {
      cause: 'collision',
      driver_had_valid_licence: true,
      alcohol_involved: false,
      commercial_use: false,
    },
    garage_id: '',
    useCustomGarage: false,
    custom_garage: { name: '', address: '', phone: '' },
  }
}

const EXCLUSION_CAUSES = ['mechanical_breakdown', 'electrical_breakdown', 'wear_and_tear']

const CAUSE_LABELS = {
  collision: 'Collision with another vehicle or object',
  theft: 'Theft of the vehicle',
  fire: 'Fire',
  flood: 'Flood or water damage',
  natural_calamity: 'Other natural calamity',
  mechanical_breakdown: 'Mechanical breakdown',
  electrical_breakdown: 'Electrical breakdown',
  wear_and_tear: 'Wear and tear',
}

export default function Wizard() {
  const navigate = useNavigate()
  const policy = getPolicy()
  const [meta, setMeta] = useState(null)
  const [garages, setGarages] = useState([])
  const [step, setStep] = useState(0)
  const [form, setForm] = useState(initialForm)
  const [docs, setDocs] = useState({})
  const [estimate, setEstimate] = useState([])
  const [preview, setPreview] = useState(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [checking, setChecking] = useState(false)
  const [error, setError] = useState('')
  const [blocked, setBlocked] = useState(null)

  useEffect(() => {
    if (!getToken()) {
      navigate('/', { replace: true })
      return
    }
    api('/api/meta')
      .then((res) => setMeta(res))
      .catch((err) => setError(err.message))
    api('/api/garages')
      .then((res) => setGarages(res.items || []))
      .catch(() => {})
  }, [navigate])

  const steps =
    form.claim_type === 'theft'
      ? ['incident', 'documents', 'review']
      : ['incident', 'garage', 'documents', 'review']
  const currentKey = steps[Math.min(step, steps.length - 1)]

  const typeMeta = useMemo(
    () => (meta?.claim_types || []).find((item) => item.value === form.claim_type),
    [meta, form.claim_type],
  )
  const requiredDocs = typeMeta?.documents || []

  const partTypes = useMemo(() => {
    if (form.claim_type === 'theft') return ['total']
    return (meta?.part_types || []).filter((part) => part !== 'total')
  }, [meta, form.claim_type])

  const submittedDocs = requiredDocs
    .filter((doc) => docs[doc.code]?.ready || docs[doc.code]?.file)
    .map((doc) => doc.code)

  const estimateTotal = estimate.reduce((sum, line) => sum + (Number(line.amount_inr) || 0), 0)

  const submittedForPayload = (() => {
    const list = new Set(submittedDocs)
    if (form.claim_type !== 'theft' && estimate.some((line) => Number(line.amount_inr) > 0)) {
      list.add('REPAIR_ESTIMATE')
    }
    return [...list]
  })()

  useEffect(() => {
    if (currentKey !== 'review') return undefined
    let cancelled = false
    setPreviewLoading(true)
    setPreview(null)
    api('/api/customer/preview', { method: 'POST', body: buildPayload() })
      .then((res) => {
        if (!cancelled) setPreview(res)
      })
      .catch((err) => {
        if (!cancelled) setError(err.message)
      })
      .finally(() => {
        if (!cancelled) setPreviewLoading(false)
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentKey])

  function buildPayload() {
    return {
      claim_type: form.claim_type,
      incident_date: form.incident_date,
      reported_at: localNow(),
      garage_id: form.useCustomGarage ? null : form.garage_id || null,
      custom_garage: form.useCustomGarage
        ? {
            name: form.custom_garage.name,
            address: form.custom_garage.address,
            phone: form.custom_garage.phone,
          }
        : null,
      description: form.description,
      declarations: form.declarations,
      documents_submitted: submittedForPayload,
      estimate: estimate
        .filter((line) => Number(line.amount_inr) > 0)
        .map((line) => ({
          item: line.item || '',
          part_type: line.part_type,
          amount_inr: Number(line.amount_inr),
        })),
    }
  }

  function patchForm(patch) {
    setForm((prev) => ({ ...prev, ...patch }))
  }

  function patchDeclaration(key, value) {
    setForm((prev) => ({ ...prev, declarations: { ...prev.declarations, [key]: value } }))
  }

  function patchCustomGarage(patch) {
    setForm((prev) => ({ ...prev, custom_garage: { ...prev.custom_garage, ...patch } }))
  }

  function chooseType(claimType) {
    setError('')
    setPreview(null)
    setForm((prev) => ({
      ...prev,
      claim_type: claimType,
      declarations: {
        ...prev.declarations,
        cause: claimType === 'theft' ? 'theft' : 'collision',
      },
      garage_id: claimType === 'theft' ? '' : prev.garage_id,
      useCustomGarage: claimType === 'theft' ? false : prev.useCustomGarage,
    }))
    setDocs({})
    setEstimate([])
    setStep(0)
  }

  function setDoc(code, patch) {
    setDocs((prev) => ({ ...prev, [code]: { ...(prev[code] || {}), ...patch } }))
  }

  function clearDoc(code) {
    setDocs((prev) => {
      const next = { ...prev }
      delete next[code]
      return next
    })
  }

  function addEstimateLine() {
    setEstimate((prev) => [
      ...prev,
      {
        item: '',
        part_type: partTypes[0] || 'labour',
        amount_inr: '',
      },
    ])
  }

  function updateEstimateLine(index, patch) {
    setEstimate((prev) =>
      prev.map((line, i) => (i === index ? { ...line, ...patch } : line)),
    )
  }

  function removeEstimateLine(index) {
    setEstimate((prev) => prev.filter((_, i) => i !== index))
  }

  async function checkIncident() {
    setChecking(true)
    setError('')
    try {
      const res = await api('/api/customer/preview', { method: 'POST', body: buildPayload() })
      if (res.invalid) {
        let intake = null
        try {
          const logged = await api('/api/customer/intake', { method: 'POST', body: buildPayload() })
          intake = logged.intake
        } catch {
          /* Still show the block even if logging fails. */
        }
        setBlocked({ ...res, intake })
        return false
      }
      return true
    } catch (err) {
      setError(err.message)
      return false
    } finally {
      setChecking(false)
    }
  }

  async function goNext() {
    setError('')
    if (currentKey === 'incident') {
      if (!form.incident_date) {
        setError('Choose the date the incident happened.')
        return
      }
      const ok = await checkIncident()
      if (!ok) return
    }
    if (currentKey === 'garage') {
      if (form.useCustomGarage) {
        if (!form.custom_garage.name.trim()) {
          setError('Enter the name of the garage repairing your car.')
          return
        }
      } else if (!form.garage_id) {
        setError('Choose the garage where your car will be repaired.')
        return
      }
    }
    if (currentKey === 'review') {
      await submit()
      return
    }
    setStep((value) => Math.min(value + 1, steps.length - 1))
  }

  async function submit() {
    setSubmitting(true)
    setError('')
    try {
      const res = await api('/api/customer/claims', { method: 'POST', body: buildPayload() })
      if (res.blocked) {
        setBlocked(res)
        setSubmitting(false)
        return
      }
      const claim = res.claim
      for (const doc of requiredDocs) {
        const entry = docs[doc.code]
        if (!entry?.file) continue
        const data = new FormData()
        data.append('doc_type', doc.code)
        data.append('file', entry.file)
        try {
          await api(`/api/customer/claims/${claim.claim_id}/documents/upload`, {
            method: 'POST',
            form: data,
          })
        } catch {
          /* The claim is already filed; a failed upload can be retried from tracking. */
        }
      }
      navigate(`/claims/${claim.claim_id}?filed=1`)
    } catch (err) {
      setError(err.message)
      setSubmitting(false)
    }
  }

  if (blocked) {
    return (
      <div className="container narrow">
        <div className="card blocked-card">
          <div className="blocked-icon">
            <Icon name="shield" size={30} />
          </div>
          <span className="eyebrow">We can't accept this claim online</span>
          <h1>This claim isn't covered under your policy as described.</h1>
          <p className="lede">
            {blocked.reason_text || blocked.intake?.reason_text || 'The policy does not cover this claim.'}
          </p>
          <div className="blocked-ref">
            <span>Saved for our claims team</span>
            <strong>{blocked.intake?.intake_id || 'Logged'}</strong>
          </div>
          <p className="muted">
            We've recorded the details so a human can review them. If you think this is a mistake,
            contact us and quote the reference above.
          </p>
          <div className="button-row">
            <Link className="button primary" to="/claims">
              Go to my claims
            </Link>
            <button className="button ghost" onClick={() => window.location.reload()}>
              Start another claim
            </button>
          </div>
        </div>
      </div>
    )
  }

  if (!meta) {
    return (
      <div className="container narrow center">
        <Spinner />
        <p className="muted">Opening your claim…</p>
      </div>
    )
  }

  return (
    <div className="container wizard">
      <div className="wizard-top">
        <div>
          <span className="eyebrow">New claim</span>
          <h1>{policy ? `${policy.holder_first_name} · ${policy.vehicle.make_model}` : 'File a claim'}</h1>
          <p className="muted">
            {policy?.policy_no} · {policy?.vehicle?.reg_no} · cover until {formatDate(policy?.end_date)}
          </p>
        </div>
        <Link className="button ghost small" to="/">
          Save &amp; exit
        </Link>
      </div>

      <ol className="step-trail" aria-label="Claim progress">
        {steps.map((key, index) => {
          const labels = {
            incident: 'What happened',
            garage: 'Garage',
            documents: 'Documents',
            review: 'Review',
          }
          return (
            <li
              key={key}
              className={index === step ? 'current' : index < step ? 'done' : ''}
            >
              <span className="step-dot">{index < step ? <Icon name="check" size={13} /> : index + 1}</span>
              <span className="step-label">{labels[key]}</span>
            </li>
          )
        })}
      </ol>

      {currentKey === 'incident' && (
        <section className="card wizard-body">
          <div className="card-head">
            <div>
              <span className="eyebrow">Step 1</span>
              <h2>What happened?</h2>
            </div>
          </div>

          <div className="choice-grid types">
            {meta.claim_types.map((type) => (
              <button
                key={type.value}
                type="button"
                className={`type-card ${form.claim_type === type.value ? 'selected' : ''}`}
                onClick={() => chooseType(type.value)}
              >
                <span className="type-icon">
                  <Icon name={TYPE_ICONS[type.value] || 'car'} size={22} />
                </span>
                <strong>{type.label}</strong>
              </button>
            ))}
          </div>

          <div className="two-col">
            <label className="field">
              <span>When did it happen?</span>
              <input
                type="date"
                value={form.incident_date}
                max={today()}
                onChange={(event) => patchForm({ incident_date: event.target.value })}
              />
            </label>
            <label className="field">
              <span>What caused it?</span>
              <select
                value={form.declarations.cause}
                onChange={(event) => patchDeclaration('cause', event.target.value)}
              >
                {meta.causes.map((cause) => (
                  <option key={cause} value={cause}>
                    {CAUSE_LABELS[cause] || cause}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {EXCLUSION_CAUSES.includes(form.declarations.cause) && (
            <div className="soft-warning">
              <Icon name="info" size={17} />
              <div>
                <strong>Heads up:</strong> mechanical or electrical breakdown and wear and tear are
                usually not covered by motor insurance. You can still continue and we'll check your
                policy.
              </div>
            </div>
          )}

          <label className="field">
            <span>Tell us in your own words (optional)</span>
            <textarea
              rows={3}
              value={form.description}
              onChange={(event) => patchForm({ description: event.target.value })}
              placeholder="e.g. I reversed into a pole in my apartment parking. The rear bumper is cracked."
            />
          </label>

          <fieldset className="declarations">
            <legend>Quick declarations</legend>
            <label className="check-line">
              <input
                type="checkbox"
                checked={!form.declarations.driver_had_valid_licence}
                onChange={(event) =>
                  patchDeclaration('driver_had_valid_licence', !event.target.checked)
                }
              />
              <span>The driver did <strong>not</strong> have a valid licence</span>
            </label>
            <label className="check-line">
              <input
                type="checkbox"
                checked={form.declarations.alcohol_involved}
                onChange={(event) => patchDeclaration('alcohol_involved', event.target.checked)}
              />
              <span>Alcohol or drugs were involved</span>
            </label>
            <label className="check-line">
              <input
                type="checkbox"
                checked={form.declarations.commercial_use}
                onChange={(event) => patchDeclaration('commercial_use', event.target.checked)}
              />
              <span>The car was being used commercially (e.g. ride-hailing)</span>
            </label>
          </fieldset>
        </section>
      )}

      {currentKey === 'garage' && (
        <section className="card wizard-body">
          <div className="card-head">
            <div>
              <span className="eyebrow">Step 2</span>
              <h2>Where will you get it repaired?</h2>
              <p className="muted">
                Network garages settle directly. You can also use your own garage.
              </p>
            </div>
          </div>
          <div className="choice-grid garages">
            {[...garages]
              .sort((a, b) => Number(b.network) - Number(a.network))
              .map((garage) => (
                <button
                  key={garage.garage_id}
                  type="button"
                  className={`garage-card ${
                    !form.useCustomGarage && form.garage_id === garage.garage_id ? 'selected' : ''
                  }`}
                  onClick={() => patchForm({ garage_id: garage.garage_id, useCustomGarage: false })}
                >
                  <span className="garage-main">
                    <strong>{garage.name}</strong>
                    <span className="muted">{garage.city}</span>
                  </span>
                  <span className={`pill ${garage.network ? 'pill-green' : 'pill-grey'}`}>
                    {garage.network ? 'Cashless ✓' : 'Non-network'}
                  </span>
                </button>
              ))}
          </div>

          <button
            type="button"
            className={`garage-card other ${form.useCustomGarage ? 'selected' : ''}`}
            onClick={() => patchForm({ useCustomGarage: true })}
          >
            <span className="garage-main">
              <strong>Other garage</strong>
              <span className="muted">Use a garage that isn't in our network.</span>
            </span>
            <span className="pill pill-grey">Out of network</span>
          </button>

          {form.useCustomGarage && (
            <div className="custom-garage">
              <p className="muted custom-garage-note">
                Pay the garage yourself — we'll reimburse the approved amount. Cashless is only at
                network garages.
              </p>
              <label className="field">
                <span>Garage name</span>
                <input
                  value={form.custom_garage.name}
                  maxLength={120}
                  onChange={(event) => patchCustomGarage({ name: event.target.value })}
                  placeholder="e.g. Sharma Auto Works"
                />
              </label>
              <div className="two-col">
                <label className="field">
                  <span>Address (optional)</span>
                  <input
                    value={form.custom_garage.address}
                    maxLength={300}
                    onChange={(event) => patchCustomGarage({ address: event.target.value })}
                    placeholder="Street, area, city"
                  />
                </label>
                <label className="field">
                  <span>Phone (optional)</span>
                  <input
                    value={form.custom_garage.phone}
                    maxLength={20}
                    onChange={(event) => patchCustomGarage({ phone: event.target.value })}
                    placeholder="+91 98765 43210"
                  />
                </label>
              </div>
            </div>
          )}
        </section>
      )}

      {currentKey === 'documents' && (
        <section className="card wizard-body">
          <div className="card-head">
            <div>
              <span className="eyebrow">Step {form.claim_type === 'theft' ? 2 : 3}</span>
              <h2>Documents &amp; estimate</h2>
              <p className="muted">
                Add what you have. Missing items can be added later from your claim page.
              </p>
            </div>
          </div>

          <div className="doc-list">
            {requiredDocs.map((doc) => {
              const entry = docs[doc.code]
              return (
                <div className={`doc-row ${entry?.ready || entry?.file ? 'has' : ''}`} key={doc.code}>
                  <span className="doc-icon">
                    <Icon name={doc.code === 'PHOTOS' ? 'car' : 'doc'} size={19} />
                  </span>
                  <div className="doc-main">
                    <strong>{doc.label}</strong>
                    <span className="muted">
                      {entry?.file
                        ? entry.file.name
                        : entry?.ready
                          ? 'Marked ready — you can attach it later'
                          : 'Not added yet'}
                    </span>
                  </div>
                  <div className="doc-actions">
                    <label className="button tiny ghost">
                      {entry?.file ? 'Replace' : 'Add file'}
                      <input
                        type="file"
                        accept=".jpg,.jpeg,.png,.pdf"
                        hidden
                        onChange={(event) => {
                          const file = event.target.files?.[0]
                          if (file) setDoc(doc.code, { file, ready: true })
                          event.target.value = ''
                        }}
                      />
                    </label>
                    {!entry?.file && (
                      <button
                        type="button"
                        className={`button tiny ${entry?.ready ? 'soft' : 'ghost'}`}
                        onClick={() => setDoc(doc.code, { ready: !entry?.ready })}
                      >
                        {entry?.ready ? 'Ready' : 'I have it'}
                      </button>
                    )}
                    {entry && (
                      <button type="button" className="linkish" onClick={() => clearDoc(doc.code)}>
                        Clear
                      </button>
                    )}
                  </div>
                </div>
              )
            })}
          </div>

          <div className="estimate-block">
            <div className="section-head">
              <div>
                <h3>Repair estimate (optional)</h3>
                <p className="muted">
                  Don't have one yet? That's fine — we'll keep your claim open for it.
                </p>
              </div>
              <span className="estimate-total">{money(estimateTotal)}</span>
            </div>

            {estimate.length > 0 && (
              <div className="estimate-rows">
                {estimate.map((line, index) => (
                  <div className="est-row" key={index}>
                    <input
                      className="est-item"
                      placeholder="Part or work"
                      value={line.item}
                      onChange={(event) => updateEstimateLine(index, { item: event.target.value })}
                    />
                    <select
                      value={line.part_type}
                      onChange={(event) => updateEstimateLine(index, { part_type: event.target.value })}
                    >
                      {partTypes.map((part) => (
                        <option key={part} value={part}>
                          {part.charAt(0).toUpperCase() + part.slice(1)}
                        </option>
                      ))}
                    </select>
                    <input
                      className="est-amount"
                      type="number"
                      min="0"
                      inputMode="numeric"
                      placeholder="₹"
                      value={line.amount_inr}
                      onChange={(event) =>
                        updateEstimateLine(index, { amount_inr: event.target.value })
                      }
                    />
                    <button
                      type="button"
                      className="linkish est-remove"
                      onClick={() => removeEstimateLine(index)}
                    >
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            )}

            <button type="button" className="button ghost small" onClick={addEstimateLine}>
              + Add repair item
            </button>
            {form.claim_type === 'theft' && (
              <p className="muted small-note">
                For theft, add a single line with the total value (part type: Total).
              </p>
            )}
          </div>
        </section>
      )}

      {currentKey === 'review' && (
        <section className="wizard-review">
          <div className="card review-card">
            <div className="card-head">
              <div>
                <span className="eyebrow">Final step</span>
                <h2>Here's what we'll pay</h2>
              </div>
            </div>

            {previewLoading && (
              <div className="center pad">
                <Spinner />
                <p className="muted">Calculating your payout…</p>
              </div>
            )}

            {!previewLoading && preview && (
              <>
                <div className="payout-hero">
                  <span className="muted">Estimated payout</span>
                  <div className="payout-amount">{money(preview.payout.estimated_payable_inr)}</div>
                  <span className="muted">
                    Based on {preview.payout.lines.length} repair item
                    {preview.payout.lines.length === 1 ? '' : 's'} · values in ₹
                  </span>
                </div>

                <Breakdown
                  payout={preview.payout}
                  ncb={preview.ncb}
                  policy={policy}
                  claimType={form.claim_type}
                />

                {preview.missing_documents.length > 0 && (
                  <div className="soft-warning amber">
                    <Icon name="info" size={17} />
                    <div>
                      <strong>You're filing without some documents.</strong> We'll still register
                      the claim, and it will show as “Documents needed” until you add:{' '}
                      {preview.missing_documents
                        .map((code) => meta.doc_labels[code] || code)
                        .join(', ')}
                      .
                    </div>
                  </div>
                )}

                <div className="summary-grid">
                  <div>
                    <span className="muted">Claim type</span>
                    <strong>{typeMeta?.label}</strong>
                  </div>
                  <div>
                    <span className="muted">Incident date</span>
                    <strong>{formatDate(form.incident_date)}</strong>
                  </div>
                  <div>
                    <span className="muted">Garage</span>
                    <strong>
                      {form.useCustomGarage
                        ? form.custom_garage.name || 'Other garage'
                        : garages.find((g) => g.garage_id === form.garage_id)?.name || 'Not needed'}
                    </strong>
                  </div>
                  <div>
                    <span className="muted">Documents ready</span>
                    <strong>
                      {submittedForPayload.length} of {requiredDocs.length}
                    </strong>
                  </div>
                </div>
              </>
            )}
          </div>
        </section>
      )}

      {error && <div className="error-box">{error}</div>}

      <div className="wizard-foot">
        <button
          type="button"
          className="button ghost"
          onClick={() => (step === 0 ? navigate('/') : setStep((value) => value - 1))}
          disabled={submitting}
        >
          <Icon name="back" size={18} /> Back
        </button>
        <div className="foot-right">
          <span className="muted foot-hint">
            {currentKey === 'review' ? 'You can still add documents later.' : `Step ${step + 1} of ${steps.length}`}
          </span>
          <button
            type="button"
            className="button primary"
            onClick={goNext}
            disabled={submitting || checking || (currentKey === 'review' && previewLoading)}
          >
            {submitting ? (
              <Spinner label="Submitting claim" />
            ) : currentKey === 'review' ? (
              <>
                Submit claim <Icon name="arrow" size={18} />
              </>
            ) : checking ? (
              'Checking cover…'
            ) : (
              <>
                Continue <Icon name="arrow" size={18} />
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
