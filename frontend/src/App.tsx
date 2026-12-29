import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './app/AppShell'
import { AuthProvider, useAuth } from './app/AuthContext'
import { LoadingSpinner } from './components/ui'
import { LoginPage } from './features/auth/LoginPage'
import { CopilotPage } from './features/copilot/CopilotPage'
import { CustomersCreditPage } from './features/customers/CustomersCreditPage'
import { OverviewPage } from './features/dashboard/OverviewPage'
import { FestivalPlannerPage } from './features/festivals/FestivalPlannerPage'
import { ForecastsPage } from './features/forecasts/ForecastsPage'
import { InventoryPage } from './features/inventory/InventoryPage'
import { ProductsPage } from './features/products/ProductsPage'
import { ReportsPage } from './features/reports/ReportsPage'
import { SalesPage } from './features/sales/SalesPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { SimulatorPage } from './features/simulator/SimulatorPage'
import { DataUploadPage } from './features/upload/DataUploadPage'

function ProtectedApp() {
  const { user, loading } = useAuth()
  if (loading) return <div className="min-h-screen flex items-center justify-center bg-canvas"><LoadingSpinner label="Starting Vipanika..." /></div>
  if (!user) return <Navigate to="/login" replace />
  return <AppShell />
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<ProtectedApp />}>
            <Route index element={<OverviewPage />} />
            <Route path="sales" element={<SalesPage />} />
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="products" element={<ProductsPage />} />
            <Route path="customers" element={<CustomersCreditPage />} />
            <Route path="forecasts" element={<ForecastsPage />} />
            <Route path="simulator" element={<SimulatorPage />} />
            <Route path="festivals" element={<FestivalPlannerPage />} />
            <Route path="copilot" element={<CopilotPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="upload" element={<DataUploadPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App
