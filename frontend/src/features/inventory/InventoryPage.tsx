import React, { useEffect, useState } from 'react'
import { Badge, Card, ErrorBanner, LoadingSpinner } from '../../components/ui'
import { api } from '../../services/api'
import { formatCurrency, formatDate } from '../../utils/format'

interface InvItem {
  product_id: string
  sku: string
  name: string
  category_name: string | null
  unit: string
  on_hand_qty: string
  stock_value: string
  reorder_level: string
  reorder_status: string
  sales_velocity_per_day: string
  days_of_cover: string | null
  nearest_expiry_date: string | null
  risk_flags: string[]
}

interface InvSummary {
  total_skus: number
  total_stock_value: string
  low_stock_count: number
  out_of_stock_count: number
  excess_stock_count: number
  slow_moving_count: number
  non_moving_count: number
  near_expiry_count: number
  dead_stock_value: string
  expiry_notice: string | null
  products: InvItem[]
}

export function InventoryPage() {
  const [summary, setSummary] = useState<InvSummary | null>(null)
  const [filter, setFilter] = useState<string>('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [adjusting, setAdjusting] = useState<InvItem | null>(null)
  const [adjDelta, setAdjDelta] = useState('10')
  const [adjReason, setAdjReason] = useState('Manual stock recount')

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.get<InvSummary>('/inventory/summary')
      setSummary(data)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load inventory.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const submitAdjustment = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!adjusting) return
    try {
      await api.post('/inventory/adjustments', {
        product_id: adjusting.product_id,
        quantity_delta: Number(adjDelta),
        movement_type: 'adjustment',
        reason: adjReason,
      })
      setAdjusting(null)
      load()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Adjustment failed.')
    }
  }

  if (loading) return <LoadingSpinner label="Calculating ledger balances..." />
  if (error) return <ErrorBanner message={error} onRetry={load} />
  if (!summary) return null

  const filtered =
    filter === 'all' ? summary.products : summary.products.filter((p) => p.risk_flags.includes(filter))

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink-main tracking-tight">Inventory Health</h1>
        <p className="text-sm text-ink-secondary mt-0.5">
          Live stock computed strictly from the append-only InventoryMovement ledger.
        </p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <Card className="p-4">
          <div className="text-xs text-ink-secondary">Stock Value</div>
          <div className="text-xl font-bold tabular-nums mt-1">{formatCurrency(summary.total_stock_value)}</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-ink-secondary">Low / Out of Stock</div>
          <div className="text-xl font-bold text-red-ink tabular-nums mt-1">
            {summary.low_stock_count} / {summary.out_of_stock_count}
          </div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-ink-secondary">Non-Moving</div>
          <div className="text-xl font-bold text-amber-ink tabular-nums mt-1">{summary.non_moving_count}</div>
          <div className="text-[11px] text-ink-muted">{formatCurrency(summary.dead_stock_value)} value</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-ink-secondary">Excess Stock</div>
          <div className="text-xl font-bold text-ink-main tabular-nums mt-1">{summary.excess_stock_count}</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-ink-secondary">Near Expiry</div>
          <div className="text-xl font-bold text-roast tabular-nums mt-1">{summary.near_expiry_count}</div>
        </Card>
      </div>

      {summary.expiry_notice && (
        <div className="rounded-lg bg-amber-bg text-amber-ink px-4 py-2.5 text-xs">{summary.expiry_notice}</div>
      )}

      <Card className="p-6">
        <div className="flex flex-wrap gap-2 mb-4">
          {[
            ['all', 'All SKUs'],
            ['out_of_stock', 'Out of Stock'],
            ['low_stock', 'Low Stock'],
            ['near_expiry', 'Near Expiry'],
            ['non_moving', 'Non-Moving'],
            ['slow_moving', 'Slow-Moving'],
            ['excess_stock', 'Excess Stock'],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                filter === key
                  ? 'bg-espresso text-white border-espresso'
                  : 'bg-surface-subtle text-ink-secondary border-hairline hover:border-roast/40'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-hairline text-left text-[11px] uppercase tracking-wider text-ink-muted">
                <th className="py-2.5">Product</th>
                <th className="py-2.5 text-right">On Hand</th>
                <th className="py-2.5 text-right">Value</th>
                <th className="py-2.5 text-right">Velocity/day</th>
                <th className="py-2.5 text-right">Days Cover</th>
                <th className="py-2.5">Nearest Expiry</th>
                <th className="py-2.5">Status</th>
                <th className="py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {filtered.map((item) => (
                <tr key={item.product_id} className="hover:bg-surface-subtle/70">
                  <td className="py-3">
                    <div className="font-medium text-ink-main">{item.name}</div>
                    <div className="text-xs font-mono text-ink-secondary">{item.sku}</div>
                  </td>
                  <td className="py-3 text-right tabular-nums font-medium">
                    {Number(item.on_hand_qty).toFixed(0)} {item.unit}
                  </td>
                  <td className="py-3 text-right tabular-nums text-ink-secondary">
                    {formatCurrency(item.stock_value)}
                  </td>
                  <td className="py-3 text-right tabular-nums text-ink-secondary">{item.sales_velocity_per_day}</td>
                  <td className="py-3 text-right tabular-nums text-ink-secondary">{item.days_of_cover ?? '∞'}</td>
                  <td className="py-3 text-xs text-ink-secondary">{formatDate(item.nearest_expiry_date)}</td>
                  <td className="py-3">
                    <div className="flex flex-wrap gap-1">
                      {item.risk_flags.length === 0 ? (
                        <Badge variant="success">Healthy</Badge>
                      ) : (
                        item.risk_flags.map((f) => (
                          <Badge
                            key={f}
                            variant={
                              f === 'out_of_stock' || f === 'expired'
                                ? 'danger'
                                : f === 'low_stock' || f === 'near_expiry'
                                ? 'warning'
                                : 'accent'
                            }
                          >
                            {f.replace('_', ' ')}
                          </Badge>
                        ))
                      )}
                    </div>
                  </td>
                  <td className="py-3 text-right">
                    <button
                      type="button"
                      onClick={() => {
                        setAdjusting(item)
                        setAdjDelta('10')
                        setAdjReason('Manual stock adjustment')
                      }}
                      className="text-xs font-medium text-roast hover:underline"
                    >
                      Adjust
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {adjusting && (
        <div className="fixed inset-0 bg-espresso/50 z-50 flex items-center justify-center p-4">
          <Card className="w-full max-w-md p-6">
            <h3 className="text-base font-semibold text-ink-main">Adjust Stock: {adjusting.name}</h3>
            <p className="text-xs text-ink-secondary mt-0.5 mb-4">
              Current on-hand: {Number(adjusting.on_hand_qty).toFixed(0)} {adjusting.unit}
            </p>
            <form onSubmit={submitAdjustment} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-ink-secondary mb-1">Quantity Delta (+ to add, − to remove)</label>
                <input
                  type="number"
                  required
                  value={adjDelta}
                  onChange={(e) => setAdjDelta(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-hairline text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink-secondary mb-1">Reason (audit logged)</label>
                <input
                  required
                  value={adjReason}
                  onChange={(e) => setAdjReason(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-hairline text-sm"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setAdjusting(null)} className="px-4 py-2 rounded-lg border border-hairline text-sm">
                  Cancel
                </button>
                <button type="submit" className="px-4 py-2 rounded-lg bg-roast text-white text-sm font-medium">
                  Post Movement
                </button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </div>
  )
}
