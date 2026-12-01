import { useEffect, useState } from 'react'
import { notificationAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import { Card, Switch } from './ui'

export default function NotificationPrefs() {
  const toast = useToast()
  const [prefs, setPrefs] = useState(null)

  useEffect(() => {
    notificationAPI.prefs().then((r) => setPrefs(r.data)).catch((e) => toast.error(getErrorMessage(e)))
  }, [toast])

  const toggle = async (p, value) => {
    setPrefs((list) => list.map((x) => (x.kind === p.kind ? { ...x, email: value } : x)))
    try {
      await notificationAPI.setPref(p.kind, value)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setPrefs((list) => list.map((x) => (x.kind === p.kind ? { ...x, email: !value } : x)))
    }
  }

  return (
    <Card title="Email notifications">
      <p className="mb-3 text-sm text-slate-500">
        Everything always appears in the bell. Choose what is also sent to your email. Emails say what happened and when,
        but never include reasons, notes or health details.
      </p>
      {!prefs ? <p className="text-sm text-slate-400">Loading…</p> : (
        <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {prefs.map((p) => (
            <li key={p.kind} className="flex items-center justify-between gap-4 px-4 py-3">
              <div>
                <p className="text-sm font-medium text-slate-800">{p.label}</p>
                <p className="text-xs text-slate-500">{p.hint}</p>
              </div>
              <Switch checked={p.email} label={`Email me about ${p.label}`} onChange={(v) => toggle(p, v)} />
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}