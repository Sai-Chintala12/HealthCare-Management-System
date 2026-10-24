import { useState } from 'react'
import { Link } from 'react-router-dom'
import { authAPI, getErrorMessage } from '../api'
import AuthShell from '../components/AuthShell'
import { Button, Field } from '../components/ui'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const { data } = await authAPI.forgot(email)
      setMessage(data.message)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell title="Reset your password" subtitle="We will email you a link">
      {message ? (
        <div className="space-y-4">
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{message}</div>
          <Link to="/login" className="inline-block text-sm font-medium text-teal-700 hover:underline">Back to sign in</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-5">
          {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
          <Field id="email" label="Email" type="email" autoComplete="email" value={email}
            onChange={(e) => setEmail(e.target.value)} required />
          <Button type="submit" loading={loading} className="w-full">Send reset link</Button>
          <Link to="/login" className="block text-center text-sm text-slate-500 hover:underline">Back to sign in</Link>
        </form>
      )}
    </AuthShell>
  )
}