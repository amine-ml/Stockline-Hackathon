import type { Alerts, Customer, LineIn, Message, Order, Product } from './types'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : JSON.stringify(detail))
    this.status = status
    this.detail = detail
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!res.ok) {
    const body: unknown = await res.json().catch(() => res.statusText)
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : body
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

export const api = {
  customers: () => request<Customer[]>('/api/customers'),
  products: () => request<Product[]>('/api/products'),
  orders: () => request<Order[]>('/api/orders'),
  messages: (phone?: string) =>
    request<Message[]>(`/api/messages${phone ? `?phone=${encodeURIComponent(phone)}` : ''}`),
  alerts: () => request<Alerts>('/api/alerts'),
  editLines: (orderId: string, lines: LineIn[]) =>
    request<Order>(`/api/orders/${orderId}/lines`, { method: 'PUT', body: JSON.stringify(lines) }),
  approve: (orderId: string) => request<Order>(`/api/orders/${orderId}/approve`, { method: 'POST' }),
  reject: (orderId: string) => request<Order>(`/api/orders/${orderId}/reject`, { method: 'POST' }),
}
