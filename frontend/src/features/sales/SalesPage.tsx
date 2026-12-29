import React, { useEffect, useState } from 'react'
import { Badge, Card, ErrorBanner, LoadingSpinner } from '../../components/ui'
import { api } from '../../services/api'
import { formatCurrency, formatDate } from '../../utils/format'

interface Sale {
  id: string
  invoice_no: string
  sold_at: string
  payment_mode: string
  status: string
  total: string
  paid_amount: string
}

interface Purchase {
  id: string
  invoice_no: string
  purchased_at: string
  status: string
  total: string
}

interface ProductOpt {
  id: string
  sku: string
  name: string
  selling_price: string
  stock_on_hand: string | null
}

export function SalesPage() {
  const [tab, setTab] = useState<'sales' | 'purchases'>('sales')
  const [sales, setSales] = useState<Sale[]>([])
  const [purchases, setPurchases] = useState<Purchase[]>([])
  const [products, setProducts] = useState<ProductOpt[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [saleProd, setSaleProd] = useState('')
  const [saleQty, setSaleQty] = useState('1')
  const [payMode, setPayMode] = useState<'cash' | 'upi' | 'card'>('upi')

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const [sRes, pRes, prodRes] = await Promise.all([
        api.get<{ items: Sale[] }>('/sales?page=1&page_size=40'),
        api.get<{ items: Purchase[] }>('/purchases?page=1&page_size=40'),
        api.get<{ items: ProductOpt[] }>('/products?page=1&page_size=200'),
      ])
      setSales(sRes.items)
      setPurchases(pRes.items)
      setProducts(prodRes.items)
      if (!saleProd && prodRes.items.length > 0) setSaleProd(prodRes.items[0].id)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load transactions.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const recordSale = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api.post('/sales', {
        payment_mode: payMode,
        idempotency_key: `ui-${Date.now()}`,
        items: [{ product_id: saleProd, quantity: Number(saleQty) }],
      })
      load()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not post sale.')
    }
  }

  const voidSale = async (id: string) => {
    try {
      await api.post(`/sales/${id}/void`, { reason: 'Voided by owner via web UI' })
      load()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not void sale.')
    }
  }

  const receivePo = async (id: string) => {
    try {
      await api.post(`/purchases/${id}/receive`, {})
      load()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not receive purchase.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink-main tracking-tight">Sales & Purchases</h1>
          <p className="text-sm text-ink-secondary mt-0.5">
            Record transactions with automatic ledger updates and compensating returns/voids.
          </p>
        </div>
        <div className="flex rounded-lg bg-surface border border-hairline p-1">
          <button
            type="button"
            onClick={() => setTab('sales')}
            className={`px-4 py-1.5 rounded-md text-xs font-semibold ${tab === 'sales' ? 'bg-espresso text-white' : 'text-ink-secondary'}`}
          >
            Sales ({sales.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('purchases')}
            className={`px-4 py-1.5 rounded-md text-xs font-semibold ${tab === 'purchases' ? 'bg-espresso text-white' : 'text-ink-secondary'}`}
          >
            Purchases ({purchases.length})
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {tab === 'sales' && (
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-ink-main mb-3">Quick Record Sale</h2>
          <form onSubmit={recordSale} className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <select
              value={saleProd}
              onChange={(e) => setSaleProd(e.target.value)}
              className="sm:col-span-2 px-3 py-2 rounded-lg border border-hairline text-sm bg-surface"
            >
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} — ₹{p.selling_price} (on hand: {Number(p.stock_on_hand || 0).toFixed(0)})
                </option>
              ))}
            </select>
            <div className="flex gap-2">
              <input
                type="number"
                min="1"
                required
                value={saleQty}
                onChange={(e) => setSaleQty(e.target.value)}
                className="w-20 px-3 py-2 rounded-lg border border-hairline text-sm"
              />
              <select
                value={payMode}
                onChange={(e) => setPayMode(e.target.value as 'cash' | 'upi' | 'card')}
                className="flex-1 px-2 py-2 rounded-lg border border-hairline text-sm bg-surface"
              >
                <option value="upi">UPI</option>
                <option value="cash">Cash</option>
                <option value="card">Card</option>
              </select>
            </div>
            <button type="submit" className="px-4 py-2 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold">
              Post Sale
            </button>
          </form>
        </Card>
      )}

      <Card className="p-6">
        {loading ? (
          <LoadingSpinner />
        ) : tab === 'sales' ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-hairline text-left text-[11px] uppercase tracking-wider text-ink-muted">
                  <th className="py-2.5">Invoice</th>
                  <th className="py-2.5">Date</th>
                  <th className="py-2.5">Payment</th>
                  <th className="py-2.5 text-right">Total</th>
                  <th className="py-2.5">Status</th>
                  <th className="py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {sales.map((s) => (
                  <tr key={s.id} className="hover:bg-surface-subtle/70">
                    <td className="py-3 font-mono text-xs font-medium">{s.invoice_no}</td>
                    <td className="py-3 text-ink-secondary">{formatDate(s.sold_at)}</td>
                    <td className="py-3 uppercase text-xs text-ink-secondary">{s.payment_mode}</td>
                    <td className="py-3 text-right tabular-nums font-semibold">{formatCurrency(s.total, 'INR', 2)}</td>
                    <td className="py-3">
                      <Badge variant={s.status === 'completed' ? 'success' : s.status === 'voided' ? 'danger' : 'warning'}>
                        {s.status}
                      </Badge>
                    </td>
                    <td className="py-3 text-right">
                      {s.status === 'completed' && (
                        <button type="button" onClick={() => voidSale(s.id)} className="text-xs font-medium text-red-ink hover:underline">
                          Void
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-hairline text-left text-[11px] uppercase tracking-wider text-ink-muted">
                  <th className="py-2.5">Purchase ID</th>
                  <th className="py-2.5">Date</th>
                  <th className="py-2.5 text-right">Total</th>
                  <th className="py-2.5">Status</th>
                  <th className="py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {purchases.map((p) => (
                  <tr key={p.id} className="hover:bg-surface-subtle/70">
                    <td className="py-3 font-mono text-xs font-medium">{p.invoice_no}</td>
                    <td className="py-3 text-ink-secondary">{formatDate(p.purchased_at)}</td>
                    <td className="py-3 text-right tabular-nums font-semibold">{formatCurrency(p.total, 'INR', 2)}</td>
                    <td className="py-3">
                      <Badge variant={p.status === 'received' ? 'success' : 'warning'}>{p.status}</Badge>
                    </td>
                    <td className="py-3 text-right">
                      {p.status === 'draft' && (
                        <button type="button" onClick={() => receivePo(p.id)} className="px-3 py-1 rounded-md bg-roast text-white text-xs font-medium">
                          Receive Stock
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
