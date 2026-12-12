import { money } from './api'

const STATUS_LABELS = {
  SUBMITTED: 'Submitted',
  DOCS_PENDING: 'Documents needed',
  MANUAL_REVIEW: 'In review',
  SENIOR_REVIEW: 'Senior review',
  CUSTOMER_CONFIRMATION_PENDING: 'Your decision',
  FAST_TRACK_APPROVED: 'Approved',
  APPROVED: 'Approved',
  REJECT_RECOMMENDED: 'Under review',
  REJECTED: 'Rejected',
  SETTLED: 'Settled',
  AUTO_CLOSED: 'Closed',
  WITHDRAWN: 'Withdrawn',
}

const STATUS_TONE = {
  SUBMITTED: 'blue',
  DOCS_PENDING: 'amber',
  MANUAL_REVIEW: 'violet',
  SENIOR_REVIEW: 'violet',
  CUSTOMER_CONFIRMATION_PENDING: 'amber',
  FAST_TRACK_APPROVED: 'green',
  APPROVED: 'green',
  SETTLED: 'green',
  REJECT_RECOMMENDED: 'violet',
  REJECTED: 'red',
  AUTO_CLOSED: 'grey',
  WITHDRAWN: 'grey',
}

export function StatusChip({ status }) {
  return (
    <span className={`chip chip-${STATUS_TONE[status] || 'grey'}`}>
      <span className="chip-dot" />
      {STATUS_LABELS[status] || status}
    </span>
  )
}

export function Icon({ name, size = 20 }) {
  const paths = {
    car: (
      <>
        <path d="M3 13l2-5a2 2 0 0 1 1.9-1.3h10.2A2 2 0 0 1 19 8l2 5" />
        <path d="M3 13h18v4a1 1 0 0 1-1 1h-1a1 1 0 0 1-1-1v-1H6v1a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-4z" />
        <circle cx="7" cy="15.5" r=".6" fill="currentColor" stroke="none" />
        <circle cx="17" cy="15.5" r=".6" fill="currentColor" stroke="none" />
      </>
    ),
    key: (
      <>
        <circle cx="8" cy="8" r="3.2" />
        <path d="M10.4 10.4L20 20M16 16l2-2M18 18l2-2" />
      </>
    ),
    drop: (
      <>
        <path d="M12 3s6 6.2 6 10.5A6 6 0 0 1 6 13.5C6 9.2 12 3 12 3z" />
      </>
    ),
    glass: (
      <>
        <path d="M4 6l2-2h12l2 2v9l-2 3H6l-2-3z" />
        <path d="M8 8l8 8M16 8l-8 8" opacity=".35" />
      </>
    ),
    shield: (
      <>
        <path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z" />
        <path d="M9 12l2 2 4-4" />
      </>
    ),
    doc: (
      <>
        <path d="M7 3h7l4 4v14H7z" />
        <path d="M14 3v5h5M10 13h6M10 17h6" />
      </>
    ),
    check: <path d="M4 12l5 5L20 6" />,
    arrow: <path d="M5 12h14M13 6l6 6-6 6" />,
    back: <path d="M19 12H5M11 6l-6 6 6 6" />,
    info: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 11v6M12 8h.01" />
      </>
    ),
    spark: (
      <>
        <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
      </>
    ),
  }
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name] || paths.info}
    </svg>
  )
}

export function Breakdown({
  payout,
  ncb,
  compact = false,
  policy = null,
  claimType = null,
  claimId = null,
  renewalReminder = null,
  onRenewalReminder = null,
}) {
  if (!payout) return null
  const isTheft = claimType === 'theft'
  const zeroDepNote = (() => {
    if (claimType === 'theft') return null
    if (payout.zero_dep_applied) return null
    if (!(payout.depreciation_inr > 0)) return null
    if (policy && policy.zero_dep_addon === false) {
      return {
        variant: 'missing',
        text: `Parts depreciation reduced your payout by ${money(
          payout.depreciation_inr,
        )} because this policy doesn't include zero-dep cover.`,
      }
    }
    if (policy && policy.zero_dep_addon && payout.zero_dep_available === false) {
      return {
        variant: 'exhausted',
        text: 'Your zero-dep cover was already used on 2 claims this policy year, so normal depreciation applied.',
      }
    }
    return null
  })()
  const reminderActive = renewalReminder?.status === 'ACTIVE'

  return (
    <div className={`breakdown ${compact ? 'breakdown-compact' : ''}`}>
      {isTheft ? (
        <div className="breakdown-row">
          <span>Insured value</span>
          <strong>{money(payout.idv_cap_inr)}</strong>
        </div>
      ) : (
        <div className="breakdown-row">
          <span>Repair estimate</span>
          <strong>{money(payout.gross_estimate_inr)}</strong>
        </div>
      )}
      {!isTheft && payout.depreciation_inr > 0 && (
        <div className="breakdown-row muted">
          <span>Depreciation on parts</span>
          <strong>− {money(payout.depreciation_inr)}</strong>
        </div>
      )}
      {!isTheft && payout.zero_dep_applied && (
        <div className="breakdown-row zero-dep">
          <span>
            <Icon name="spark" size={15} /> Zero-depreciation cover applied
          </span>
          <strong>₹0</strong>
        </div>
      )}
      <div className="breakdown-row muted">
        <span>Compulsory deductible</span>
        <strong>− {money(payout.deductible_inr)}</strong>
      </div>
      <div className="breakdown-total">
        <span>Estimated payout</span>
        <strong>{money(payout.estimated_payable_inr)}</strong>
      </div>
      {zeroDepNote && (
        <div className={`zero-dep-note ${zeroDepNote.variant}`}>
          <Icon name="info" size={16} />
          <div>
            <p>{zeroDepNote.text}</p>
            {zeroDepNote.variant === 'missing' && claimId && onRenewalReminder && (
              <div className="zero-dep-action">
                {reminderActive ? (
                  <>
                    <span className="reminder-set">
                      <Icon name="check" size={14} /> Reminder set
                    </span>
                    <button type="button" className="linkish" onClick={() => onRenewalReminder(false)}>
                      Dismiss
                    </button>
                  </>
                ) : (
                  <button type="button" className="button tiny soft" onClick={() => onRenewalReminder(true)}>
                    Remind me to add zero-dep at renewal
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      )}
      {ncb?.advisory && (
        <div className="ncb-note">
          <Icon name="info" size={17} />
          <div>
            <strong>Claiming may cost you more than it pays.</strong>
            <p>
              Your no-claim bonus of {money(ncb.at_stake_inr)} would reset. This payout is{' '}
              {money(payout.estimated_payable_inr)}.
            </p>
          </div>
        </div>
      )}
    </div>
  )
}

export function Spinner({ label = 'Loading' }) {
  return (
    <span className="spinner" role="status" aria-label={label}>
      <span />
    </span>
  )
}

export function EmptyState({ icon = 'doc', title, body, action }) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Icon name={icon} size={26} />
      </div>
      <h3>{title}</h3>
      {body && <p>{body}</p>}
      {action}
    </div>
  )
}
