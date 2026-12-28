import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../store/AuthContext'
import { authApi } from '../utils/api'

const SSO_ERRORS = {
  denied: 'Logowanie przez Microsoft zostało odrzucone lub anulowane. Jeśli nie masz dostępu do aplikacji, napisz do IT.',
  state: 'Sesja logowania wygasła. Spróbuj ponownie.',
  token: 'Nie udało się zweryfikować logowania Microsoft. Spróbuj ponownie.',
  account: 'To konto nie może zostać zalogowane (brak e-maila lub konflikt konta). Skontaktuj się z administratorem.',
  inactive: 'Twoje konto jest nieaktywne. Skontaktuj się z administratorem.',
}

export default function LoginPage() {
  const { login, loading } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [cfg, setCfg] = useState({ sso: false, local: true })

  useEffect(() => {
    authApi.config().then(({ data }) => setCfg(data)).catch(() => {})
    const code = new URLSearchParams(window.location.search).get('sso_error')
    if (code) setError(SSO_ERRORS[code] || 'Logowanie przez Microsoft nie powiodło się.')
  }, [])

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    try {
      const user = await login(email, password)
      navigate(user.role === 'management' ? '/management' : '/dashboard')
    } catch (err) {
      setError(err.response?.data?.detail || 'Błąd logowania. Sprawdź dane.')
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-100 p-4">
      <div className="absolute inset-0 bg-[linear-gradient(to_right,#cbd5e1_1px,transparent_1px),linear-gradient(to_bottom,#cbd5e1_1px,transparent_1px)] bg-[size:4rem_4rem] opacity-40" />

      <div className="relative w-full max-w-sm">
        <div className="mb-8 text-center">
          <div className="inline-flex items-center justify-center w-16 h-16 mb-4">
            <img src="/logo.png" alt="logo" className="w-16 h-16 object-contain" />
          </div>
          <h1 className="text-2xl font-semibold text-slate-800 tracking-tight">Forecast Management</h1>
          <p className="text-slate-500 text-sm mt-1">Panel zarządzania prognozami</p>
        </div>

        <div className="card p-6">
          {cfg.sso && (
            <a href="/api/auth/sso/login" className="btn-primary w-full py-2.5 block text-center">
              Zaloguj przez Microsoft
            </a>
          )}
          {cfg.sso && cfg.local && <div className="text-center text-slate-400 text-xs my-4">lub</div>}
          {!cfg.local && error && (
            <div className="bg-red-50 border border-red-200 text-red-700 text-sm px-3 py-2 rounded-lg mt-4">{error}</div>
          )}
          {cfg.local && <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="label">Email</label>
              <input
                className="input"
                type="email"
                placeholder="jan@firma.pl"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoFocus
              />
            </div>
            <div>
              <label className="label">Hasło</label>
              <input
                className="input"
                type="password"
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>

            {error && (
              <div className="bg-red-50 border border-red-200 text-red-700 text-sm px-3 py-2 rounded-lg">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="btn-primary w-full py-2.5 mt-2"
              disabled={loading}
            >
              {loading ? 'Logowanie...' : 'Zaloguj się'}
            </button>
          </form>}
        </div>

        <p className="text-center text-slate-400 text-xs mt-6 font-mono">
          Sales Forecast System
        </p>
      </div>
    </div>
  )
}