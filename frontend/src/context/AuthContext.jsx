import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import {
  clearStoredAuth,
  getStoredToken,
  getStoredUser,
  setStoredAuth,
  setUnauthorizedHandler,
  traumaApi,
} from '../services/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => getStoredToken())
  const [user, setUser] = useState(() => getStoredUser())
  const [checkingSession, setCheckingSession] = useState(Boolean(getStoredToken()))
  const [sessionNotice, setSessionNotice] = useState('')

  const logout = useCallback((notice = '') => {
    clearStoredAuth()
    setToken(null)
    setUser(null)
    setSessionNotice(notice)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (getStoredToken()) {
        logout('Your session expired or was rejected. Please sign in again.')
      }
    })
    return () => setUnauthorizedHandler(null)
  }, [logout])

  useEffect(() => {
    let active = true
    async function verifySession() {
      if (!token) {
        setCheckingSession(false)
        return
      }
      try {
        const me = await traumaApi.getMe()
        if (active) {
          setUser(me)
          setStoredAuth(token, me)
          setSessionNotice('')
        }
      } catch (err) {
        if (active && err?.response?.status === 401) {
          logout('Your session expired. Please sign in again.')
        }
      } finally {
        if (active) setCheckingSession(false)
      }
    }
    verifySession()
    return () => {
      active = false
    }
  }, [token, logout])

  const login = useCallback(async (username, password) => {
    const data = await traumaApi.login(username, password)
    setStoredAuth(data.access_token, data.user)
    setToken(data.access_token)
    setUser(data.user)
    setSessionNotice('')
    return data.user
  }, [])

  const value = {
    token,
    user,
    isAuthenticated: Boolean(token && user),
    isStaff: user?.role === 'hospital_staff' || user?.role === 'admin',
    isDispatcher: user?.role === 'dispatcher' || user?.role === 'admin',
    isAdmin: user?.role === 'admin',
    checkingSession,
    sessionNotice,
    clearSessionNotice: () => setSessionNotice(''),
    login,
    logout,
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
