import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { authAPI, getErrorMessage } from '../api'
import AuthShell from '../components/AuthShell'

export default function VerifyEmail() {
  const token = useSearchParams()[0].get('token')
  const [state, setState] = useState({ loading: true, ok: false, text: '' })

  useEffect(() => {
    if (!token) { setState({ loading: false, ok: false, text: 'This link is incomplete.' }); return }
    authAPI.verifyEmail(token)
      .then((r) => setState({ loading: false, ok: true, text: r.data.message }))
      .catch((e) => setState({ loading: false, ok: false, text: getErrorMessage(e) }))
  }, [token])

  return (
    <AuthShell title="Confirm your email" subtitle="One moment">
      {state.loading ? <p className="text-sm text-slate-500">Checking your link…</p> : (
        <div className="space-y-4">
          <div className={`rounded-lg border px-4 py-3 text-sm ${state.ok
            ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-red-200 bg-red-50 text-red-700'}`}>
            {state.text}
          </div>
          <Link to="/login" className="inline-block text-sm font-medium text-teal-700 hover:underline">Go to sign in</Link>
        </div>
      )}
    </AuthShell>
  )
}