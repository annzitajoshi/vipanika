import React, { useEffect, useState } from 'react'
import { Badge, Card, ErrorBanner, Icon, LoadingSpinner } from '../../components/ui'
import { api } from '../../services/api'
import { formatCurrency } from '../../utils/format'

interface WeeklyReport {
  id: string
  week_start: string
  week_end: string
  summary_json: {
    period: string
    revenue: { current: string; delta_pct: string | null }
    gross_profit: { current: string; delta_pct: string | null }
    orders: { current: string }
    expenses: { current: string }
    estimated_operating_profit: { current: string }
    credit_ageing: { total_outstanding: string; total_overdue: string }
    top_3_actions: Array<{ id: string; title: string; severity: string; suggested_action: string }>
  }
}

interface AlertItem {
  id: string
  alert_type: string
  severity: string
  title: string
  message: string
  status: string
}

export function ReportsPage() {
  const [report, setReport] = useState<WeeklyReport | null>(null)
  const [alerts, setAlerts] = useState<AlertItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const [wr, al] = await Promise.all([
        api.get<WeeklyReport>('/reports/weekly'),
        api.get<AlertItem[]>('/alerts'),
      ])
      setReport(wr)
      setAlerts(al)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load reports.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const updateAlert = async (id: string, status: string) => {
    try {
      await api.patch(`/alerts/${id}`, { status })
      load()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to update alert.')
    }
  }

  if (loading) return <LoadingSpinner />
  if (error) return <ErrorBanner message={error} onRetry={load} />

  const s = report?.summary_json

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink-main tracking-tight">Reports & Alerts</h1>
          <p className="text-sm text-ink-secondary mt-0.5">
            Weekly business digest ({s?.period || '—'}) and alert acknowledgement centre.
          </p>
        </div>
        {report && (
          <button
            type="button"
            onClick={() => api.downloadCsv(`/reports/weekly/${report.id}/export`, `weekly_report_${report.week_start}.csv`)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold"
          >
            <Icon name="download" className="text-base" />
            Export Weekly CSV
          </button>
        )}
      </div>

      {s && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-5">
              <div className="text-xs text-ink-secondary">Weekly Revenue</div>
              <div className="text-2xl font-bold tabular-nums mt-1">{formatCurrency(s.revenue.current)}</div>
            </Card>
            <Card className="p-5">
              <div className="text-xs text-ink-secondary">Gross Profit</div>
              <div className="text-2xl font-bold tabular-nums mt-1">{formatCurrency(s.gross_profit.current)}</div>
            </Card>
            <Card className="p-5">
              <div className="text-xs text-ink-secondary">Est. Operating Profit</div>
              <div className="text-2xl font-bold tabular-nums mt-1">{formatCurrency(s.estimated_operating_profit.current)}</div>
            </Card>
            <Card className="p-5">
              <div className="text-xs text-ink-secondary">Overdue Credit</div>
              <div className="text-2xl font-bold text-red-ink tabular-nums mt-1">{formatCurrency(s.credit_ageing.total_overdue)}</div>
            </Card>
          </div>

          <Card className="p-6">
            <h2 className="text-base font-semibold text-ink-main mb-3">Top 3 Recommended Actions</h2>
            {s.top_3_actions.length === 0 ? (
              <p className="text-sm text-ink-secondary">No pending actions.</p>
            ) : (
              <div className="space-y-3">
                {s.top_3_actions.map((a) => (
                  <div key={a.id} className="p-3.5 rounded-lg bg-surface-subtle border border-hairline flex items-start justify-between gap-4">
                    <div>
                      <div className="text-sm font-semibold text-ink-main">{a.title}</div>
                      <p className="text-xs text-ink-secondary mt-0.5">{a.suggested_action}</p>
                    </div>
                    <Badge variant={a.severity === 'critical' ? 'danger' : a.severity === 'high' ? 'warning' : 'accent'}>
                      {a.severity}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </>
      )}

      <Card className="p-6">
        <h2 className="text-base font-semibold text-ink-main mb-4">Alert Centre ({alerts.length})</h2>
        {alerts.length === 0 ? (
          <p className="text-sm text-ink-secondary py-6 text-center">All clear — no active alerts.</p>
        ) : (
          <div className="divide-y divide-hairline">
            {alerts.slice(0, 20).map((a) => (
              <div key={a.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-ink-main">{a.title}</span>
                    <Badge variant={a.severity === 'critical' ? 'danger' : 'warning'}>{a.status}</Badge>
                  </div>
                  <p className="text-xs text-ink-secondary mt-0.5">{a.message}</p>
                </div>
                <div className="flex gap-2">
                  {a.status === 'open' && (
                    <button type="button" onClick={() => updateAlert(a.id, 'acknowledged')} className="text-xs font-medium text-roast hover:underline">
                      Acknowledge
                    </button>
                  )}
                  {a.status !== 'resolved' && (
                    <button type="button" onClick={() => updateAlert(a.id, 'resolved')} className="text-xs font-medium text-emerald-ink hover:underline">
                      Resolve
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}
