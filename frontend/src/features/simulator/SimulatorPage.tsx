import React, { useEffect, useState } from 'react'
import { Badge, Card, ErrorBanner } from '../../components/ui'
import { api } from '../../services/api'
import { formatCurrency } from '../../utils/format'

interface ProductOpt {
  id: string
  sku: string
  name: string
  selling_price: string
  cost_price: string
}

interface ScenarioRes {
  id: string | null
  name: string
  scenario_type: string
  results_json: {
    metrics: Record<string, { baseline: string; scenario: string; delta_abs: string; delta_pct: string | null }>
    sensitivity_band?: Record<string, string>
    stockout_risk?: string | boolean
    break_even_uplift_pct?: string
    suggested_order_qty?: string
  }
}

const SCENARIO_TABS = [
  { id: 'price_change', label: 'Price Change' },
  { id: 'discount_campaign', label: 'Discount Campaign' },
  { id: 'reorder_decision', label: 'Reorder Decision' },
  { id: 'festival_demand', label: 'Festival Demand' },
  { id: 'clear_dead_stock', label: 'Clear Dead Stock' },
  { id: 'cost_increase', label: 'Cost Increase' },
] as const

export function SimulatorPage() {
  const [products, setProducts] = useState<ProductOpt[]>([])
  const [scenarioType, setScenarioType] = useState<(typeof SCENARIO_TABS)[number]['id']>('price_change')
  const [productId, setProductId] = useState('')
  const [valueA, setValueA] = useState(5)
  const [valueB, setValueB] = useState(20)
  const [result, setResult] = useState<ScenarioRes | null>(null)
  const [savedList, setSavedList] = useState<ScenarioRes[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<{ items: ProductOpt[] }>('/products?page=1&page_size=200').then((r) => {
      setProducts(r.items)
      if (r.items.length > 0) setProductId(r.items[0].id)
    })
    api.get<ScenarioRes[]>('/scenarios').then(setSavedList).catch(() => {})
  }, [])

  const buildInputs = (): Record<string, number> => {
    switch (scenarioType) {
      case 'price_change':
        return { price_change_pct: valueA, elasticity: -0.8 }
      case 'discount_campaign':
        return { discount_pct: Math.max(0, valueA), duration_days: 7, expected_uplift_pct: valueB }
      case 'reorder_decision':
        return { order_qty: Math.max(0, valueB), planning_horizon_days: 30 }
      case 'festival_demand':
        return { event_days: 7, uplift_pct: Math.max(0, valueB) }
      case 'clear_dead_stock':
        return { markdown_pct: Math.max(0, valueA), target_clearance_pct: Math.min(100, Math.max(10, valueB)) }
      case 'cost_increase':
        return { supplier_cost_change_pct: valueA }
    }
  }

  const run = async (save = false) => {
    setError('')
    try {
      const res = await api.post<ScenarioRes>('/scenarios', {
        name: `${scenarioType.replace('_', ' ')} (${valueA}/${valueB})`,
        scenario_type: scenarioType,
        product_id: productId || null,
        inputs: buildInputs(),
        save,
      })
      setResult(res)
      if (save) {
        api.get<ScenarioRes[]>('/scenarios').then(setSavedList).catch(() => {})
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Simulation failed.')
    }
  }

  useEffect(() => {
    if (productId) run(false)
  }, [scenarioType, productId, valueA, valueB])

  const formatSimLabel = (key: string) =>
    key
      .replace(/_pct$/, ' %')
      .replace(/_/g, ' ')

  const formatSimVal = (key: string, val: string) => {
    if (key.includes('pct')) return `${val}%`
    if (key.includes('unit_price') || key.includes('unit_cost') || key.includes('selling_price'))
      return formatCurrency(val, 'INR', 2)
    if (key.includes('units') || key.includes('days')) return val
    return formatCurrency(val, 'INR', 2)
  }

  const metricsEntries = result ? Object.entries(result.results_json.metrics) : []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink-main tracking-tight">What-if Simulator</h1>
          <p className="text-sm text-ink-secondary mt-0.5">
            Test pricing, discount, and stock order changes before committing cash. Live stock is never modified.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => {
              setValueA(5)
              setValueB(20)
            }}
            className="px-3.5 py-2 rounded-lg border border-hairline bg-surface text-xs font-medium hover:bg-surface-subtle"
          >
            ↺ Reset
          </button>
          <button
            type="button"
            onClick={() => run(true)}
            className="px-4 py-2 rounded-lg bg-roast hover:bg-roast-hover text-white text-xs font-semibold"
          >
            Save Snapshot
          </button>
        </div>
      </div>

      {/* Scenario Selector Tabs */}
      <div className="flex flex-wrap gap-2">
        {SCENARIO_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setScenarioType(t.id)}
            className={`px-3.5 py-2 rounded-lg text-xs font-semibold border transition-colors ${
              scenarioType === t.id
                ? 'bg-espresso text-white border-espresso'
                : 'bg-surface text-ink-secondary border-hairline hover:border-roast/40'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && <ErrorBanner message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Controls */}
        <Card className="lg:col-span-5 p-6 space-y-6">
          <div>
            <h2 className="text-base font-semibold text-ink-main">Adjust Business Levers</h2>
            <p className="text-xs text-ink-secondary mt-0.5">Move the sliders to see how outcomes respond.</p>
          </div>

          <div>
            <label className="block text-xs font-medium text-ink-secondary mb-1">Target Product</label>
            <select
              value={productId}
              onChange={(e) => setProductId(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm"
            >
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} (₹{p.selling_price} / cost ₹{p.cost_price})
                </option>
              ))}
            </select>
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-2">
              <span className="text-ink-secondary">
                {scenarioType === 'price_change'
                  ? 'Selling Price Change (%)'
                  : scenarioType === 'cost_increase'
                  ? 'Supplier Cost Change (%)'
                  : scenarioType === 'discount_campaign' || scenarioType === 'clear_dead_stock'
                  ? 'Discount / Markdown (%)'
                  : 'Reference Adjustment (%)'}
              </span>
              <span className="font-bold text-roast tabular-nums">{valueA}%</span>
            </div>
            <input
              type="range"
              min={scenarioType === 'price_change' || scenarioType === 'cost_increase' ? -15 : 0}
              max={scenarioType === 'clear_dead_stock' ? 50 : 30}
              value={valueA}
              onChange={(e) => setValueA(Number(e.target.value))}
              className="w-full vipanika-slider"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-2">
              <span className="text-ink-secondary">
                {scenarioType === 'reorder_decision'
                  ? 'Order Quantity (units)'
                  : scenarioType === 'clear_dead_stock'
                  ? 'Target Clearance (%)'
                  : 'Expected Demand Uplift (%)'}
              </span>
              <span className="font-bold text-roast tabular-nums">
                {valueB}
                {scenarioType === 'reorder_decision' ? ' units' : '%'}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={scenarioType === 'reorder_decision' ? 200 : 100}
              value={valueB}
              onChange={(e) => setValueB(Number(e.target.value))}
              className="w-full vipanika-slider"
            />
          </div>
        </Card>

        {/* Baseline vs Simulated Outcome */}
        <div className="lg:col-span-7 grid grid-cols-1 md:grid-cols-2 gap-5">
          <Card className="p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-xs font-bold uppercase tracking-wider text-ink-secondary">Current Baseline</h3>
              <Badge>Live Read-Only</Badge>
            </div>
            <div className="space-y-4">
              {metricsEntries.map(([key, m]) => (
                <div key={key} className="flex items-baseline justify-between gap-2">
                  <span className="text-sm text-ink-secondary capitalize">{formatSimLabel(key)}</span>
                  <span className="text-lg font-bold tabular-nums text-ink-main">
                    {formatSimVal(key, m.baseline)}
                  </span>
                </div>
              ))}
            </div>
          </Card>

          <Card className="p-6 border-2 border-roast/50 bg-cream-tint/20">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-xs font-bold uppercase tracking-wider text-roast">Simulated Outcome</h3>
              <Badge variant="accent">Live Estimate</Badge>
            </div>
            <div className="space-y-4">
              {metricsEntries.map(([key, m]) => {
                const delta = Number(m.delta_abs)
                return (
                  <div key={key} className="flex items-baseline justify-between gap-2">
                    <span className="text-sm text-ink-secondary capitalize">{formatSimLabel(key)}</span>
                    <div className="text-right">
                      <div className="text-lg font-bold tabular-nums text-ink-main">
                        {formatSimVal(key, m.scenario)}
                      </div>
                      <div className={`text-xs font-medium tabular-nums ${delta >= 0 ? 'text-emerald-ink' : 'text-red-ink'}`}>
                        {delta >= 0 ? '+' : ''}
                        {m.delta_abs}
                        {m.delta_pct ? ` (${m.delta_pct}%)` : ''}
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          </Card>
        </div>
      </div>

      {savedList.length > 0 && (
        <Card className="p-6">
          <h2 className="text-base font-semibold text-ink-main mb-3">Saved Snapshots</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {savedList.slice(0, 6).map((s, i) => (
              <div key={s.id || i} className="p-3.5 rounded-lg bg-surface-subtle border border-hairline text-xs">
                <div className="font-semibold text-ink-main">{s.name}</div>
                <div className="text-ink-secondary capitalize mt-0.5">{s.scenario_type.replace('_', ' ')}</div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  )
}
