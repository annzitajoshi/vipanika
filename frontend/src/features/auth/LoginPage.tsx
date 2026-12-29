import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../../app/AuthContext'
import { Card, ErrorBanner, VipanikaLogo } from '../../components/ui'

export function LoginPage() {
  const { login, register } = useAuth()
  const navigate = useNavigate()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [businessName, setBusinessName] = useState('')
  const [sector, setSector] = useState('grocery')
  const [location, setLocation] = useState('Edappally, Kochi')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      if (mode === 'login') {
        await login(email, password)
        navigate('/')
      } else {
        await register({
          email,
          password,
          full_name: fullName,
          business_name: businessName,
          sector,
          location,
        })
        navigate('/upload')
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-canvas flex flex-col lg:flex-row">
      {/* Left Brand Panel */}
      <div className="lg:w-[44%] bg-espresso text-white p-8 lg:p-14 flex flex-col justify-between">
        <div className="flex items-center gap-3">
          <VipanikaLogo size={40} />
          <div className="leading-none">
            <div className="text-lg font-bold tracking-[0.14em]">VIPANIKA</div>
            <div className="text-xs text-white/75 mt-1">വിപണിക · Retail Analytics</div>
          </div>
        </div>

        <div className="my-12">
          <h1 className="text-3xl lg:text-4xl font-bold leading-tight tracking-tight">
            Know what is happening in your shop, before spending real money.
          </h1>
          <p className="text-white/75 text-sm lg:text-base mt-4 max-w-md leading-relaxed">
            An AI-enabled MSME Business Digital Twin for tracking sales, stock health, customer credit,
            demand forecasts, festival prep, and what-if simulations.
          </p>
        </div>

        <div className="text-xs text-white/55">
          All metrics reconcile to posted transactions · Human-in-the-loop decisions
        </div>
      </div>

      {/* Right Form Panel */}
      <div className="flex-1 flex items-center justify-center p-6 lg:p-12">
        <Card className="w-full max-w-md p-8">
          <div className="flex rounded-lg bg-surface-subtle p-1 border border-hairline mb-6">
            <button
              type="button"
              onClick={() => {
                setMode('login')
                setError('')
              }}
              className={`flex-1 py-2 text-sm font-medium rounded-md transition-colors ${
                mode === 'login' ? 'bg-surface text-ink-main shadow-soft' : 'text-ink-secondary'
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register')
                setError('')
              }}
              className={`flex-1 py-2 text-sm font-medium rounded-md transition-colors ${
                mode === 'register' ? 'bg-surface text-ink-main shadow-soft' : 'text-ink-secondary'
              }`}
            >
              Create business
            </button>
          </div>

          <h2 className="text-xl font-bold text-ink-main">
            {mode === 'login' ? 'Welcome back' : 'Set up your business twin'}
          </h2>
          <p className="text-sm text-ink-secondary mt-1 mb-6">
            {mode === 'login'
              ? 'Sign in to access your store dashboard and AI insights.'
              : 'Create an owner account and start uploading CSV records.'}
          </p>

          {error && (
            <div className="mb-4">
              <ErrorBanner message={error} />
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <>
                <div>
                  <label className="block text-xs font-medium text-ink-secondary mb-1">Full name</label>
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Maya Gupta"
                    className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-secondary mb-1">Business name</label>
                  <input
                    required
                    value={businessName}
                    onChange={(e) => setBusinessName(e.target.value)}
                    placeholder="Malabar Fresh Mart"
                    className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-ink-secondary mb-1">Sector</label>
                    <select
                      value={sector}
                      onChange={(e) => setSector(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
                    >
                      <option value="grocery">Grocery</option>
                      <option value="stationery">Stationery</option>
                      <option value="bakery">Bakery</option>
                      <option value="boutique">Boutique</option>
                      <option value="distributor">Distributor</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-ink-secondary mb-1">Location</label>
                    <input
                      value={location}
                      onChange={(e) => setLocation(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-medium text-ink-secondary mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@store.example"
                className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-ink-secondary mb-1">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3 py-2 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold transition-colors disabled:opacity-60"
            >
              {submitting
                ? 'Please wait...'
                : mode === 'login'
                ? 'Sign in'
                : 'Create business & continue'}
            </button>
          </form>
        </Card>
      </div>
    </div>
  )
}
