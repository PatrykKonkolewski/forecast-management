import { createContext, useContext, useState, useEffect } from 'react'
import { authApi } from '../utils/api'

const AuthContext = createContext(null)

// Przechowuje dane zalogowanego użytkownika
export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem('user')) } catch { return null }
  })
  const [loading, setLoading] = useState(false)

  const login = async (email, password) => {
    setLoading(true)
    try {
      const { data } = await authApi.login(email, password)
      localStorage.setItem('token', data.access_token)
      localStorage.setItem('user', JSON.stringify(data.user))
      setUser(data.user)
      return data.user
    } finally {
      setLoading(false)
    }
  }

  // Logowanie przez Microsoft: backend przekazuje własny token w adresie, dane użytkownika pobieramy z /auth/me
  const loginWithToken = async (token) => {
    localStorage.setItem('token', token)
    try {
      const { data } = await authApi.me()
      localStorage.setItem('user', JSON.stringify(data))
      setUser(data)
      return data
    } catch (e) {
      localStorage.removeItem('token')
      throw e
    }
  }

  const logout = () => {
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, login, loginWithToken, logout, loading }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)