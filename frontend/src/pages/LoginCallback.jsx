import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../store/AuthContext'

// Strona powrotu po logowaniu przez Microsoft: backend przekierowuje tu z tokenem w części #fragment adresu.
export default function LoginCallback() {
  const { loginWithToken } = useAuth()
  const navigate = useNavigate()
  const started = useRef(false)

  useEffect(() => {
    if (started.current) return
    started.current = true
    const token = new URLSearchParams(window.location.hash.replace(/^#/, '')).get('token')
    // usuń token z paska adresu i historii
    window.history.replaceState(null, '', '/login/callback')
    if (!token) {
      navigate('/login?sso_error=token', { replace: true })
      return
    }
    loginWithToken(token)
      .then((user) => navigate(user.role === 'management' ? '/management' : '/dashboard', { replace: true }))
      .catch(() => navigate('/login?sso_error=token', { replace: true }))
  }, [])

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-100 text-slate-500 text-sm">
      Logowanie...
    </div>
  )
}