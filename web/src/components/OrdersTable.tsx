import { useState } from 'react'
import type { Customer, Order, OrderStatus } from '../api/types'
import { formatDay, formatTime } from '../format'
import { StatusBadge, statusLabel } from './StatusBadge'

const FILTERS: (OrderStatus | 'all')[] = ['all', 'needs_review', 'quote_sent', 'confirmed', 'rejected']

interface Props {
  orders: Order[]
  customers: Map<string, Customer>
  selectedId: string | null
  onSelect: (id: string) => void
}

/** The Inbox: every order with its status. */
export function OrdersTable({ orders, customers, selectedId, onSelect }: Props) {
  const [filter, setFilter] = useState<OrderStatus | 'all'>('all')
  const shown = filter === 'all' ? orders : orders.filter((o) => o.status === filter)
  const count = (f: OrderStatus | 'all') =>
    f === 'all' ? orders.length : orders.filter((o) => o.status === f).length

  return (
    <section className="panel">
      <h2>Orders</h2>
      <div className="tabs">
        {FILTERS.map((f) => (
          <button key={f} className={filter === f ? 'active' : ''} onClick={() => setFilter(f)}>
            {f === 'all' ? 'All' : statusLabel(f)} <span className="count">{count(f)}</span>
          </button>
        ))}
      </div>
      {shown.length === 0 ? (
        <p className="muted">No orders yet. Send a message from the simulator.</p>
      ) : (
        <table className="orders">
          <thead>
            <tr>
              <th>Customer</th>
              <th>Delivery</th>
              <th>Lines</th>
              <th>Status</th>
              <th>Updated</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((o) => (
              <tr key={o.id} className={selectedId === o.id ? 'selected' : ''} onClick={() => onSelect(o.id)}>
                <td>
                  {customers.get(o.customer_id)?.name ?? o.customer_id}
                  {o.outlet && <div className="muted small">{o.outlet}</div>}
                </td>
                <td>{o.delivery_date ? formatDay(o.delivery_date) : <span className="muted">–</span>}</td>
                <td>{o.lines.length}</td>
                <td>
                  <StatusBadge status={o.status} />
                  {o.quote_version > 1 && <span className="muted small"> v{o.quote_version}</span>}
                </td>
                <td className="muted small">{formatTime(o.updated_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
