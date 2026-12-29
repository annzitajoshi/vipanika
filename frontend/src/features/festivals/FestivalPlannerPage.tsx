import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Badge, Card, ErrorBanner, LoadingSpinner } from '../../components/ui'
import { api } from '../../services/api'
import { formatCurrency, formatDate } from '../../utils/format'

interface BizEvent {
  id: string
  name: string
  event_type: string
  target_category: string | null
  start_date: string
  end_date: string
  expected_uplift: string
}

interface FestivalCombo {
  combo_id: string
  product_ids: string[]
  label: string
  support: number
  best_confidence: number
  best_lift: number
  transaction_count: number
  combined_gross_profit: string
  has_stock_risk: boolean
  products: Array<{
    product_id: string
    name: string
    sku: string
    on_hand_qty: string
    stock_status: string
  }>
}

interface EventPlan {
  name: string
  target_category: string
  duration_days: number
  expected_uplift: string
  confidence: string
  total_estimated_replenishment_cost: string
  products: Array<{
    product_id: string
    sku: string
    name: string
    on_hand_qty: string
    predicted_event_units: string
    stock_gap_units: string
    estimated_replenishment_cost: string
    suggested_order_date: string
  }>
  festival_basket_insights?: {
    data_status: string
    notice?: string | null
    pattern_source: 'festival_specific' | 'general_pattern'
    period_analyzed?: string | null
    total_transactions: number
    combinations: FestivalCombo[]
    recommendations: Array<{
      combo_id: string
      label: string
      recommendation_type: string
      pattern_source: string
      suggested_action: string
    }>
  }
}

export function FestivalPlannerPage() {
  const navigate = useNavigate()
  const [events, setEvents] = useState<BizEvent[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [plan, setPlan] = useState<EventPlan | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState({
    name: '',
    event_type: 'festival',
    target_category: 'Grains & Staples',
    start_date: '2027-01-13',
    end_date: '2027-01-17',
    expected_uplift: '0.40',
  })

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const list = await api.get<BizEvent[]>('/events')
      setEvents(list)
      if (!selectedId && list.length > 0) {
        const upcoming = list.find((e) => e.start_date >= new Date().toISOString().slice(0, 10)) || list[0]
        setSelectedId(upcoming.id)
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load events.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  useEffect(() => {
    if (!selectedId) return
    api.get<EventPlan>(`/events/${selectedId}/plan`).then(setPlan).catch(() => {})
  }, [selectedId])

  const createEvent = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const ev = await api.post<BizEvent>('/events', {
        ...form,
        expected_uplift: Number(form.expected_uplift),
      })
      setShowAdd(false)
      setSelectedId(ev.id)
      load()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not create event.')
    }
  }

  if (loading) return <LoadingSpinner />

  const basketInsights = plan?.festival_basket_insights

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink-main tracking-tight">Festival Planner</h1>
          <p className="text-sm text-ink-secondary mt-0.5">
            Plan stock gaps, festival-specific product combinations, and supplier order dates for Onam, Vishu, Christmas, Eid, and local events.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(!showAdd)}
          className="px-4 py-2 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold"
        >
          {showAdd ? 'Cancel' : '+ Add Event'}
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {showAdd && (
        <Card className="p-5">
          <form onSubmit={createEvent} className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <input required placeholder="Event name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required placeholder="Category" value={form.target_category} onChange={(e) => setForm({ ...form, target_category: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required type="number" step="0.05" placeholder="Uplift (e.g. 0.40)" value={form.expected_uplift} onChange={(e) => setForm({ ...form, expected_uplift: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <button type="submit" className="px-4 py-2 rounded-lg bg-espresso text-white text-sm font-semibold">
              Save Event
            </button>
          </form>
        </Card>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-4 p-4 space-y-2">
          <h2 className="text-sm font-semibold text-ink-main px-2 py-1">Event Calendar ({events.length})</h2>
          <div className="max-h-[540px] overflow-y-auto space-y-1.5">
            {events.map((ev) => (
              <button
                key={ev.id}
                type="button"
                onClick={() => setSelectedId(ev.id)}
                className={`w-full text-left p-3 rounded-lg border transition-colors ${
                  selectedId === ev.id
                    ? 'bg-cream-tint border-roast/40'
                    : 'bg-surface border-hairline hover:bg-surface-subtle'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-ink-main">{ev.name}</span>
                  <Badge variant="accent">+{(Number(ev.expected_uplift) * 100).toFixed(0)}%</Badge>
                </div>
                <div className="text-xs text-ink-secondary mt-1">
                  {formatDate(ev.start_date)} → {formatDate(ev.end_date)} · {ev.target_category || 'All'}
                </div>
              </button>
            ))}
          </div>
        </Card>

        <div className="lg:col-span-8 space-y-6">
          <Card className="p-6">
            {!plan ? (
              <p className="text-sm text-ink-secondary py-8 text-center">Select an event to inspect replenishment gaps.</p>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-base font-semibold text-ink-main">{plan.name} — Stock Gap Plan</h2>
                    <p className="text-xs text-ink-secondary">
                      Category: {plan.target_category} · {plan.duration_days} days · Uplift assumption +{(Number(plan.expected_uplift) * 100).toFixed(0)}% · Confidence: {plan.confidence}
                    </p>
                  </div>
                  <div className="text-right">
                    <div className="text-[11px] text-ink-secondary">Est. Replenishment Cost</div>
                    <div className="text-lg font-bold tabular-nums text-roast">
                      {formatCurrency(plan.total_estimated_replenishment_cost, 'INR', 2)}
                    </div>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-hairline text-left text-[11px] uppercase tracking-wider text-ink-muted">
                        <th className="py-2.5">Product</th>
                        <th className="py-2.5 text-right">On Hand</th>
                        <th className="py-2.5 text-right">Predicted</th>
                        <th className="py-2.5 text-right">Stock Gap</th>
                        <th className="py-2.5 text-right">Order By</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-hairline">
                      {plan.products.map((p) => (
                        <tr key={p.product_id} className="hover:bg-surface-subtle/70">
                          <td className="py-3">
                            <div className="font-medium text-ink-main">{p.name}</div>
                            <div className="text-xs font-mono text-ink-secondary">{p.sku}</div>
                          </td>
                          <td className="py-3 text-right tabular-nums">{Number(p.on_hand_qty).toFixed(0)}</td>
                          <td className="py-3 text-right tabular-nums font-medium">{Number(p.predicted_event_units).toFixed(0)}</td>
                          <td className="py-3 text-right tabular-nums">
                            <Badge variant={Number(p.stock_gap_units) > 0 ? 'warning' : 'success'}>
                              {Number(p.stock_gap_units) > 0 ? `+${Number(p.stock_gap_units).toFixed(0)}` : 'Covered'}
                            </Badge>
                          </td>
                          <td className="py-3 text-right text-xs text-ink-secondary">{formatDate(p.suggested_order_date)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </Card>

          {/* Festival Basket Intelligence */}
          {basketInsights && (
            <Card className="p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold text-ink-main">Festival Basket Intelligence</h2>
                  <p className="text-xs text-ink-secondary mt-0.5">
                    Co-purchased product combinations & bundle opportunities
                    {basketInsights.period_analyzed ? ` (${basketInsights.period_analyzed}, ${basketInsights.total_transactions} baskets)` : ''}.
                  </p>
                </div>
                <Badge variant={basketInsights.pattern_source === 'festival_specific' ? 'success' : 'accent'}>
                  {basketInsights.pattern_source === 'festival_specific' ? 'Festival-specific pattern' : 'General pattern'}
                </Badge>
              </div>

              {basketInsights.combinations.length === 0 ? (
                <p className="text-sm text-ink-secondary py-4 text-center">
                  {basketInsights.notice || 'Insufficient transaction data for combination insights.'}
                </p>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {basketInsights.combinations.slice(0, 6).map((c) => {
                    const rec = basketInsights.recommendations.find((r) => r.combo_id === c.combo_id)
                    return (
                      <div key={c.combo_id} className="p-4 rounded-xl bg-surface-subtle border border-hairline flex flex-col justify-between gap-3">
                        <div className="space-y-2">
                          <div className="flex items-start justify-between gap-2">
                            <div className="text-sm font-semibold text-ink-main">{c.label}</div>
                            <Badge variant={c.has_stock_risk ? 'warning' : 'success'}>
                              {c.has_stock_risk ? 'Stock risk' : 'In stock'}
                            </Badge>
                          </div>
                          <div className="flex flex-wrap gap-3 text-xs text-ink-secondary tabular-nums">
                            <span>Support: <strong className="text-ink-main">{(c.support * 100).toFixed(1)}%</strong></span>
                            <span>Conf: <strong className="text-ink-main">{(c.best_confidence * 100).toFixed(0)}%</strong></span>
                            <span>Lift: <strong className="text-emerald-ink">{c.best_lift}x</strong></span>
                            <span>{c.transaction_count} tx</span>
                          </div>
                          <div className="text-xs text-ink-secondary">
                            Combined GP: <strong className="text-ink-main">{formatCurrency(c.combined_gross_profit, 'INR', 2)}</strong>
                          </div>
                          {rec && <p className="text-xs text-ink-secondary">{rec.suggested_action}</p>}
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            navigate(
                              `/simulator?scenario=product_bundle&products=${encodeURIComponent(
                                c.product_ids.join(',')
                              )}&support=${c.support}&conf=${c.best_confidence}&lift=${c.best_lift}&label=${encodeURIComponent(c.label)}`
                            )
                          }
                          className="w-full py-2 rounded-lg bg-roast hover:bg-roast-hover text-white text-xs font-semibold transition-colors"
                        >
                          Simulate Bundle →
                        </button>
                      </div>
                    )
                  })}
                </div>
              )}
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
