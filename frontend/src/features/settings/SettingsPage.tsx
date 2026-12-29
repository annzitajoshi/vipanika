import React, { useState } from 'react'
import { useAuth } from '../../app/AuthContext'
import { Badge, Card, ErrorBanner } from '../../components/ui'
import { api } from '../../services/api'

export function SettingsPage() {
  const { user, refreshUser } = useAuth()
  const biz = user?.business
  const [name, setName] = useState(biz?.name || '')
  const [location, setLocation] = useState(biz?.location || '')
  const [timezone, setTimezone] = useState(biz?.timezone || 'Asia/Kolkata')
  const [currency, setCurrency] = useState(biz?.currency || 'INR')
  const [openingDays, setOpeningDays] = useState(biz?.opening_days || 'Mon,Tue,Wed,Thu,Fri,Sat,Sun')
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaved(false)
    setError('')
    try {
      await api.patch('/businesses/current', {
        name,
        location,
        timezone,
        currency,
        opening_days: openingDays,
      })
      await refreshUser()
      setSaved(true)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to save settings.')
    }
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold text-ink-main tracking-tight">Settings</h1>
        <p className="text-sm text-ink-secondary mt-0.5">Configure your store profile, timezone, and currency.</p>
      </div>

      {error && <ErrorBanner message={error} />}
      {saved && <Badge variant="success">Business profile updated successfully.</Badge>}

      <Card className="p-6">
        <form onSubmit={save} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-ink-secondary mb-1">Business Name</label>
            <input value={name} onChange={(e) => setName(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-hairline text-sm" />
          </div>
          <div>
            <label className="block text-xs font-medium text-ink-secondary mb-1">Location</label>
            <input value={location} onChange={(e) => setLocation(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-hairline text-sm" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-ink-secondary mb-1">Timezone</label>
              <input value={timezone} onChange={(e) => setTimezone(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-hairline text-sm" />
            </div>
            <div>
              <label className="block text-xs font-medium text-ink-secondary mb-1">Currency</label>
              <input value={currency} onChange={(e) => setCurrency(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-hairline text-sm" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-ink-secondary mb-1">Opening Days</label>
            <input value={openingDays} onChange={(e) => setOpeningDays(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-hairline text-sm" />
          </div>
          <button type="submit" className="px-5 py-2.5 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold">
            Save Changes
          </button>
        </form>
      </Card>
    </div>
  )
}
