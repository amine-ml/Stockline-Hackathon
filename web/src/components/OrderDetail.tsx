import { useEffect, useState } from 'react'
import { ApiError, api } from '../api/client'
import type { Customer, LineIn, Message, Order, Product } from '../api/types'
import { formatDay, formatQty, formatTime } from '../format'
import { StatusBadge } from './StatusBadge'

interface Props {
  order: Order
  customer: Customer | undefined
  products: Map<string, Product>
  onChanged: () => void
}

const EDITABLE = new Set(['needs_review', 'draft'])

function errorText(e: unknown): string {
  if (e instanceof ApiError && e.detail && typeof e.detail === 'object' && 'cannot_send_quote' in e.detail) {
    return `Quote can't be sent: ${(e.detail.cannot_send_quote as string[]).join(', ')}`
  }
  return e instanceof Error ? e.message : String(e)
}

export function OrderDetail({ order, customer, products, onChanged }: Props) {
  const [editing, setEditing] = useState<LineIn[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])

  useEffect(() => {
    setEditing(null)
    setError(null)
  }, [order.id])

  // The customer's conversation, to see what they actually wrote.
  useEffect(() => {
    if (!customer) return
    api.messages(customer.phone).then(
      (m) => setMessages(m.reverse()),
      () => setMessages([]),
    )
  }, [customer, order.updated_at])

  const canEdit = EDITABLE.has(order.status)
  const productName = (sku: string | null) => (sku && products.get(sku)?.name_fr) ?? null
  // Units the quote can price: the selling unit plus its packagings (e.g. kg, colis).
  const unitsOf = (sku: string | null) => {
    const p = sku ? products.get(sku) : undefined
    return p ? [p.unit, ...Object.keys(p.conversions)] : []
  }

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      setEditing(null)
      onChanged()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  function startEdit() {
    setEditing(
      order.lines.map((l) => ({
        sku: l.sku,
        quantity: l.quantity,
        unit: l.unit,
        raw_text: l.raw_text,
        notes: l.notes,
      })),
    )
  }

  function updateLine(i: number, patch: Partial<LineIn>) {
    setEditing((lines) => lines && lines.map((l, j) => (j === i ? { ...l, ...patch } : l)))
  }

  return (
    <section className="panel detail">
      <header className="detail-head">
        <div>
          <h2>{customer?.name ?? order.customer_id}</h2>
          <p className="muted">
            {order.outlet && <>{order.outlet} · </>}
            {order.delivery_date ? `Delivery ${formatDay(order.delivery_date)}` : 'No delivery date'}
            {' · '}quote v{order.quote_version}
          </p>
        </div>
        <StatusBadge status={order.status} />
      </header>

      {order.review_reasons.length > 0 && (
        <div className="reasons">
          <strong>Why it needs you</strong>
          <ul>
            {order.review_reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
      )}

      {editing ? (
        <table className="lines">
          <thead>
            <tr>
              <th>Product</th>
              <th>Qty</th>
              <th>Unit</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {editing.map((l, i) => (
              <tr key={i}>
                <td>
                  <select
                    value={l.sku ?? ''}
                    onChange={(e) => {
                      const sku = e.target.value || null
                      const units = unitsOf(sku)
                      updateLine(i, {
                        sku,
                        unit: l.unit && units.includes(l.unit) ? l.unit : (units[0] ?? null),
                      })
                    }}
                  >
                    <option value="">– unknown –</option>
                    {[...products.values()].map((p) => (
                      <option key={p.sku} value={p.sku}>
                        {p.name_fr}
                      </option>
                    ))}
                  </select>
                  {l.raw_text && <div className="muted small">“{l.raw_text}”</div>}
                </td>
                <td>
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={l.quantity ?? ''}
                    onChange={(e) =>
                      updateLine(i, { quantity: e.target.value === '' ? null : Number(e.target.value) })
                    }
                  />
                </td>
                <td>
                  <select
                    value={l.unit ?? ''}
                    disabled={!l.sku}
                    onChange={(e) => updateLine(i, { unit: e.target.value || null })}
                  >
                    {!unitsOf(l.sku).includes(l.unit ?? '') && (
                      <option value={l.unit ?? ''}>{l.unit ?? '?'}</option>
                    )}
                    {unitsOf(l.sku).map((u) => (
                      <option key={u} value={u}>
                        {u}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <button
                    className="link"
                    onClick={() => setEditing(editing.filter((_, j) => j !== i))}
                    aria-label="Remove line"
                  >
                    ✕
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <table className="lines">
          <thead>
            <tr>
              <th>Product</th>
              <th>Qty</th>
              <th>Customer wrote</th>
            </tr>
          </thead>
          <tbody>
            {order.lines.map((l) => (
              <tr key={l.id} className={l.flags.length ? 'flagged' : ''}>
                <td>
                  {productName(l.sku) ?? <em className="muted">unknown product</em>}
                  {l.flags.map((f) => (
                    <span key={f} className="flag">
                      {f.replaceAll('_', ' ')}
                    </span>
                  ))}
                </td>
                <td>{formatQty(l.quantity, l.unit)}</td>
                <td className="muted">“{l.raw_text}”</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {error && <p className="error">{error}</p>}

      {canEdit && (
        <div className="actions">
          {editing ? (
            <>
              <button
                className="link"
                onClick={() =>
                  setEditing([
                    ...editing,
                    { sku: null, quantity: null, unit: null, raw_text: '', notes: null },
                  ])
                }
              >
                + Add line
              </button>
              <span className="spacer" />
              <button onClick={() => setEditing(null)} disabled={busy}>
                Cancel
              </button>
              <button
                className="primary"
                disabled={busy}
                onClick={() => run(() => api.editLines(order.id, editing))}
              >
                Save lines
              </button>
            </>
          ) : (
            <>
              <button onClick={startEdit} disabled={busy}>
                Edit lines
              </button>
              <span className="spacer" />
              <button
                className="danger"
                disabled={busy}
                onClick={() =>
                  confirm('Refuse this order? Nothing is sent to the customer.') &&
                  run(() => api.reject(order.id))
                }
              >
                Refuse
              </button>
              <button className="primary" disabled={busy} onClick={() => run(() => api.approve(order.id))}>
                Approve & send quote
              </button>
            </>
          )}
        </div>
      )}

      {messages.length > 0 && (
        <div className="conversation">
          <h3>Conversation</h3>
          {messages.map((m) => (
            <div key={m.id} className={`bubble bubble-${m.direction}`}>
              {m.type === 'audio' && m.media_url && <audio controls src={m.media_url} />}
              {m.type === 'image' && m.media_url && <img src={m.media_url} alt="" />}
              {(m.text ?? m.transcript) && <p>{m.text ?? m.transcript}</p>}
              <span className="small muted">{formatTime(m.received_at)}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
