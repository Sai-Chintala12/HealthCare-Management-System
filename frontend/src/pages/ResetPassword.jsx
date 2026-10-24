import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { authAPI, getErrorMessage } from '../api'
import { checkPassword } from '../lib/password'
import AuthShell from '../components/AuthShell'
import PasswordInput from '../components/PasswordInput'
import { Button } from '../components/ui'

export default function ResetPassword() {
  const token = useSearchParams()[0].get('token')
  const navigate = useNavigate()
  const [pw, setPw] = useState('')
  const [again, setAgain] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    const { problems } = checkPassword(pw)
    if (problems.length) return setError(problems[0] + '.')
    if (pw !== again) return setError('Passwords do not match.')
    setLoading(true)
    try {
      await authAPI.reset(token, pw)
      navigate('/login', { state: { reset: true } })
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell title="Choose a new password" subtitle="Use a strong password you do not use anywhere else">
      {!token ? (
        <p className="text-sm text-red-700">This link is incomplete. <Link to="/forgot-password" className="underline">Ask for a new one</Link>.</p>
      ) : (
        <form onSubmit={submit} className="space-y-5">
          {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
          <PasswordInput id="pw" label="New password" meter value={pw} onChange={(e) => setPw(e.target.value)} />
          <PasswordInput id="pw2" label="Repeat the new password" value={again} onChange={(e) => setAgain(e.target.value)} />
          <Button type="submit" loading={loading} className="w-full">Update password</Button>
        </form>
      )}
    </AuthShell>
  )
}