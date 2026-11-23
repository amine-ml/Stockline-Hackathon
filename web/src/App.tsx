import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from './api/client'
import type { Alerts, Customer, Order, Product } from './api/types'
import { AlertsPanel } from './components/AlertsPanel'
import { OrderDetail } from './components/OrderDetail'
import { OrdersTable } from './components/OrdersTable'

const REFRESH_MS = 4000 // new WhatsApp messages show up without reloading

export default function App() {
  const [customers, setCustomers] = useState<Map<string, Customer>>(new Map())
  const [products, setProducts] = useState<Map<string, Product>>(new Map())
  const [orders, setOrders] = useState<Order[]>([])
  const [alerts, setAlerts] = useState<Alerts | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    api.customers().then(
      (c) => setCustomers(new Map(c.map((x) => [x.id, x]))),
      () => {},
    )
    api.products().then(
      (p) => setProducts(new Map(p.map((x) => [x.sku, x]))),
      () => {},
    )
  }, [])

  const refresh = useCallback(async () => {
    try {
      const [o, a] = await Promise.all([api.orders(), api.alerts()])
      setOrders(o)
      setAlerts(a)
      setOffline(false)
    } catch {
      setOffline(true)
    }
  }, [])

  useEffect(() => {
    void refresh()
    const timer = setInterval(() => void refresh(), REFRESH_MS)
    return () => clearInterval(timer)
  }, [refresh])

  const selected = useMemo(() => orders.find((o) => o.id === selectedId) ?? null, [orders, selectedId])

  return (
    <div className="app">
      <header className="topbar">
        <h1>Stockline · Order desk</h1>
        {offline ? (
          <span className="offline">API unreachable – is P1's server running on :8000?</span>
        ) : (
          <a href="http://localhost:8000/simulator" target="_blank" rel="noreferrer">
            Open WhatsApp simulator ↗
          </a>
        )}
      </header>
      <main className="layout">
        <div className="column">
          <AlertsPanel
            alerts={alerts}
            customers={customers}
            selectedId={selectedId}
            onSelectOrder={setSelectedId}
          />
          <OrdersTable
            orders={orders}
            customers={customers}
            selectedId={selectedId}
            onSelect={setSelectedId}
          />
        </div>
        <div className="column">
          {selected ? (
            <OrderDetail
              order={selected}
              customer={customers.get(selected.customer_id)}
              products={products}
              onChanged={() => void refresh()}
            />
          ) : (
            <section className="panel muted empty">
              Select an order to see its lines and the conversation.
            </section>
          )}
        </div>
      </main>
    </div>
  )
}
