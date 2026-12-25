import React, { Suspense, lazy, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { traumaApi } from './services/api'
import Layout from './components/Layout'
import { LoadingState } from './components/States'

const DispatcherDashboard = lazy(() => import('./pages/DispatcherDashboard'))
const NewIncidentPage = lazy(() => import('./pages/NewIncidentPage'))
const RecommendationsPage = lazy(() => import('./pages/RecommendationsPage'))
const HospitalMapPage = lazy(() => import('./pages/HospitalMapPage'))
const HospitalsListPage = lazy(() => import('./pages/HospitalsListPage'))
const HospitalDetailsPage = lazy(() => import('./pages/HospitalDetailsPage'))
const StaffDashboardPage = lazy(() => import('./pages/StaffDashboardPage'))

export default function App() {
  const [health, setHealth] = useState(null)
  const [backendOnline, setBackendOnline] = useState(true)

  useEffect(() => {
    let active = true
    const checkHealth = async () => {
      try {
        const data = await traumaApi.getHealth()
        if (active) {
          setHealth(data)
          setBackendOnline(true)
        }
      } catch {
        if (active) {
          setHealth(null)
          setBackendOnline(false)
        }
      }
    }
    checkHealth()
    const interval = setInterval(checkHealth, 30000)
    return () => {
      active = false
      clearInterval(interval)
    }
  }, [])

  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<LoadingState message="Loading page..." />}>
          <Routes>
            <Route element={<Layout health={health} backendOnline={backendOnline} />}>
              <Route index element={<DispatcherDashboard health={health} />} />
              <Route path="/incidents/new" element={<NewIncidentPage />} />
              <Route path="/recommendations/:incidentId" element={<RecommendationsPage />} />
              <Route path="/map" element={<HospitalMapPage />} />
              <Route path="/hospitals" element={<HospitalsListPage />} />
              <Route path="/hospitals/:hospitalId" element={<HospitalDetailsPage />} />
              <Route path="/staff" element={<StaffDashboardPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  )
}
