import { useCallback, useEffect, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { privacyAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import { Avatar, Badge, Card, EmptyState } from '../../components/ui'
import HistorySharing from '../../components/HistorySharing'
import AiConsent from '../../components/AiConsent'

const SWITCHES = [
  { key: 'live', label: 'Live metrics', hint: 'Heart rate, blood pressure, temperature, oxygen, steps, calories, sleep' },
  { key: 'sugar', label: 'Blood sugar history', hint: 'Readings you log yourself' },
  { key: 'safety', label: 'Safety information', hint: 'Allergies and current medications' },
]
const AREA = { live: 'Live metrics', sugar: 'Blood sugar history', record: 'Visit record',
  documents: 'Documents', emergency: 'Emergency access',   history: 'Shared history', ai: 'AI assistant', helpdesk: 'Help desk'}

function Switch({ checked, onChange, label }) {
  return (
    <button role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
      className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition ${checked ? 'bg-teal-600' : 'bg-slate-300'}`}>
      <span className={`inline-block h-4 w-4 rounded-full bg-white transition ${checked ? 'translate-x-6' : 'translate-x-1'}`} />
    </button>
  )
}

export default function Privacy() {
  const toast = useToast()
  const [doctors, setDoctors] = useState(null)
  const [log, setLog] = useState(null)

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([privacyAPI.doctors(), privacyAPI.log()])
      setDoctors(a.data)
      setLog(b.data)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setDoctors((d) => d ?? [])
      setLog((l) => l ?? [])
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const toggle = async (d, key, value) => {
    setDoctors((list) => list.map((x) => (x.relationship_id === d.relationship_id ? { ...x, [key]: value } : x)))
    try {
      await privacyAPI.setPermissions(d.relationship_id, { [key]: value })
    } catch (e) {
      toast.error(getErrorMessage(e))
      load()
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Privacy and access</h1>
        <p className="text-sm text-slate-500">
          Choose what each doctor on your care team can see, and review who has looked at your information.
          Changes apply immediately.
        </p>
      </div>

      <Card title="Who can see what">
        {doctors === null ? <p className="text-sm text-slate-400">Loading…</p>
          : doctors.length === 0 ? (
            <EmptyState icon={ShieldCheck} title="No doctors on your care team" text="Add a doctor on the Doctors page." />
          ) : (
            <div className="space-y-6">
              {doctors.map((d) => (
                <div key={d.relationship_id}>
                  <div className="mb-3 flex items-center gap-3">
                    <Avatar name={d.doctor_name} />
                    <div>
                      <p className="text-sm font-medium text-slate-900">Dr. {d.doctor_name}</p>
                      <p className="text-xs text-slate-500">{d.specialization || 'General practice'}</p>
                    </div>
                  </div>
                  <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                    {SWITCHES.map((s) => (
                      <li key={s.key} className="flex items-center justify-between gap-4 px-4 py-3">
                        <div>
                          <p className="text-sm font-medium text-slate-800">{s.label}</p>
                          <p className="text-xs text-slate-500">{s.hint}</p>
                        </div>
                        <Switch checked={d[s.key]} label={`${s.label} for Dr. ${d.doctor_name}`}
                          onChange={(v) => toggle(d, s.key, v)} />
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
              <p className="text-xs text-slate-400">
                A doctor always sees the visits they wrote themselves. Documents are shared one by one on the
                Documents page. In a real emergency a connected doctor can request temporary access to live
                metrics and safety information. You are told right away and it is recorded below.
              </p>
            </div>
          )}
      </Card>

      <AiConsent />

      <HistorySharing />
      <Card title="Access history">
        {log === null ? <p className="text-sm text-slate-400">Loading…</p>
          : log.length === 0 ? <p className="text-sm text-slate-400">Nobody has viewed your information yet.</p> : (
            <ul className="divide-y divide-slate-100">
              {log.map((r) => (
                <li key={r.id} className="flex flex-wrap items-start justify-between gap-2 py-3">
                  <div>
                    <p className="text-sm text-slate-900">
                      {r.actor} <span className="text-slate-500">· {r.detail || AREA[r.area] || r.area}</span>                    
                    </p>
                    {r.emergency && r.reason && <p className="mt-1 text-sm text-red-700">Reason given: {r.reason}</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    {r.emergency && <Badge tone="red">Emergency</Badge>}
                    <span className="text-xs text-slate-400">
                      {new Date(r.created_at).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        <p className="mt-3 text-xs text-slate-400">One entry is saved per viewing session (up to 30 minutes), not per refresh.</p>
      </Card>
    </div>
  )
}