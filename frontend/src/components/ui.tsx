import React from 'react'

export function VipanikaLogo({ size = 32 }: { size?: number }) {
  return (
    <div
      className="rounded-md bg-roast flex items-center justify-center shrink-0"
      style={{ width: size, height: size }}
    >
      <svg width={Math.round(size * 0.62)} height={Math.round(size * 0.62)} viewBox="0 0 64 64" fill="none" aria-hidden="true">
        <path d="M10 26L32 10L54 26" stroke="#FFFDF9" strokeWidth="3.6" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M16 26V50M48 34V50M12 50H52" stroke="#FFFDF9" strokeWidth="3.2" strokeLinecap="round" />
        <path d="M21 43L29 35L36 39L48 22" stroke="#F3E8DC" strokeWidth="3.6" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="48" cy="22" r="3.6" fill="#FFFDF9" />
      </svg>
    </div>
  )
}

export function Icon({ name, className = 'text-lg' }: { name: string; className?: string }) {
  return (
    <span className={`material-symbols-outlined ${className}`} aria-hidden="true">
      {name}
    </span>
  )
}

export function Card({
  children,
  className = '',
}: {
  children: React.ReactNode
  className?: string
}) {
  return (
    <div className={`bg-surface rounded-xl border border-hairline/80 shadow-soft ${className}`}>
      {children}
    </div>
  )
}

export function Badge({
  children,
  variant = 'neutral',
}: {
  children: React.ReactNode
  variant?: 'success' | 'warning' | 'danger' | 'neutral' | 'accent'
}) {
  const styles: Record<string, string> = {
    success: 'bg-emerald-bg text-emerald-ink',
    warning: 'bg-amber-bg text-amber-ink',
    danger: 'bg-red-bg text-red-ink',
    accent: 'bg-cream-tint text-roast',
    neutral: 'bg-surface-subtle text-ink-secondary border border-hairline',
  }
  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium whitespace-nowrap ${styles[variant]}`}
    >
      {children}
    </span>
  )
}

export function EmptyState({
  icon = 'inbox',
  title,
  description,
  action,
}: {
  icon?: string
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-12 px-6">
      <div className="w-12 h-12 rounded-xl bg-cream-tint text-roast flex items-center justify-center mb-3">
        <Icon name={icon} className="text-2xl" />
      </div>
      <h3 className="text-base font-semibold text-ink-main">{title}</h3>
      <p className="text-sm text-ink-secondary max-w-md mt-1">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function LoadingSpinner({ label = 'Loading...' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-12 text-sm text-ink-secondary">
      <div className="w-4 h-4 rounded-full border-2 border-hairline border-t-roast animate-spin" />
      <span>{label}</span>
    </div>
  )
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-xl bg-red-bg border border-red-200 px-4 py-3 text-sm text-red-ink flex items-center justify-between gap-4">
      <div className="flex items-center gap-2">
        <Icon name="error" className="text-base shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="px-3 py-1 rounded-md bg-white border border-red-200 text-xs font-medium hover:bg-red-50 shrink-0"
        >
          Retry
        </button>
      )}
    </div>
  )
}
