import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarClock, Watch, Users } from 'lucide-react'
import { dashboardAPI, getErrorMessage } from '../../api'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../components/Toast'
import Attention from '../../components/Attention'
import { t12, dayLabel } from '../../components/SlotPicker'
import { CARDS, displayValue, statusOf } from '../../lib/metrics'
import { Badge, Card } from '../../components/ui'

const SHOWN = ['heartbeat', 'blood_pressure', 'blood_oxygen', 'steps', 'sleep_hours']
const day = (iso) => new Date(iso + 'T00:00:00').toLocaleDateString([], { month: 'short', day: 'numeric' })

export default function Dashboard() {
  const { user } = useAuth()
  const toast = useToast()
  const [d, setD] = useState(null)

  const load = useCallback(async () => {
    try {
      const { data } = await dashboardAPI.patient()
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
  const a = d.attention, n = d.next_appointment

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Hello, {user.full_name.split(' ')[0]}</h1>
        <p className="text-sm text-slate-500">Here is where things stand today.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Next appointment">
          {n ? (
            <div className="space-y-1">
              <p className="flex items-center gap-2 text-base font-semibold text-slate-900">
                <CalendarClock className="h-5 w-5 text-teal-600" /> {dayLabel(n.date)} · {t12(n.time)}
              </p>
              <p className="text-sm text-slate-700">Dr. {n.doctor.name}{n.doctor.specialization && ` · ${n.doctor.specialization}`}</p>
              {n.hospital && <p className="text-xs text-slate-500">{n.hospital.name}</p>}
              <div className="pt-1">
                <Badge tone={n.status === 'approved' ? 'green' : 'amber'}>
                  {n.status === 'approved' ? 'Confirmed' : n.status === 'proposed' ? 'New time proposed' : 'Waiting for the doctor'}
                </Badge>
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-500">
              You have nothing booked. <Link to="/patient/appointments" className="font-medium text-teal-700 hover:underline">Request an appointment</Link>
            </p>
          )}
        </Card>

        <Attention items={[
          { count: a.to_acknowledge, text: 'Appointments to acknowledge', to: '/patient/appointments' },
          { count: a.proposed, text: 'New times to accept or decline', to: '/patient/appointments' },
          { count: a.invitations, text: 'Invitations to connect with a doctor', to: '/patient/doctors' },
          { count: a.referrals, text: 'Doctors suggested to you', to: '/patient/doctors' },
          { count: a.history_requests, text: 'Doctors asking for older history', to: '/patient/privacy' },
          { count: a.unread, text: 'Unread notifications', to: '/patient' },
        ]} />
      </div>

      <Card title="Latest readings"
        action={d.device.has_device && (
          <span className="flex items-center gap-2 text-xs text-slate-500">
            <span className={`h-2 w-2 rounded-full ${d.device.connected ? 'bg-emerald-500' : 'bg-slate-300'}`} />
            {d.device.connected ? 'Device live' : 'Device offline'}
          </span>
        )}>
        {Object.keys(d.metrics).length === 0 ? (
          <p className="flex items-center gap-2 text-sm text-slate-500">
            <Watch className="h-4 w-4" /> No readings yet.{' '}
            <Link to="/patient/wearables" className="font-medium text-teal-700 hover:underline">Connect a device</Link>
          </p>
        ) : (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
            {CARDS.filter((c) => SHOWN.includes(c.key)).map((c) => {
              const value = displayValue(c, d.metrics)
              const status = statusOf(c, d.metrics)
              const Icon = c.icon
              return (
                <Link key={c.key} to="/patient/health" className="rounded-lg border border-slate-200 p-3 hover:border-teal-300">
                  <p className="flex items-center gap-1.5 text-xs text-slate-500"><Icon className="h-3.5 w-3.5" style={{ color: c.color }} />{c.label}</p>
                  <p className="mt-1 text-lg font-semibold text-slate-900">
                    {value ?? '—'}{value && !c.timeOnly && c.unit && <span className="ml-1 text-xs font-normal text-slate-400">{c.unit}</span>}
                  </p>
                  {status && <Badge tone={status === 'Normal' ? 'green' : 'amber'}>{status}</Badge>}
                </Link>
              )
            })}
          </div>
        )}
        {d.sugar && (
          <p className="mt-4 text-sm text-slate-600">
            Last blood sugar: <span className="font-medium text-slate-900">{d.sugar.value} mg/dL</span>
            {d.sugar.context && ` (${d.sugar.context.replace('_', ' ')})`}, {new Date(d.sugar.recorded_at).toLocaleDateString([], { month: 'short', day: 'numeric' })}
          </p>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Follow-ups">
          {d.follow_ups.length === 0 ? <p className="text-sm text-slate-500">No follow-ups planned.</p> : (
            <ul className="divide-y divide-slate-100">
              {d.follow_ups.map((f) => (
                <li key={f.title} className="flex items-center justify-between py-2 text-sm">
                  <span className="text-slate-700">{f.title}</span>
                  <Badge tone={f.overdue ? 'red' : 'amber'}>{f.overdue ? 'Overdue' : 'Due'} {day(f.date)}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Your care team">
          <p className="flex items-center gap-2 text-sm text-slate-700">
            <Users className="h-4 w-4 text-teal-600" />
            {d.care_team === 0 ? 'No doctors yet.' : `${d.care_team} doctor${d.care_team === 1 ? '' : 's'}.`}{' '}
            <Link to="/patient/doctors" className="font-medium text-teal-700 hover:underline">Manage</Link>
          </p>
        </Card>
      </div>
    </div>
  )
}