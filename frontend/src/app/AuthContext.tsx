import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken } from '../services/api'

export interface Business {
  id: string
  code?: string | null
  name: string
  sector: string
  location?: string | null
  region?: string | null
  timezone: string
  currency: string
  opening_days: string
  opening_hours?: string | null
  forecasts_stale: boolean
}

export interface AuthUser {
  user_id: string
  email: string
  full_name: string
  role: string
  business: Business
}

interface AuthContextValue {
  user: AuthUser | null
  loading: boolean
  dateRangeDays: number
  setDateRangeDays: (days: number) => void
  login: (email: string, password: string) => Promise<void>
  register: (payload: {
    email: string
    password: string
    full_name: string
    business_name: string
    sector?: string
    location?: string
  }) => Promise<void>
  logout: () => void
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [loading, setLoading] = useState(true)
  const [dateRangeDays, setDateRangeDays] = useState(30)

  const refreshUser = useCallback(async () => {
    if (!getToken()) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const me = await api.get<AuthUser>('/auth/me')
      setUser(me)
    } catch {
      setToken(null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshUser()
  }, [refreshUser])

  const login = async (email: string, password: string) => {
    const res = await api.post<{ access_token: string }>('/auth/login', { email, password })
    setToken(res.access_token)
    await refreshUser()
  }

  const register = async (payload: {
    email: string
    password: string
    full_name: string
    business_name: string
    sector?: string
    location?: string
  }) => {
    const res = await api.post<{ access_token: string }>('/auth/register', {
      ...payload,
      sector: payload.sector || 'grocery',
      location: payload.location || 'Kochi',
      region: 'Kerala',
      timezone: 'Asia/Kolkata',
      currency: 'INR',
    })
    setToken(res.access_token)
    await refreshUser()
  }

  const logout = () => {
    setToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider
      value={{ user, loading, dateRangeDays, setDateRangeDays, login, register, logout, refreshUser }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
