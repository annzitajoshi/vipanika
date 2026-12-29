import React, { useEffect, useState } from 'react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Badge, Card, ErrorBanner, LoadingSpinner } from '../../components/ui'
import { api } from '../../services/api'

interface ProductOpt {
  id: string
  sku: string
  name: string
}

interface ForecastRun {
  id: string
  scope_type: string
  model_name: string
  baseline_model_name: string | null
  confidence_label: string
  training_days: number
  horizon_days: number
  metrics_json: {
    mae?: number | null
    wape?: number | null
    warning?: string
    beat_baseline?: boolean
  } | null
  points: Array<{
    target_date: string
    predicted_qty: string
    lower_qty: string
    upper_qty: string
    event_uplift_applied: string
  }>
}

export function ForecastsPage() {
  const [products, setProducts] = useState<ProductOpt[]>([])
  const [scope, setScope] = useState<'business' | 'product'>('business')
  const [productId, setProductId] = useState('')
  const [horizon, setHorizon] = useState(14)
  const [run, setRun] = useState<ForecastRun | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get<{ items: ProductOpt[] }>('/products?page=1&page_size=200')
      .then((res) => {
        setProducts(res.items)
        if (res.items.length > 0) setProductId(res.items[0].id)
      })
      .catch(() => {})
  }, [])

  const runForecast = async () => {
    setLoading(true)
    setError('')
    try {
      const payload =
        scope === 'product'
          ? { scope_type: 'product', product_id: productId, horizon_days: horizon, granularity: 'daily' }
          : { scope_type: 'business', horizon_days: horizon, granularity: 'daily' }
      const res = await api.post<ForecastRun>('/forecasts/run', payload)
      setRun(res)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Forecast failed.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    runForecast()
  }, [scope, horizon, productId])

  const totalPred = run ? run.points.reduce((acc, p) => acc + Number(p.predicted_qty), 0) : 0
  const chartData = run
    ? run.points.map((p) => ({
        date: p.target_date.slice(5),
        predicted: Number(p.predicted_qty),
        lower: Number(p.lower_qty),
        upper: Number(p.upper_qty),
      }))
    : []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink-main tracking-tight">Demand Forecasts</h1>
          <p className="text-sm text-ink-secondary mt-0.5">
            See expected unit demand with uncertainty ranges and chronological backtest accuracy.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={scope}
            onChange={(e) => setScope(e.target.value as 'business' | 'product')}
            className="px-3 py-2 rounded-lg border border-hairline bg-surface text-sm"
          >
            <option value="business">All Store Demand</option>
            <option value="product">Single Product</option>
          </select>

          {scope === 'product' && (
            <select
              value={productId}
              onChange={(e) => setProductId(e.target.value)}
              className="px-3 py-2 rounded-lg border border-hairline bg-surface text-sm max-w-[240px]"
            >
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.sku})
                </option>
              ))}
            </select>
          )}

          <div className="flex rounded-lg border border-hairline bg-surface p-0.5">
            {[14, 30, 60].map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setHorizon(d)}
                className={`px-3 py-1.5 rounded-md text-xs font-semibold ${
                  horizon === d ? 'bg-espresso text-white' : 'text-ink-secondary'
                }`}
              >
                {d} Days
              </button>
            ))}
          </div>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={runForecast} />}
      {loading && <LoadingSpinner label="Running chronological backtest & generating forecast..." />}

      {!loading && run && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <Card className="p-5">
              <div className="text-xs text-ink-secondary">Predicted Total ({run.horizon_days}d)</div>
              <div className="text-2xl font-bold tabular-nums mt-1">{totalPred.toFixed(0)} units</div>
            </Card>
            <Card className="p-5">
              <div className="text-xs text-ink-secondary">Forecast Confidence</div>
              <div className="mt-2 flex items-center gap-2">
                <span className="text-xl font-bold capitalize">{run.confidence_label}</span>
                <Badge
                  variant={
                    run.confidence_label === 'high'
                      ? 'success'
                      : run.confidence_label === 'medium'
                      ? 'warning'
                      : 'danger'
                  }
                >
                  {run.training_days}d history
                </Badge>
              </div>
            </Card>
            <Card className="p-5">
              <div className="text-xs text-ink-secondary">Selected Model</div>
              <div className="text-lg font-bold mt-1 font-mono">{run.model_name}</div>
              <div className="text-[11px] text-ink-muted mt-0.5">
                Baseline: {run.baseline_model_name || '—'} · MAE: {run.metrics_json?.mae ?? '—'} · WAPE: {run.metrics_json?.wape != null ? `${run.metrics_json.wape}%` : '—'}
              </div>
            </Card>
          </div>

          {run.metrics_json?.warning && (
            <div className="rounded-lg bg-amber-bg text-amber-ink px-4 py-2.5 text-xs">{run.metrics_json.warning}</div>
          )}

          <Card className="p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-ink-main">Predicted Demand & Expected Range</h2>
              <div className="flex items-center gap-4 text-xs text-ink-secondary">
                <span className="flex items-center gap-1.5">
                  <span className="w-4 border-t-2 border-dashed border-roast inline-block" />
                  Predicted
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-sm bg-cream-tint border border-roast/30 inline-block" />
                  Expected band
                </span>
              </div>
            </div>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5DDD0" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#6B584C' }} tickLine={false} />
                  <YAxis tick={{ fontSize: 11, fill: '#6B584C' }} tickLine={false} axisLine={false} />
                  <Tooltip />
                  <Area type="monotone" dataKey="upper" name="Upper bound" stroke="transparent" fill="#F3E8DC" />
                  <Area type="monotone" dataKey="lower" name="Lower bound" stroke="transparent" fill="#FFFDF9" />
                  <Area type="monotone" dataKey="predicted" name="Predicted qty" stroke="#784D25" strokeWidth={2.2} strokeDasharray="5 4" fill="transparent" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </>
      )}
    </div>
  )
}
