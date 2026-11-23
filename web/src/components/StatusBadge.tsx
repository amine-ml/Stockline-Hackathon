import type { OrderStatus } from '../api/types'

const LABELS: Record<OrderStatus, string> = {
  draft: 'Draft',
  needs_review: 'To review',
  quote_sent: 'Quote sent',
  confirmed: 'Confirmed',
  rejected: 'Rejected',
  no_reply: 'No reply',
  exported: 'Exported',
}

export function statusLabel(status: OrderStatus): string {
  return LABELS[status] ?? status
}

export function StatusBadge({ status }: { status: OrderStatus }) {
  return <span className={`badge badge-${status}`}>{statusLabel(status)}</span>
}
