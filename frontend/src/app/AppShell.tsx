import React, { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Icon, VipanikaLogo } from '../components/ui'
import { useAuth } from './AuthContext'

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: 'dashboard', end: true },
  { to: '/sales', label: 'Sales', icon: 'payments' },
  { to: '/inventory', label: 'Inventory', icon: 'inventory_2' },
  { to: '/products', label: 'Products', icon: 'category' },
  { to: '/customers', label: 'Customers', icon: 'group' },
  { to: '/forecasts', label: 'Forecasts', icon: 'trending_up' },
  { to: '/simulator', label: 'Simulator', icon: 'tune' },
  { to: '/festivals', label: 'Festival Planner', icon: 'celebration' },
  { to: '/copilot', label: 'AI Copilot', icon: 'auto_awesome' },
  { to: '/reports', label: 'Reports', icon: 'assessment' },
  { to: '/upload', label: 'Data Upload', icon: 'cloud_upload' },
  { to: '/settings', label: 'Settings', icon: 'settings' },
]

export function AppShell() {
  const { user, logout, dateRangeDays, setDateRangeDays } = useAuth()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const navigate = useNavigate()

  const initials = (user?.full_name || 'BO')
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || '')
    .join('')

  return (
    <div className="min-h-screen flex bg-canvas">
      {/* Mobile Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-espresso/50 z-30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Persistent Vipanika Espresso Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-56 bg-espresso text-white flex flex-col justify-between shrink-0 transform transition-transform duration-200 ease-out lg:translate-x-0 lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div>
          <div className="px-5 py-6 flex items-center justify-between">
            <button
              type="button"
              onClick={() => navigate('/')}
              className="flex items-center gap-2.5 text-left"
            >
              <VipanikaLogo size={32} />
              <div className="flex flex-col leading-none">
                <span className="text-sm font-bold tracking-[0.12em] text-white">VIPANIKA</span>
                <span className="text-[11px] font-medium text-white/75 mt-0.5">വിപണിക</span>
              </div>
            </button>
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              className="lg:hidden p-1 rounded text-white/70 hover:text-white"
              aria-label="Close menu"
            >
              <Icon name="close" className="text-lg" />
            </button>
          </div>

          <nav aria-label="Main navigation" className="px-3 py-1 flex flex-col gap-0.5">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2 rounded-md text-sm font-medium transition-colors duration-150 ${
                    isActive
                      ? 'bg-roast text-white'
                      : 'text-white/75 hover:text-white hover:bg-white/5'
                  }`
                }
              >
                <Icon name={item.icon} className="text-lg" />
                <span>{item.label}</span>
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="p-4 border-t border-white/10">
          <button
            type="button"
            onClick={logout}
            className="w-full flex items-center gap-2.5 px-3 py-2 rounded-md text-xs font-medium text-white/70 hover:text-white hover:bg-white/10 transition-colors"
          >
            <Icon name="logout" className="text-base" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar matching Stitch Vipanika Minimal Header */}
        <header className="h-16 bg-surface border-b border-hairline px-4 sm:px-8 flex items-center justify-between gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-1.5 rounded-md border border-hairline text-ink-main hover:bg-surface-subtle"
              aria-label="Open menu"
            >
              <Icon name="menu" className="text-lg" />
            </button>
            <h2 className="text-base font-semibold text-ink-main truncate">
              {user?.business?.name || 'My Business'}
            </h2>
            {user?.business?.forecasts_stale && (
              <span className="hidden sm:inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-amber-bg text-amber-ink">
                Forecasts refresh recommended
              </span>
            )}
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <div className="flex items-center gap-1.5 bg-surface-subtle border border-hairline rounded-lg px-2.5 py-1.5 text-xs font-medium text-ink-main">
              <Icon name="calendar_today" className="text-sm text-ink-secondary" />
              <select
                value={dateRangeDays}
                onChange={(e) => setDateRangeDays(Number(e.target.value))}
                className="bg-transparent outline-none cursor-pointer pr-1"
                aria-label="Date range"
              >
                <option value={7}>Last 7 Days</option>
                <option value={30}>Last 30 Days</option>
                <option value={90}>Last 90 Days</option>
                <option value={272}>Full History</option>
              </select>
            </div>

            <button
              type="button"
              onClick={() => navigate('/reports')}
              className="w-9 h-9 rounded-lg border border-hairline bg-surface hover:bg-surface-subtle flex items-center justify-center text-ink-secondary"
              title="Alerts & Reports"
            >
              <Icon name="notifications" className="text-lg" />
            </button>

            <button
              type="button"
              onClick={() => navigate('/settings')}
              className="w-9 h-9 rounded-full bg-espresso text-white text-xs font-semibold flex items-center justify-center"
              title={`${user?.full_name} (${user?.email})`}
            >
              {initials || 'BO'}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
