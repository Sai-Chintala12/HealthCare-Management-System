import { useState } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { authAPI, getErrorMessage } from '../api'
import AuthShell from '../components/AuthShell'
import PasswordInput from '../components/PasswordInput'
import { Button, Field } from '../components/ui'
import { useToast } from '../components/Toast'

export default function Login() {
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [unverified, setUnverified] = useState(false)
  const [info, setInfo] = useState('')
  const [loading, setLoading] = useState(false)
  const { login } = useAuth()
const toast = useToast()
  const navigate = useNavigate()
  const state = useLocation().state || {}

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setInfo('')
    setUnverified(false)
    setLoading(true)
    try {
      const user = await login(form.email, form.password)
      navigate(`/${user.role}`, { replace: true })
    } catch (err) {
      setError(getErrorMessage(err))
      setUnverified(err.response?.data?.code === 'unverified')
    } finally {
      setLoading(false)
    }
  }

  const resend = async () => {
    try {
      const { data } = await authAPI.resendVerification(form.email)
      setInfo(data.message)
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  return (
    <AuthShell title="Welcome back" subtitle="Sign in to your account">
      <form onSubmit={submit} className="space-y-5">
        {state.registered && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
            Account created. We sent you a link to confirm your email. Open it, then sign in.
          </div>
        )}
        {state.reset && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
            Password updated. Please sign in.
          </div>
        )}
        {info && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{info}</div>}
        {error && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
            {unverified && (
              <button type="button" onClick={resend} className="mt-2 block font-medium underline">
                Send the confirmation email again
              </button>
            )}
          </div>
        )}
        <Field id="email" label="Email" type="email" autoComplete="email" placeholder="you@example.com"
          value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
        <PasswordInput id="password" label="Password" autoComplete="current-password"
          value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <div className="text-right">
          <Link to="/forgot-password" className="text-sm font-medium text-teal-700 hover:underline">Forgot your password?</Link>
        </div>
        <Button type="submit" loading={loading} className="w-full">Sign in</Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        New here?{' '}
        <Link to="/register" className="font-medium text-teal-700 hover:underline">Create an account</Link>
      </p>
    </AuthShell>
  )
}