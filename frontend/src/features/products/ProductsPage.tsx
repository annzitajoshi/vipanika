import React, { useEffect, useState } from 'react'
import { Badge, Card, ErrorBanner, LoadingSpinner } from '../../components/ui'
import { api } from '../../services/api'
import { formatCurrency } from '../../utils/format'

interface Product {
  id: string
  sku: string
  name: string
  category_name: string | null
  unit: string
  cost_price: string
  selling_price: string
  reorder_level: string
  lead_time_days: number
  expiry_tracked: boolean
  stock_on_hand: string | null
}

export function ProductsPage() {
  const [products, setProducts] = useState<Product[]>([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState({
    sku: '',
    name: '',
    category_name: 'Grains & Staples',
    unit: 'unit',
    cost_price: '',
    selling_price: '',
    reorder_level: '10',
    lead_time_days: '3',
    expiry_tracked: false,
  })

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const q = search.trim() ? `&search=${encodeURIComponent(search.trim())}` : ''
      const res = await api.get<{ items: Product[] }>(`/products?page=1&page_size=200${q}`)
      setProducts(res.items)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load products.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    const t = setTimeout(load, 200)
    return () => clearTimeout(t)
  }, [search])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await api.post('/products', {
        ...form,
        cost_price: Number(form.cost_price),
        selling_price: Number(form.selling_price),
        reorder_level: Number(form.reorder_level),
        lead_time_days: Number(form.lead_time_days),
      })
      setShowAdd(false)
      setForm({ sku: '', name: '', category_name: 'Grains & Staples', unit: 'unit', cost_price: '', selling_price: '', reorder_level: '10', lead_time_days: '3', expiry_tracked: false })
      load()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not create product.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-ink-main tracking-tight">Products</h1>
          <p className="text-sm text-ink-secondary mt-0.5">Manage SKUs, pricing, margins, and reorder levels.</p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd(!showAdd)}
          className="px-4 py-2 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold"
        >
          {showAdd ? 'Cancel' : '+ Add Product'}
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {showAdd && (
        <Card className="p-6">
          <h2 className="text-base font-semibold text-ink-main mb-4">Add New Product</h2>
          <form onSubmit={handleCreate} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <input required placeholder="SKU (e.g. GRN-099)" value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required placeholder="Product name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required placeholder="Category" value={form.category_name} onChange={(e) => setForm({ ...form, category_name: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required placeholder="Unit (kg, pack, unit)" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required type="number" step="0.01" placeholder="Cost price (₹)" value={form.cost_price} onChange={(e) => setForm({ ...form, cost_price: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required type="number" step="0.01" placeholder="Selling price (₹)" value={form.selling_price} onChange={(e) => setForm({ ...form, selling_price: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <input required type="number" step="1" placeholder="Reorder level" value={form.reorder_level} onChange={(e) => setForm({ ...form, reorder_level: e.target.value })} className="px-3 py-2 rounded-lg border border-hairline text-sm" />
            <div className="flex items-center justify-between gap-2">
              <label className="text-xs text-ink-secondary flex items-center gap-1.5">
                <input type="checkbox" checked={form.expiry_tracked} onChange={(e) => setForm({ ...form, expiry_tracked: e.target.checked })} />
                Expiry tracked
              </label>
              <button type="submit" className="px-4 py-2 rounded-lg bg-espresso text-white text-sm font-medium">
                Save
              </button>
            </div>
          </form>
        </Card>
      )}

      <Card className="p-6">
        <div className="flex items-center justify-between gap-4 mb-4">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by product name or SKU..."
            className="w-full max-w-sm px-3 py-2 rounded-lg border border-hairline bg-surface-subtle text-sm focus:outline-none focus:border-roast"
          />
          <span className="text-xs text-ink-secondary">{products.length} products</span>
        </div>

        {loading ? (
          <LoadingSpinner />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-hairline text-left text-[11px] uppercase tracking-wider text-ink-muted">
                  <th className="py-2.5">SKU</th>
                  <th className="py-2.5">Product</th>
                  <th className="py-2.5">Category</th>
                  <th className="py-2.5 text-right">Cost</th>
                  <th className="py-2.5 text-right">Price</th>
                  <th className="py-2.5 text-right">Margin</th>
                  <th className="py-2.5 text-right">Stock</th>
                  <th className="py-2.5 text-right">Expiry</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {products.map((p) => {
                  const cost = Number(p.cost_price)
                  const sell = Number(p.selling_price)
                  const margin = sell > 0 ? (((sell - cost) / sell) * 100).toFixed(1) : '0.0'
                  return (
                    <tr key={p.id} className="hover:bg-surface-subtle/70">
                      <td className="py-3 font-mono text-xs text-ink-secondary">{p.sku}</td>
                      <td className="py-3 font-medium text-ink-main">{p.name}</td>
                      <td className="py-3 text-ink-secondary">{p.category_name || '—'}</td>
                      <td className="py-3 text-right tabular-nums text-ink-secondary">{formatCurrency(p.cost_price, 'INR', 2)}</td>
                      <td className="py-3 text-right tabular-nums font-medium text-ink-main">{formatCurrency(p.selling_price, 'INR', 2)}</td>
                      <td className="py-3 text-right tabular-nums text-emerald-ink">{margin}%</td>
                      <td className="py-3 text-right tabular-nums font-medium">{Number(p.stock_on_hand || 0).toFixed(0)} {p.unit}</td>
                      <td className="py-3 text-right">
                        <Badge variant={p.expiry_tracked ? 'accent' : 'neutral'}>{p.expiry_tracked ? 'Tracked' : 'Standard'}</Badge>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
