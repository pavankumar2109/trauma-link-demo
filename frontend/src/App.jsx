import React, { useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { traumaApi } from './services/api'
import Layout from './components/Layout'
import DispatcherDashboard from './pages/DispatcherDashboard'
import NewIncidentPage from './pages/NewIncidentPage'
import RecommendationsPage from './pages/RecommendationsPage'
import HospitalMapPage from './pages/HospitalMapPage'
import HospitalsListPage from './pages/HospitalsListPage'
import HospitalDetailsPage from './pages/HospitalDetailsPage'
import StaffDashboardPage from './pages/StaffDashboardPage'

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
      </BrowserRouter>
    </AuthProvider>
  )
}
