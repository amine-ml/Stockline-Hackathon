import type { Alerts, Customer } from '../api/types'
import { formatTime } from '../format'

interface Props {
  alerts: Alerts | null
  customers: Map<string, Customer>
  selectedId: string | null
  onSelectOrder: (id: string) => void
}

/** The exception queue: everything that needs the wholesaler right now. */
export function AlertsPanel({ alerts, customers, selectedId, onSelectOrder }: Props) {
  if (!alerts) return null
  const { orders_to_review, unprocessed_messages, messages_being_retried } = alerts
  const total = orders_to_review.length + unprocessed_messages.length
  const who = (id: string | null, phone: string) => (id && customers.get(id)?.name) || phone

  return (
    <section className="panel alerts">
      <h2>
        Needs you <span className="count">{total}</span>
      </h2>
      {total === 0 && <p className="muted">Nothing to handle. Clean orders get their quote automatically.</p>}

      {orders_to_review.map((o) => (
        <button
          key={o.id}
          className={`alert alert-review ${selectedId === o.id ? 'selected' : ''}`}
          onClick={() => onSelectOrder(o.id)}
        >
          <strong>{who(o.customer_id, '')}</strong>
          {o.outlet && <span className="muted"> · {o.outlet}</span>}
          <span className="alert-kind">Order to review</span>
          <ul>
            {o.review_reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </button>
      ))}

      {unprocessed_messages.map((m) => (
        <div key={m.id} className="alert alert-failed">
          <strong>{who(m.customer_id, m.phone)}</strong>
          <span className="muted"> · {formatTime(m.received_at)}</span>
          <span className="alert-kind">Message not processed</span>
          <blockquote>{m.text ?? m.transcript ?? `(${m.type})`}</blockquote>
          {m.processing_error && <p className="reason">{m.processing_error}</p>}
          {m.media_url && m.type === 'audio' && <audio controls src={m.media_url} />}
        </div>
      ))}

      {messages_being_retried.length > 0 && (
        <p className="muted retrying">{messages_being_retried.length} message(s) being retried by the AI…</p>
      )}
    </section>
  )
}
