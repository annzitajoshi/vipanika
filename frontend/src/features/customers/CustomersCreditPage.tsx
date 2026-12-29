import React, { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Card, ErrorBanner, LoadingSpinner } from '../../components/ui'
import { api } from '../../services/api'
import { formatCurrency, formatDate } from '../../utils/format'

interface AgeingData {
  as_of_date: string
  total_outstanding: string
  total_overdue: string
  largest_bucket: string
  buckets: Record<string, string>
  customers: Array<{
    customer_id: string
    customer_name: string
    contact_preference: string
    outstanding_balance: string
    earliest_due_date: string | null
    buckets: Record<string, string>
  }>
}

interface DraftResult {
  customer_name: string
  outstanding_balance: string
  draft_message: string | null
  language: string
  note: string
  auto_sent: boolean
}

export function CustomersCreditPage() {
  const [ageing, setAgeing] = useState<AgeingData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [payCust, setPayCust] = useState<AgeingData['customers'][0] | null>(null)
  const [payAmt, setPayAmt] = useState('')
  const [payMode, setPayMode] = useState<'upi' | 'cash' | 'card'>('upi')
  const [draft, setDraft] = useState<DraftResult | null>(null)

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.get<AgeingData>('/credit/ageing')
      setAgeing(data)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load credit ageing.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const submitPayment = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!payCust) return
    try {
      await api.post('/credit/payments', {
        customer_id: payCust.customer_id,
        amount: Number(payAmt),
        payment_mode: payMode,
      })
      setPayCust(null)
      setPayAmt('')
      load()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not record payment.')
    }
  }

  const makeDraft = async (customerId: string, language: 'en' | 'ml') => {
    try {
      const res = await api.post<DraftResult>('/credit/reminders/draft', {
        customer_id: customerId,
        tone: 'polite',
        language,
        mark_drafted: true,
      })
      setDraft(res)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not draft reminder.')
    }
  }

  if (loading) return <LoadingSpinner label="Loading credit book..." />
  if (error) return <ErrorBanner message={error} onRetry={load} />
  if (!ageing) return null

  const chartData = [
    { bucket: 'Current', amount: Number(ageing.buckets.current || 0) },
    { bucket: '1–7d', amount: Number(ageing.buckets['1_7'] || 0) },
    { bucket: '8–30d', amount: Number(ageing.buckets['8_30'] || 0) },
    { bucket: '31–60d', amount: Number(ageing.buckets['31_60'] || 0) },
    { bucket: '60+d', amount: Number(ageing.buckets['60_plus'] || 0) },
  ]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink-main tracking-tight">Customers & Credit Book</h1>
        <p className="text-sm text-ink-secondary mt-0.5">
          Track receivables ageing as of {formatDate(ageing.as_of_date)} and draft polite manual reminders.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <Card className="p-5">
          <div className="text-xs text-ink-secondary">Total Receivables</div>
          <div className="text-2xl font-bold tabular-nums mt-1">{formatCurrency(ageing.total_outstanding, 'INR', 2)}</div>
        </Card>
        <Card className="p-5">
          <div className="text-xs text-ink-secondary">Total Overdue</div>
          <div className="text-2xl font-bold text-red-ink tabular-nums mt-1">{formatCurrency(ageing.total_overdue, 'INR', 2)}</div>
        </Card>
        <Card className="p-5">
          <div className="text-xs text-ink-secondary">Largest Bucket</div>
          <div className="text-2xl font-bold text-roast mt-1 capitalize">{ageing.largest_bucket.replace('_', ' ')}</div>
        </Card>
      </div>

      <Card className="p-6">
        <h2 className="text-base font-semibold text-ink-main mb-4">Ageing Buckets</h2>
        <div className="h-52">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E5DDD0" vertical={false} />
              <XAxis dataKey="bucket" tick={{ fontSize: 12, fill: '#6B584C' }} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: '#6B584C' }} tickLine={false} axisLine={false} tickFormatter={(v) => `₹${v}`} />
              <Tooltip formatter={(v: number) => formatCurrency(v, 'INR', 2)} />
              <Bar dataKey="amount" fill="#784D25" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {draft && (
        <Card className="p-5 border-roast/40 bg-cream-tint/40">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <h3 className="text-sm font-semibold text-ink-main">
                  Reminder Draft — {draft.customer_name} ({draft.language.toUpperCase()})
                </h3>
                <Badge variant="warning">Manual send only</Badge>
              </div>
              <p className="text-sm text-ink-main bg-surface p-3 rounded-lg border border-hairline mt-2">
                {draft.draft_message}
              </p>
              <p className="text-[11px] text-ink-secondary mt-2">{draft.note}</p>
            </div>
            <button type="button" onClick={() => setDraft(null)} className="text-xs text-ink-secondary hover:text-ink-main">
              Close
            </button>
          </div>
        </Card>
      )}

      <Card className="p-6">
        <h2 className="text-base font-semibold text-ink-main mb-4">Outstanding Accounts</h2>
        {ageing.customers.length === 0 ? (
          <p className="text-sm text-ink-secondary py-6 text-center">No outstanding credit balances.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-hairline text-left text-[11px] uppercase tracking-wider text-ink-muted">
                  <th className="py-2.5">Customer</th>
                  <th className="py-2.5">Earliest Due</th>
                  <th className="py-2.5 text-right">Balance</th>
                  <th className="py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {ageing.customers.map((c) => (
                  <tr key={c.customer_id} className="hover:bg-surface-subtle/70">
                    <td className="py-3 font-medium text-ink-main">{c.customer_name}</td>
                    <td className="py-3 text-ink-secondary">{formatDate(c.earliest_due_date)}</td>
                    <td className="py-3 text-right tabular-nums font-semibold text-ink-main">
                      {formatCurrency(c.outstanding_balance, 'INR', 2)}
                    </td>
                    <td className="py-3 text-right space-x-2 whitespace-nowrap">
                      <button type="button" onClick={() => makeDraft(c.customer_id, 'en')} className="text-xs font-medium text-roast hover:underline">
                        Draft EN
                      </button>
                      <button type="button" onClick={() => makeDraft(c.customer_id, 'ml')} className="text-xs font-medium text-roast hover:underline">
                        Draft ML
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setPayCust(c)
                          setPayAmt(c.outstanding_balance)
                        }}
                        className="px-2.5 py-1 rounded-md bg-espresso text-white text-xs font-medium"
                      >
                        Record Payment
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {payCust && (
        <div className="fixed inset-0 bg-espresso/50 z-50 flex items-center justify-center p-4">
          <Card className="w-full max-w-md p-6">
            <h3 className="text-base font-semibold text-ink-main">Record Payment: {payCust.customer_name}</h3>
            <p className="text-xs text-ink-secondary mb-4">Outstanding: {formatCurrency(payCust.outstanding_balance, 'INR', 2)}</p>
            <form onSubmit={submitPayment} className="space-y-4">
              <input
                type="number"
                step="0.01"
                required
                value={payAmt}
                onChange={(e) => setPayAmt(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-hairline text-sm"
              />
              <select
                value={payMode}
                onChange={(e) => setPayMode(e.target.value as 'upi' | 'cash' | 'card')}
                className="w-full px-3 py-2 rounded-lg border border-hairline text-sm bg-surface"
              >
                <option value="upi">UPI</option>
                <option value="cash">Cash</option>
                <option value="card">Card</option>
              </select>
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setPayCust(null)} className="px-4 py-2 rounded-lg border border-hairline text-sm">
                  Cancel
                </button>
                <button type="submit" className="px-4 py-2 rounded-lg bg-roast text-white text-sm font-medium">
                  Save Payment
                </button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </div>
  )
}
