import React, { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  Activity,
  Building2,
  ClipboardCheck,
  LayoutDashboard,
  LogIn,
  LogOut,
  MapPin,
  Menu,
  PhoneCall,
  PlusCircle,
  ShieldAlert,
  X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

const NAV_ITEMS = [
  { to: '/', label: 'Dispatcher Dashboard', icon: LayoutDashboard, end: true },
  { to: '/incidents/new', label: 'New Incident', icon: PlusCircle },
  { to: '/map', label: 'Hospital Map', icon: MapPin },
  { to: '/hospitals', label: 'Hospitals', icon: Building2 },
  { to: '/staff', label: 'Staff Check-In', icon: ClipboardCheck },
]

export default function Layout({ health, backendOnline }) {
  const { user, isAuthenticated, logout, sessionNotice, clearSessionNotice } = useAuth()
  const [mobileOpen, setMobileOpen] = useState(false)
  const navigate = useNavigate()

  const handleSignOut = () => {
    logout('')
    navigate('/')
    setMobileOpen(false)
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Persistent emergency disclaimer banner */}
      <div className="bg-red-700 px-4 py-1.5 text-center text-xs font-medium text-white">
        <span className="inline-flex flex-wrap items-center justify-center gap-1.5">
          <PhoneCall className="h-3.5 w-3.5 shrink-0" />
          <strong>PROTOTYPE ONLY:</strong> Never delay emergency calls or replace{' '}
          <a href="tel:108" className="font-bold underline hover:text-red-100">
            108
          </a>{' '}
          /{' '}
          <a href="tel:112" className="font-bold underline hover:text-red-100">
            112
          </a>{' '}
          dispatchers or clinical judgment. Seeded records are <strong>DEMO DATA</strong>.
        </span>
      </div>

      <div className="flex min-h-[calc(100vh-28px)]">
        {/* Desktop Sidebar */}
        <aside className="hidden w-64 shrink-0 flex-col bg-[#0b1220] text-slate-200 lg:flex">
          <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-red-600 text-white shadow-sm">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-bold tracking-tight text-white">TRAUMA-LINK</div>
              <div className="text-[11px] font-medium text-slate-400">Emergency Care Prototype</div>
            </div>
          </div>

          <nav className="flex-1 space-y-1 px-3 py-4">
            {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                    isActive
                      ? 'bg-red-600 text-white shadow-xs'
                      : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {label}
              </NavLink>
            ))}
          </nav>

          {/* Backend Health Box */}
          <div className="border-t border-slate-800 p-4 text-xs">
            <div className="mb-2 flex items-center justify-between">
              <span className="font-semibold text-slate-300">Backend API</span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  backendOnline
                    ? 'bg-emerald-500/20 text-emerald-300'
                    : 'bg-red-500/20 text-red-300'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    backendOnline ? 'bg-emerald-400' : 'bg-red-400'
                  }`}
                />
                {backendOnline ? 'Connected' : 'Offline'}
              </span>
            </div>
            {backendOnline && health && (
              <div className="space-y-1 text-[11px] text-slate-400">
                <div className="flex items-center justify-between">
                  <span>Database</span>
                  <span className={health.database_connected ? 'text-emerald-300' : 'text-red-300'}>
                    {health.database_connected ? 'OK' : 'Error'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span>ML Advisory</span>
                  <span className={health.ml_model_loaded ? 'text-emerald-300' : 'text-amber-300'}>
                    {health.ml_model_loaded ? 'Loaded' : 'Fallback'}
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* Auth Footer */}
          <div className="border-t border-slate-800 p-4">
            {isAuthenticated ? (
              <div className="space-y-2.5">
                <div className="text-xs">
                  <div className="truncate font-semibold text-white">{user.full_name}</div>
                  <div className="text-[11px] uppercase tracking-wide text-slate-400">
                    {user.role.replace('_', ' ')}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleSignOut}
                  className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out
                </button>
              </div>
            ) : (
              <NavLink
                to="/staff"
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-white transition hover:bg-slate-700"
              >
                <LogIn className="h-3.5 w-3.5" />
                Staff / Admin Sign In
              </NavLink>
            )}
          </div>
        </aside>

        {/* Main content column */}
        <div className="flex min-w-0 flex-1 flex-col">
          {/* Mobile & Tablet Header */}
          <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-[#0b1220] px-4 py-3 text-white lg:hidden">
            <div className="flex items-center gap-2">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-red-600">
                <ShieldAlert className="h-4 w-4" />
              </div>
              <span className="font-bold tracking-tight">TRAUMA-LINK</span>
            </div>
            <div className="flex items-center gap-2">
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  backendOnline
                    ? 'bg-emerald-500/20 text-emerald-300'
                    : 'bg-red-500/20 text-red-300'
                }`}
              >
                <Activity className="h-3 w-3" />
                {backendOnline ? 'Online' : 'Offline'}
              </span>
              <button
                type="button"
                aria-label="Toggle navigation menu"
                onClick={() => setMobileOpen((v) => !v)}
                className="rounded-lg p-1.5 text-slate-200 hover:bg-slate-800"
              >
                {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
              </button>
            </div>
          </header>

          {/* Mobile Drawer */}
          {mobileOpen && (
            <div className="border-b border-slate-800 bg-[#162033] px-3 py-3 text-white lg:hidden">
              <nav className="space-y-1">
                {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={end}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${
                        isActive ? 'bg-red-600 text-white' : 'text-slate-200 hover:bg-slate-700'
                      }`
                    }
                  >
                    <Icon className="h-4 w-4" />
                    {label}
                  </NavLink>
                ))}
                {isAuthenticated && (
                  <button
                    type="button"
                    onClick={handleSignOut}
                    className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-200 hover:bg-slate-700"
                  >
                    <LogOut className="h-4 w-4" />
                    Sign Out ({user.username})
                  </button>
                )}
              </nav>
            </div>
          )}

          {/* Session expiry notice */}
          {sessionNotice && (
            <div className="flex items-center justify-between border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900 sm:px-6">
              <span>{sessionNotice}</span>
              <button
                type="button"
                onClick={clearSessionNotice}
                className="font-semibold underline hover:text-amber-950"
              >
                Dismiss
              </button>
            </div>
          )}

          {/* Disconnected backend banner */}
          {!backendOnline && (
            <div className="border-b border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-red-800 sm:px-6">
              Backend connection unavailable. Confirm FastAPI is running on the configured API URL.
              Live hospital availability cannot be confirmed — call{' '}
              <a href="tel:108" className="font-bold underline">
                108
              </a>{' '}
              /{' '}
              <a href="tel:112" className="font-bold underline">
                112
              </a>
              .
            </div>
          )}

          {/* Page Content */}
          <main className="mx-auto min-w-0 w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  )
}
