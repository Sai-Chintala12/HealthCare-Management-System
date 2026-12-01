import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { dashboardAPI, getErrorMessage } from '../../api'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../components/Toast'
import Attention from '../../components/Attention'
import { t12 } from '../../components/SlotPicker'
import { Badge, Card } from '../../components/ui'

const day = (iso) => new Date(iso + 'T00:00:00').toLocaleDateString([], { month: 'short', day: 'numeric' })

export default function Dashboard() {
  const { user } = useAuth()
  const toast = useToast()
  const [d, setD] = useState(null)

  const load = useCallback(async () => {
    try {
      const { data } = await dashboardAPI.doctor()
      setD(data)
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }, [toast])

  useEffect(() => {
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [load])

  if (!d) return <p className="text-sm text-slate-400">Loading…</p>
  const a = d.attention

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Hello, Dr. {user.full_name}</h1>
        <p className="text-sm text-slate-500">
          {d.patients} patient{d.patients === 1 ? '' : 's'} on your list · {d.today.length} appointment{d.today.length === 1 ? '' : 's'} today
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Today">
          {d.today.length === 0 ? <p className="text-sm text-slate-500">Nothing confirmed for today.</p> : (
            <ul className="divide-y divide-slate-100">
              {d.today.map((x) => (
                <li key={x.id} className="flex items-center justify-between gap-3 py-2.5">
                  <div>
                    <p className="text-sm font-medium text-slate-900">{t12(x.time)} · {x.patient.name}</p>
                    <p className="text-xs text-slate-500">{[x.hospital?.name, x.reason].filter(Boolean).join(' · ')}</p>
                  </div>
                  {x.urgent && <Badge tone="red">Urgent</Badge>}
                </li>
              ))}
            </ul>
          )}
          <Link to="/doctor/appointments" className="mt-3 inline-block text-sm font-medium text-teal-700 hover:underline">All appointments</Link>
        </Card>

        <Attention items={[
          { count: a.appointment_requests, text: 'Appointment requests to answer', to: '/doctor/appointments' },
          { count: a.reschedules, text: 'Patients asking to reschedule', to: '/doctor/appointments' },
          { count: a.not_acknowledged, text: 'Bookings the patient has not acknowledged', to: '/doctor/appointments' },
          { count: a.patient_requests, text: 'New patient requests', to: '/doctor/requests' },
          { count: a.hospital_approvals, text: 'Hospital approvals pending', to: '/doctor/hospitals' },
          { count: a.unread, text: 'Unread notifications', to: '/doctor' },
        ]} />
      </div>

      <Card title="Follow-ups due in the next 7 days">
        {d.follow_ups.length === 0 ? <p className="text-sm text-slate-500">No follow-ups are due.</p> : (
          <ul className="divide-y divide-slate-100">
            {d.follow_ups.map((f) => (
              <li key={`${f.patient_id}-${f.title}`} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                <Link to={`/doctor/patients/${f.patient_id}`} className="text-slate-800 hover:text-teal-700">
                  {f.patient} <span className="text-slate-400">· {f.title}</span>
                </Link>
                <Badge tone={f.overdue ? 'red' : 'amber'}>{f.overdue ? 'Overdue' : 'Due'} {day(f.date)}</Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}