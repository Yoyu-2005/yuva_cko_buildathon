import { money } from './api'

const STATUS_LABELS = {
  SUBMITTED: 'Submitted',
  DOCS_PENDING: 'Docs pending',
  MANUAL_REVIEW: 'Manual review',
  SENIOR_REVIEW: 'Senior review',
  CUSTOMER_CONFIRMATION_PENDING: 'Awaiting customer',
  FAST_TRACK_APPROVED: 'Fast-track approved',
  APPROVED: 'Approved',
  REJECT_RECOMMENDED: 'Reject recommended',
  REJECTED: 'Rejected',
  SETTLED: 'Settled',
  AUTO_CLOSED: 'Auto closed',
  WITHDRAWN: 'Withdrawn',
}

const TONE = {
  SUBMITTED: 'blue',
  DOCS_PENDING: 'amber',
  MANUAL_REVIEW: 'violet',
  SENIOR_REVIEW: 'violet',
  CUSTOMER_CONFIRMATION_PENDING: 'amber',
  FAST_TRACK_APPROVED: 'green',
  APPROVED: 'green',
  SETTLED: 'green',
  REJECT_RECOMMENDED: 'red',
  REJECTED: 'red',
  AUTO_CLOSED: 'grey',
  WITHDRAWN: 'grey',
}

export const STATUS_LIST = Object.keys(STATUS_LABELS)

export const BUCKETS = [
  { key: 'OPEN', letter: 'Open', label: 'All open claims', hint: 'Oldest or overdue first' },
  { key: 'A', letter: 'A', label: 'Likely fine', hint: 'Routine or already approved' },
  { key: 'B', letter: 'B', label: 'Needs decision', hint: 'Ops decision required' },
  { key: 'C', letter: 'C', label: 'Needs verification', hint: 'Check before deciding' },
  { key: 'DOCS', letter: 'Docs', label: 'Chasing docs', hint: 'Waiting on the customer' },
  { key: 'CLOSED', letter: 'Closed', label: 'Closed', hint: 'Settled, rejected or closed' },
  { key: 'ALL', letter: 'All', label: 'All claims', hint: 'Everything' },
]

export const FLAG_LABELS = {
  EARLY_CLAIM: 'Early claim',
  LATE_INTIMATION: 'Late intimation',
  DUPLICATE_SUSPECTED: 'Duplicate?',
  TOTAL_LOSS_CANDIDATE: 'Total loss?',
  HIGH_VALUE: 'High value',
  ZERO_DEP_EXHAUSTED: 'Zero-dep used',
  NCB_ADVISORY: 'NCB advisory',
  POLICY_INACTIVE: 'Policy inactive',
  EXCLUSION: 'Exclusion',
}

export function bucketMeta(key) {
  return BUCKETS.find((item) => item.key === key) || BUCKETS[BUCKETS.length - 1]
}

export function bucketLabel(key) {
  const meta = bucketMeta(key)
  return meta.key === 'ALL' ? meta.label : `${meta.letter} — ${meta.label}`
}

export function flagLabel(flag) {
  return FLAG_LABELS[flag] || String(flag).replaceAll('_', ' ').toLowerCase()
}

export function statusAge(claim) {
  if (!claim || !['MANUAL_REVIEW', 'SENIOR_REVIEW'].includes(claim.status)) return null
  const then = new Date(claim.status_updated_at)
  if (Number.isNaN(then.getTime())) return null
  const hours = (Date.now() - then.getTime()) / 3600000
  if (hours > 48) return { tone: 'red', label: `${Math.floor(hours / 24)}d in status` }
  if (hours > 24) return { tone: 'amber', label: `${Math.floor(hours)}h in status` }
  return null
}

export function FlagChips({ flags, limit = 3 }) {
  const list = flags || []
  if (list.length === 0) return null
  const shown = list.slice(0, limit)
  return (
    <span className="flag-row">
      {shown.map((flag) => (
        <span className="flag-chip" key={flag} title={flagLabel(flag)}>
          {flagLabel(flag)}
        </span>
      ))}
      {list.length > limit && <span className="flag-more">+{list.length - limit}</span>}
    </span>
  )
}

export function statusLabel(status) {
  return STATUS_LABELS[status] || status
}

export function StatusChip({ status }) {
  return (
    <span className={`chip chip-${TONE[status] || 'grey'}`}>
      <span className="chip-dot" />
      {STATUS_LABELS[status] || status}
    </span>
  )
}

export function Icon({ name, size = 18 }) {
  const paths = {
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <rect x="14" y="14" width="7" height="7" rx="1.5" />
      </>
    ),
    inbox: (
      <>
        <path d="M4 5h16v10l-3 4H7l-3-4z" />
        <path d="M4 13h4l2 3h4l2-3h4" />
      </>
    ),
    alert: (
      <>
        <path d="M12 3l9 16H3z" />
        <path d="M12 9v5M12 17h.01" />
      </>
    ),
    search: (
      <>
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-3.2-3.2" />
      </>
    ),
    back: <path d="M19 12H5M11 6l-6 6 6 6" />,
    arrow: <path d="M5 12h14M13 6l6 6-6 6" />,
    check: <path d="M4 12l5 5L20 6" />,
    car: (
      <>
        <path d="M3 13l2-5a2 2 0 0 1 1.9-1.3h10.2A2 2 0 0 1 19 8l2 5" />
        <path d="M3 13h18v4a1 1 0 0 1-1 1h-1a1 1 0 0 1-1-1v-1H6v1a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-4z" />
      </>
    ),
    doc: (
      <>
        <path d="M7 3h7l4 4v14H7z" />
        <path d="M14 3v5h5M10 13h6M10 17h6" />
      </>
    ),
    clock: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </>
    ),
    logout: (
      <>
        <path d="M15 4h4v16h-4" />
        <path d="M11 12H3M7 8l-4 4 4 4" />
      </>
    ),
    shield: (
      <>
        <path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z" />
        <path d="M9 12l2 2 4-4" />
      </>
    ),
    chat: (
      <>
        <path d="M4 5h16v11H9l-5 4z" />
        <path d="M8 9h8M8 12.5h5" />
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
      {paths[name] || paths.doc}
    </svg>
  )
}

export function PayoutBreakdown({ payout, ncb }) {
  if (!payout) return <p className="muted">No payout calculated yet.</p>
  return (
    <div className="breakdown">
      <div className="breakdown-row">
        <span>Gross estimate</span>
        <strong>{money(payout.gross_estimate_inr)}</strong>
      </div>
      <div className="breakdown-row muted">
        <span>Depreciation</span>
        <strong>− {money(payout.depreciation_inr)}</strong>
      </div>
      <div className="breakdown-row muted">
        <span>Deductible</span>
        <strong>− {money(payout.deductible_inr)}</strong>
      </div>
      {payout.zero_dep_applied && (
        <div className="breakdown-row zero">
          <span>Zero-depreciation applied</span>
          <strong>Yes</strong>
        </div>
      )}
      <div className="breakdown-total">
        <span>Estimated payout</span>
        <strong>{money(payout.estimated_payable_inr)}</strong>
      </div>
      {payout.lines?.length > 0 && (
        <details className="line-details">
          <summary>{payout.lines.length} estimate line(s)</summary>
          <ul>
            {payout.lines.map((line, index) => (
              <li key={index}>
                <span>
                  {line.item} · {line.part_type} · {Math.round(line.depreciation_rate * 100)}%
                </span>
                <strong>{money(line.depreciated_inr)}</strong>
              </li>
            ))}
          </ul>
        </details>
      )}
      {ncb?.advisory && (
        <div className="ncb-line">
          NCB at stake: {money(ncb.at_stake_inr)} — payout is lower.
        </div>
      )}
    </div>
  )
}

export function Spinner() {
  return <span className="spinner" role="status" aria-label="Loading" />
}

export function EmptyState({ title, body }) {
  return (
    <div className="empty">
      <Icon name="inbox" size={26} />
      <h3>{title}</h3>
      {body && <p>{body}</p>}
    </div>
  )
}
