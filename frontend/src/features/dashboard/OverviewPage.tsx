import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useAuth } from '../../app/AuthContext'
import { Badge, Card, EmptyState, ErrorBanner, LoadingSpinner } from '../../components/ui'
import { api } from '../../services/api'
import { formatCurrency, formatDate, getRangeDates } from '../../utils/format'

interface OverviewData {
  start_date: string
  end_date: string
  currency: string
  revenue: { current: string; previous: string; delta_abs: string; delta_pct: string | null }
  orders: { current: string; previous: string; delta_abs: string; delta_pct: string | null }
  gross_profit: { current: string; previous: string; delta_abs: string; delta_pct: string | null }
  gross_margin_pct: { current: string; previous: string }
  average_order_value: { current: string }
  receivables_outstanding: string
  overdue_receivables: string
  stock_value: string
  low_stock_count: number
  non_moving_count: number
  near_expiry_count: number
  sales_trend: Array<{ date: string; revenue: string; gross_profit: string; orders: number }>
  top_products: Array<{ product_id: string; name: string; sku: string; units: string; revenue: string }>
  data_status: string
}

interface InvProduct {
  product_id: string
  sku: string
  name: string
  on_hand_qty: string
  reorder_status: string
  risk_flags: string[]
}

interface Rec {
  id: string
  title: string
  rec_type: string
  severity: string
  suggested_action: string
  status: string
}

interface SaleItem {
  id: string
  invoice_no: string
  sold_at: string
  payment_mode: string
  status: string
  total: string
  items: unknown[]
}

export function OverviewPage() {
  const { user, dateRangeDays } = useAuth()
  const [overview, setOverview] = useState<OverviewData | null>(null)
  const [alerts, setAlerts] = useState<InvProduct[]>([])
  const [recs, setRecs] = useState<Rec[]>([])
  const [sales, setSales] = useState<SaleItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const { start_date, end_date } = getRangeDates(dateRangeDays)
      const [ov, inv, recList, saleList] = await Promise.all([
        api.get<OverviewData>(`/analytics/overview?start_date=${start_date}&end_date=${end_date}`),
        api.get<{ products: InvProduct[] }>('/inventory/summary'),
        api.get<Rec[]>('/recommendations?status=new'),
        api.get<{ items: SaleItem[] }>('/sales?page=1&page_size=6'),
      ])
      setOverview(ov)
      setAlerts(
        inv.products.filter(
          (p) =>
            p.risk_flags.includes('out_of_stock') ||
            p.risk_flags.includes('low_stock') ||
            p.risk_flags.includes('near_expiry')
        )
      )
      setRecs(recList.slice(0, 3))
      setSales(saleList.items)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [dateRangeDays])

  if (loading) return <LoadingSpinner label="Loading business twin overview..." />
  if (error) return <ErrorBanner message={error} onRetry={load} />
  if (!overview) return null

  const cur = overview.currency || user?.business?.currency || 'INR'
  const chartData = overview.sales_trend.map((p) => ({
    date: p.date.slice(5),
    revenue: Number(p.revenue),
    grossProfit: Number(p.gross_profit),
  }))

  const deltaBadge = (pct: string | null) => {
    if (pct === null) return <span className="text-xs text-ink-secondary">—</span>
    const n = Number(pct)
    const up = n >= 0
    return (
      <span className={`text-xs font-medium tabular-nums ${up ? 'text-emerald-ink' : 'text-red-ink'}`}>
        {up ? '↑' : '↓'} {Math.abs(n).toFixed(1)}%
      </span>
    )
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink-main tracking-tight">Good morning!</h1>
        <p className="text-sm text-ink-secondary mt-0.5">
          Here is your business performance from {formatDate(overview.start_date)} to {formatDate(overview.end_date)}.
        </p>
      </div>

      {/* Empty State Banner before CSV upload */}
      {overview.data_status === 'empty' && sales.length === 0 && (
        <Card>
          <EmptyState
            icon="cloud_upload"
            title="Upload your business CSVs to activate your digital twin"
            description="Your dashboard, forecasts, recommendations, and AI copilot populate automatically once you upload products, opening stock, and sales history."
            action={
              <Link
                to="/upload"
                className="inline-flex items-center px-4 py-2 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-medium"
              >
                Go to Data Upload →
              </Link>
            }
          />
        </Card>
      )}

      {/* 4 KPI Cards (Stitch Spacious Minimal Layout) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">
        <Card className="p-5">
          <div className="text-xs font-medium text-ink-secondary">Total Revenue</div>
          <div className="mt-2 flex items-baseline justify-between gap-2">
            <span className="text-2xl font-bold text-ink-main tabular-nums">
              {formatCurrency(overview.revenue.current, cur)}
            </span>
            {deltaBadge(overview.revenue.delta_pct)}
          </div>
        </Card>

        <Card className="p-5">
          <div className="text-xs font-medium text-ink-secondary">Gross Profit</div>
          <div className="mt-2 flex items-baseline justify-between gap-2">
            <span className="text-2xl font-bold text-ink-main tabular-nums">
              {formatCurrency(overview.gross_profit.current, cur)}
            </span>
            {deltaBadge(overview.gross_profit.delta_pct)}
          </div>
          <div className="text-[11px] text-ink-muted mt-1 tabular-nums">
            {overview.gross_margin_pct.current}% gross margin (excl. expenses)
          </div>
        </Card>

        <Card className="p-5">
          <div className="text-xs font-medium text-ink-secondary">Total Sales</div>
          <div className="mt-2 flex items-baseline justify-between gap-2">
            <span className="text-2xl font-bold text-ink-main tabular-nums">
              {Number(overview.orders.current).toLocaleString('en-IN')}
            </span>
            {deltaBadge(overview.orders.delta_pct)}
          </div>
          <div className="text-[11px] text-ink-muted mt-1 tabular-nums">
            Avg ticket {formatCurrency(overview.average_order_value.current, cur)}
          </div>
        </Card>

        <Card className="p-5">
          <div className="text-xs font-medium text-ink-secondary">Inventory Value</div>
          <div className="mt-2 flex items-baseline justify-between gap-2">
            <span className="text-2xl font-bold text-ink-main tabular-nums">
              {formatCurrency(overview.stock_value, cur)}
            </span>
            <span className="text-xs font-medium text-amber-ink">
              {overview.low_stock_count} low
            </span>
          </div>
          <div className="text-[11px] text-ink-muted mt-1 tabular-nums">
            Overdue credit {formatCurrency(overview.overdue_receivables, cur)}
          </div>
        </Card>
      </div>

      {/* Revenue Trend Chart */}
      <Card className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-semibold text-ink-main">Revenue Trend</h2>
            <p className="text-xs text-ink-secondary mt-0.5">
              Daily net revenue (solid espresso) and gross profit (dashed roast brown)
            </p>
          </div>
          <div className="flex items-center gap-4 text-xs text-ink-secondary">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-espresso inline-block" />
              Net Revenue
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-4 border-t-2 border-dashed border-roast inline-block" />
              Gross Profit
            </span>
          </div>
        </div>
        <div className="h-64 w-full">
          {chartData.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5DDD0" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#6B584C' }} tickLine={false} axisLine={{ stroke: '#E5DDD0' }} />
                <YAxis tick={{ fontSize: 11, fill: '#6B584C' }} tickLine={false} axisLine={false} tickFormatter={(v) => `₹${v}`} width={58} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#3B261D',
                    border: 'none',
                    borderRadius: 8,
                    color: '#FFFDF9',
                    fontSize: 12,
                  }}
                  labelStyle={{ color: '#F3E8DC', fontWeight: 600, marginBottom: 4 }}
                  itemStyle={{ color: '#FFFDF9' }}
                  formatter={(v: number) => formatCurrency(v, cur, 2)}
                />
                <Line type="monotone" dataKey="revenue" name="Revenue" stroke="#3B261D" strokeWidth={2.2} dot={false} />
                <Line type="monotone" dataKey="grossProfit" name="Gross Profit" stroke="#784D25" strokeWidth={1.8} strokeDasharray="5 4" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-full flex items-center justify-center text-sm text-ink-secondary">
              No sales data in selected period.
            </div>
          )}
        </div>
      </Card>

      {/* Two-column: Inventory Alerts + AI Business Recommendations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-ink-main">Inventory Alerts</h2>
            <Link to="/inventory" className="text-xs font-medium text-roast hover:underline">
              View all
            </Link>
          </div>
          {alerts.length === 0 ? (
            <p className="text-sm text-ink-secondary py-6 text-center">No urgent stock alerts.</p>
          ) : (
            <div className="divide-y divide-hairline">
              {alerts.slice(0, 5).map((item) => {
                const isOos = item.risk_flags.includes('out_of_stock')
                const isLow = item.risk_flags.includes('low_stock')
                return (
                  <div key={item.product_id} className="py-3 flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-ink-main truncate">{item.name}</div>
                      <div className="text-xs text-ink-secondary tabular-nums">
                        {Number(item.on_hand_qty).toFixed(0)} remaining ·{' '}
                        <span className="font-mono">{item.sku}</span>
                      </div>
                    </div>
                    <Badge variant={isOos ? 'danger' : isLow ? 'warning' : 'accent'}>
                      {isOos ? 'Critical' : isLow ? 'Low Stock' : 'Near Expiry'}
                    </Badge>
                  </div>
                )
              })}
            </div>
          )}
        </Card>

        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-ink-main">AI Business Recommendations</h2>
            <Link to="/copilot" className="text-xs font-medium text-roast hover:underline">
              Ask Copilot
            </Link>
          </div>
          {recs.length === 0 ? (
            <div className="text-center py-6">
              <p className="text-sm text-ink-secondary">No pending recommendations generated yet.</p>
              <button
                type="button"
                onClick={async () => {
                  const list = await api.post<Rec[]>('/recommendations/refresh')
                  setRecs(list.filter((r) => r.status === 'new').slice(0, 3))
                }}
                className="mt-3 px-3 py-1.5 rounded-md bg-roast text-white text-xs font-medium hover:bg-roast-hover"
              >
                Generate Recommendations
              </button>
            </div>
          ) : (
            <div className="divide-y divide-hairline">
              {recs.map((rec) => (
                <div key={rec.id} className="py-3 flex items-start justify-between gap-4">
                  <div>
                    <div className="text-sm font-medium text-ink-main">{rec.title}</div>
                    <p className="text-xs text-ink-secondary mt-0.5 line-clamp-2">{rec.suggested_action}</p>
                  </div>
                  <Link
                    to={rec.rec_type === 'credit_reminder' ? '/customers' : rec.rec_type === 'festival_prep' ? '/festivals' : '/simulator'}
                    className="px-3 py-1.5 rounded-md bg-roast text-white text-xs font-medium shrink-0 hover:bg-roast-hover"
                  >
                    Review
                  </Link>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Top Products Table */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-ink-main">Top Products</h2>
          <span className="text-xs text-ink-secondary">Last {dateRangeDays} Days</span>
        </div>
        {overview.top_products.length === 0 ? (
          <p className="text-sm text-ink-secondary py-6 text-center">No sales yet in this range.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-hairline text-left text-[11px] uppercase tracking-wider text-ink-muted">
                  <th className="py-2.5 font-semibold">Product Name</th>
                  <th className="py-2.5 font-semibold">SKU</th>
                  <th className="py-2.5 font-semibold text-right">Units Sold</th>
                  <th className="py-2.5 font-semibold text-right">Revenue</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {overview.top_products.slice(0, 6).map((p) => (
                  <tr key={p.product_id} className="hover:bg-surface-subtle/70">
                    <td className="py-3 font-medium text-ink-main">{p.name}</td>
                    <td className="py-3 font-mono text-xs text-ink-secondary">{p.sku}</td>
                    <td className="py-3 text-right tabular-nums text-ink-secondary">
                      {Number(p.units).toFixed(0)}
                    </td>
                    <td className="py-3 text-right tabular-nums font-semibold text-ink-main">
                      {formatCurrency(p.revenue, cur)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Recent Transactions */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-ink-main">Recent Transactions</h2>
          <Link to="/sales" className="text-xs font-medium text-roast hover:underline">
            View all
          </Link>
        </div>
        {sales.length === 0 ? (
          <p className="text-sm text-ink-secondary py-6 text-center">No transactions posted yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-hairline text-left text-[11px] uppercase tracking-wider text-ink-muted">
                  <th className="py-2.5 font-semibold">Invoice ID</th>
                  <th className="py-2.5 font-semibold">Date</th>
                  <th className="py-2.5 font-semibold">Payment</th>
                  <th className="py-2.5 font-semibold text-right">Amount</th>
                  <th className="py-2.5 font-semibold text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {sales.map((s) => (
                  <tr key={s.id} className="hover:bg-surface-subtle/70">
                    <td className="py-3 font-mono text-xs font-medium text-ink-main">{s.invoice_no}</td>
                    <td className="py-3 text-ink-secondary">{formatDate(s.sold_at)}</td>
                    <td className="py-3 uppercase text-xs text-ink-secondary">{s.payment_mode}</td>
                    <td className="py-3 text-right tabular-nums font-semibold text-ink-main">
                      {formatCurrency(s.total, cur, 2)}
                    </td>
                    <td className="py-3 text-right">
                      <Badge variant={s.status === 'completed' ? 'success' : s.status === 'voided' ? 'danger' : 'warning'}>
                        {s.status}
                      </Badge>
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
