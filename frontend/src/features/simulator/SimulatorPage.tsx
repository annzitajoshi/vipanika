import React, { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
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

interface BasketCombo {
  combo_id: string
  product_ids: string[]
  label: string
  support: number
  best_confidence: number
  best_lift: number
  transaction_count: number
  combined_gross_profit: string
  has_stock_risk: boolean
}

interface MarketBasketResponse {
  data_status: string
  notice?: string | null
  frequent_combinations: BasketCombo[]
}

interface ScenarioRes {
  id: string | null
  name: string
  scenario_type: string
  results_json: {
    metrics: Record<string, { baseline: string; scenario: string; delta_abs: string; delta_pct: string | null }>
    sensitivity_band?: Record<string, string>
    stockout_risk?: string | boolean
    bottleneck_products?: string[]
    bundle_pricing?: {
      combined_list_price: string
      bundle_offer_price: string
      combined_unit_cost: string
      margin_per_bundle: string
    }
    stock_checks?: Array<{
      product_id: string
      name: string
      sku: string
      on_hand_qty: string
      projected_needed_qty: string
      additional_stock_required: string
      stockout_risk: boolean
    }>
    break_even_uplift_pct?: string
    suggested_order_qty?: string
  }
}

const SCENARIO_TABS = [
  { id: 'price_change', label: 'Price Change' },
  { id: 'discount_campaign', label: 'Discount Campaign' },
  { id: 'product_bundle', label: 'Product Bundle' },
  { id: 'reorder_decision', label: 'Reorder Decision' },
  { id: 'festival_demand', label: 'Festival Demand' },
  { id: 'clear_dead_stock', label: 'Clear Dead Stock' },
  { id: 'cost_increase', label: 'Cost Increase' },
] as const

export function SimulatorPage() {
  const [searchParams] = useSearchParams()
  const [products, setProducts] = useState<ProductOpt[]>([])
  const [combos, setCombos] = useState<BasketCombo[]>([])
  const [mbaStatus, setMbaStatus] = useState<string>('ok')
  const [mbaNotice, setMbaNotice] = useState<string | null>(null)

  const initialTab = searchParams.get('scenario') === 'product_bundle' ? 'product_bundle' : 'price_change'
  const [scenarioType, setScenarioType] = useState<(typeof SCENARIO_TABS)[number]['id']>(initialTab)
  const [productId, setProductId] = useState('')
  const [bundleProductIds, setBundleProductIds] = useState<string[]>(() => {
    const raw = searchParams.get('products')
    return raw ? raw.split(',').filter(Boolean) : []
  })
  const [valueA, setValueA] = useState(5)
  const [valueB, setValueB] = useState(20)
  const [bundleDuration, setBundleDuration] = useState(30)
  const [result, setResult] = useState<ScenarioRes | null>(null)
  const [savedList, setSavedList] = useState<ScenarioRes[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<{ items: ProductOpt[] }>('/products?page=1&page_size=200').then((r) => {
      setProducts(r.items)
      if (r.items.length > 0) setProductId(r.items[0].id)
      if (bundleProductIds.length < 2 && r.items.length >= 2) {
        setBundleProductIds([r.items[0].id, r.items[1].id])
      }
    })
    api
      .get<MarketBasketResponse>('/analytics/market-basket?limit=15')
      .then((mba) => {
        setMbaStatus(mba.data_status)
        setMbaNotice(mba.notice || null)
        setCombos(mba.frequent_combinations || [])
        if (!searchParams.get('products') && mba.frequent_combinations?.length > 0) {
          setBundleProductIds(mba.frequent_combinations[0].product_ids)
        }
      })
      .catch(() => {})
    api.get<ScenarioRes[]>('/scenarios').then(setSavedList).catch(() => {})
  }, [])

  const selectedCombo = combos.find(
    (c) =>
      c.product_ids.length === bundleProductIds.length &&
      c.product_ids.every((id) => bundleProductIds.includes(id))
  )

  const prefilledMetrics =
    selectedCombo ||
    (searchParams.get('support')
      ? {
          label: searchParams.get('label') || 'Selected Festival Combination',
          support: Number(searchParams.get('support') || 0),
          best_confidence: Number(searchParams.get('conf') || 0),
          best_lift: Number(searchParams.get('lift') || 1),
        }
      : null)

  const buildInputs = (): Record<string, unknown> => {
    switch (scenarioType) {
      case 'price_change':
        return { price_change_pct: valueA, elasticity: -0.8 }
      case 'discount_campaign':
        return { discount_pct: Math.max(0, valueA), duration_days: 7, expected_uplift_pct: valueB }
      case 'product_bundle':
        return {
          product_ids: bundleProductIds,
          bundle_discount_pct: Math.max(0, valueA),
          expected_additional_bundles: Math.max(0, valueB),
          duration_days: bundleDuration,
        }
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
    if (scenarioType === 'product_bundle' && bundleProductIds.length < 2) return
    setError('')
    try {
      const res = await api.post<ScenarioRes>('/scenarios', {
        name:
          scenarioType === 'product_bundle'
            ? `Bundle: ${selectedCombo?.label || `${bundleProductIds.length} products`} (${valueA}% off)`
            : `${scenarioType.replace('_', ' ')} (${valueA}/${valueB})`,
        scenario_type: scenarioType,
        product_id: scenarioType === 'product_bundle' ? null : productId || null,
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
    if (scenarioType === 'product_bundle') {
      if (bundleProductIds.length >= 2) run(false)
    } else if (productId) {
      run(false)
    }
  }, [scenarioType, productId, bundleProductIds, valueA, valueB, bundleDuration])

  const formatSimLabel = (key: string) =>
    key
      .replace(/_pct$/, ' %')
      .replace(/_/g, ' ')

  const formatSimVal = (key: string, val: string) => {
    if (key.includes('pct')) return `${val}%`
    if (key.includes('unit_price') || key.includes('unit_cost') || key.includes('selling_price'))
      return formatCurrency(val, 'INR', 2)
    if (key.includes('units') || key.includes('days') || key.includes('orders') || key.includes('stock_required'))
      return val
    return formatCurrency(val, 'INR', 2)
  }

  const metricsEntries = result ? Object.entries(result.results_json.metrics) : []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink-main tracking-tight">What-if Simulator</h1>
          <p className="text-sm text-ink-secondary mt-0.5">
            Test pricing, product bundles, discounts, and stock order changes before committing cash. Live stock is never modified.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => {
              setValueA(scenarioType === 'product_bundle' ? 8 : 5)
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
        <Card className="lg:col-span-5 p-6 space-y-5">
          <div>
            <h2 className="text-base font-semibold text-ink-main">
              {scenarioType === 'product_bundle' ? 'Configure Product Bundle' : 'Adjust Business Levers'}
            </h2>
            <p className="text-xs text-ink-secondary mt-0.5">
              {scenarioType === 'product_bundle'
                ? 'Select a discovered co-purchase combination and test a bundle discount.'
                : 'Move the sliders to see how outcomes respond.'}
            </p>
          </div>

          {scenarioType === 'product_bundle' ? (
            <>
              {combos.length > 0 ? (
                <div>
                  <label className="block text-xs font-medium text-ink-secondary mb-1">
                    Discovered Basket Combinations
                  </label>
                  <select
                    value={selectedCombo?.combo_id || ''}
                    onChange={(e) => {
                      const found = combos.find((c) => c.combo_id === e.target.value)
                      if (found) setBundleProductIds(found.product_ids)
                    }}
                    className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm"
                  >
                    {!selectedCombo && (
                      <option value="">{prefilledMetrics?.label || 'Custom preselected combination'}</option>
                    )}
                    {combos.map((c) => (
                      <option key={c.combo_id} value={c.combo_id}>
                        {c.label} (Lift {c.best_lift}x · {c.transaction_count} tx)
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div className="rounded-lg bg-amber-bg text-amber-ink px-3 py-2 text-xs">
                  {mbaNotice || `Market Basket status: ${mbaStatus}. Pick 2 products below to simulate manually.`}
                </div>
              )}

              {prefilledMetrics && (
                <div className="grid grid-cols-3 gap-2 p-3 rounded-lg bg-surface-subtle border border-hairline text-center">
                  <div>
                    <div className="text-[11px] text-ink-secondary">Support</div>
                    <div className="text-sm font-bold tabular-nums text-ink-main">
                      {(prefilledMetrics.support * 100).toFixed(1)}%
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] text-ink-secondary">Confidence</div>
                    <div className="text-sm font-bold tabular-nums text-ink-main">
                      {(prefilledMetrics.best_confidence * 100).toFixed(0)}%
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] text-ink-secondary">Lift</div>
                    <div className="text-sm font-bold tabular-nums text-emerald-ink">{prefilledMetrics.best_lift}x</div>
                  </div>
                </div>
              )}

              <div>
                <label className="block text-xs font-medium text-ink-secondary mb-1">Simulation Duration</label>
                <div className="flex gap-2">
                  {[7, 14, 30].map((d) => (
                    <button
                      key={d}
                      type="button"
                      onClick={() => setBundleDuration(d)}
                      className={`flex-1 py-1.5 rounded-md text-xs font-semibold border ${
                        bundleDuration === d
                          ? 'bg-espresso text-white border-espresso'
                          : 'bg-surface-subtle text-ink-secondary border-hairline'
                      }`}
                    >
                      {d} Days
                    </button>
                  ))}
                </div>
              </div>
            </>
          ) : (
            <div>
              <label className="block text-xs font-medium text-ink-secondary mb-1">Target Product</label>
              <select
                value={productId}
                onChange={(e) => setProductId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm truncate"
              >
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} (₹{p.selling_price} / cost ₹{p.cost_price})
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <div className="flex justify-between text-xs font-medium mb-2">
              <span className="text-ink-secondary">
                {scenarioType === 'price_change'
                  ? 'Selling Price Change (%)'
                  : scenarioType === 'cost_increase'
                  ? 'Supplier Cost Change (%)'
                  : scenarioType === 'product_bundle'
                  ? 'Bundle Discount (%)'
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
                  : scenarioType === 'product_bundle'
                  ? 'Expected Additional Bundles'
                  : scenarioType === 'clear_dead_stock'
                  ? 'Target Clearance (%)'
                  : 'Expected Demand Uplift (%)'}
              </span>
              <span className="font-bold text-roast tabular-nums">
                {valueB}
                {scenarioType === 'reorder_decision'
                  ? ' units'
                  : scenarioType === 'product_bundle'
                  ? ' bundles'
                  : '%'}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={scenarioType === 'reorder_decision' || scenarioType === 'product_bundle' ? 200 : 100}
              value={valueB}
              onChange={(e) => setValueB(Number(e.target.value))}
              className="w-full vipanika-slider"
            />
          </div>
        </Card>

        {/* Baseline vs Simulated Outcome */}
        <div className="lg:col-span-7 space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <Card className="p-6">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-xs font-bold uppercase tracking-wider text-ink-secondary">Current Baseline</h3>
                <Badge>Live Read-Only</Badge>
              </div>
              <div className="space-y-3.5">
                {metricsEntries.map(([key, m]) => (
                  <div key={key} className="flex items-baseline justify-between gap-2">
                    <span className="text-sm text-ink-secondary capitalize">{formatSimLabel(key)}</span>
                    <span className="text-base font-bold tabular-nums text-ink-main">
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
              <div className="space-y-3.5">
                {metricsEntries.map(([key, m]) => {
                  const delta = Number(m.delta_abs)
                  return (
                    <div key={key} className="flex items-baseline justify-between gap-2">
                      <span className="text-sm text-ink-secondary capitalize">{formatSimLabel(key)}</span>
                      <div className="text-right">
                        <div className="text-base font-bold tabular-nums text-ink-main">
                          {formatSimVal(key, m.scenario)}
                        </div>
                        <div className={`text-[11px] font-medium tabular-nums ${delta >= 0 ? 'text-emerald-ink' : 'text-red-ink'}`}>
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

          {scenarioType === 'product_bundle' && result?.results_json.stock_checks && (
            <Card className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-ink-main">Bundle Stock Availability & Bottlenecks</h3>
                <Badge variant={result.results_json.stockout_risk ? 'danger' : 'success'}>
                  {result.results_json.stockout_risk ? 'Stockout Risk' : 'Stock Sufficient'}
                </Badge>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {result.results_json.stock_checks.map((sc) => (
                  <div
                    key={sc.product_id}
                    className="p-3 rounded-lg bg-surface-subtle border border-hairline flex items-center justify-between gap-2"
                  >
                    <div>
                      <div className="text-xs font-semibold text-ink-main">{sc.name}</div>
                      <div className="text-[11px] text-ink-secondary tabular-nums">
                        On hand: {sc.on_hand_qty} · Needed: {sc.projected_needed_qty}
                      </div>
                    </div>
                    <Badge variant={sc.stockout_risk ? 'danger' : 'success'}>
                      {sc.stockout_risk ? `+${sc.additional_stock_required} needed` : 'OK'}
                    </Badge>
                  </div>
                ))}
              </div>
              {result.results_json.sensitivity_band && (
                <div className="text-xs text-ink-secondary pt-1">
                  Gross profit range — Conservative:{' '}
                  <strong className="text-ink-main">
                    {formatCurrency(result.results_json.sensitivity_band.conservative_gross_profit, 'INR', 2)}
                  </strong>{' '}
                  · Best case:{' '}
                  <strong className="text-ink-main">
                    {formatCurrency(result.results_json.sensitivity_band.best_case_gross_profit, 'INR', 2)}
                  </strong>
                </div>
              )}
            </Card>
          )}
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
