import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { LayoutDashboard, Activity, Calendar, CalendarClock, FileText, Watch, Users, Bot, Settings, LogOut, HeartPulse, BookOpen, ShieldCheck, ShieldAlert, X, Building2 } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { privacyAPI, appointmentAPI } from '../api'
import NotificationBell from './NotificationBell'

const NAV = {
  patient: [
    { to: '/patient', label: 'Dashboard', icon: LayoutDashboard, end: true },
    { to: '/patient/health', label: 'Health', icon: Activity },
    { to: '/patient/wearables', label: 'Wearables', icon: Watch },
    { to: '/patient/doctors', label: 'Doctors', icon: Users },
    { to: '/patient/appointments', label: 'Appointments', icon: Calendar },
    { to: '/patient/documents', label: 'Documents', icon: FileText },
    { to: '/patient/record', label: 'Record book', icon: BookOpen },
    { to: '/patient/privacy', label: 'Privacy', icon: ShieldCheck },
    { to: '/patient/assistant', label: 'AI Assistant', icon: Bot },
  ],
  doctor: [
    { to: '/doctor', label: 'Dashboard', icon: LayoutDashboard, end: true },
    { to: '/doctor/patients', label: 'Patients', icon: Users },
    { to: '/doctor/requests', label: 'Requests', icon: FileText },
    { to: '/doctor/appointments', label: 'Appointments', icon: Calendar },
    { to: '/doctor/assistant', label: 'AI Assistant', icon: Bot },
    { to: '/doctor/hospitals', label: 'Hospitals', icon: Building2 },
  ],
    helpdesk: [
    { to: '/helpdesk', label: 'Doctors', icon: Users, end: true },
    { to: '/helpdesk/patients', label: 'Patients', icon: FileText },
    { to: '/helpdesk/appointments', label: 'Appointments', icon: Calendar },
  ],
}

function EmergencyBanner({ userId }) {
  const key = `seenEmergency:${userId}`
  const [alerts, setAlerts] = useState([])
  const [seen, setSeen] = useState(() => Number(localStorage.getItem(key) || 0))

  useEffect(() => {
    let alive = true
    const load = () => privacyAPI.alerts().then((r) => { if (alive) setAlerts(r.data) }).catch(() => {})
    load()
    const id = setInterval(load, 30000)
    return () => { alive = false; clearInterval(id) }
  }, [])

  const fresh = alerts.filter((a) => a.id > seen)
  if (fresh.length === 0) return null
  const a = fresh[0]
  const dismiss = () => {
    const max = Math.max(...alerts.map((x) => x.id))
    localStorage.setItem(key, String(max))
    setSeen(max)
  }

  return (
    <div role="alert" className="flex items-start justify-between gap-3 border-b border-red-200 bg-red-50 px-6 py-3 text-sm text-red-800">
      <p className="flex items-start gap-2">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
        <span>
          Dr. {a.doctor_name} used emergency access to your live data at{' '}
          {new Date(a.created_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}. Reason: {a.reason}.{' '}
          <Link to="/patient/privacy" onClick={dismiss} className="font-medium underline">Review access</Link>
        </span>
      </p>
      <button onClick={dismiss} aria-label="Dismiss" className="rounded p-1 hover:bg-red-100"><X className="h-4 w-4" /></button>
    </div>
  )
}

function AppointmentBanner({ role }) {
  const [soon, setSoon] = useState(null)
  useEffect(() => {
    let alive = true
    const load = () => appointmentAPI.soon().then((r) => { if (alive) setSoon(r.data) }).catch(() => {})
    load()
    const id = setInterval(load, 60000)
    return () => { alive = false; clearInterval(id) }
  }, [])
  if (!soon || (!soon.next && !soon.pending && !soon.to_acknowledge)) return null
  const n = soon.next
  const who = n ? (role === 'patient' ? `Dr. ${n.doctor.name}` : n.patient.name) : ''
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-teal-200 bg-teal-50 px-6 py-2.5 text-sm text-teal-900">
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <CalendarClock className="h-4 w-4" />
        {n && <span>Appointment {new Date(n.start_at).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' })} with {who}.</span>}
        {role === 'doctor' && soon.pending > 0 && <span>{soon.pending} request{soon.pending > 1 ? 's' : ''} waiting for your answer.</span>}
        {role === 'patient' && soon.to_acknowledge > 0 && (
          <span className="font-medium">{soon.to_acknowledge} appointment{soon.to_acknowledge > 1 ? 's' : ''} to acknowledge.</span>
        )}
      </p>
      <Link to={`/${role}/appointments`} className="font-medium underline">Open appointments</Link>
    </div>
  )
}

export default function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const items = NAV[user.role] || []

  const signOut = () => {
    logout()
    navigate('/login')
  }

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 flex-col border-r border-slate-200 bg-white md:flex">
        <div className="flex h-16 items-center gap-2 border-b border-slate-100 px-5 font-semibold text-slate-900">
          <HeartPulse className="h-5 w-5 text-teal-600" /> CareConnect
        </div>
        <nav className="flex-1 space-y-1 p-3">
          {items.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  isActive ? 'bg-teal-50 text-teal-800' : 'text-slate-600 hover:bg-slate-50'}`}>
              <Icon className="h-4 w-4" /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-100 p-3">
          <NavLink to={`/${user.role}/settings`}
            className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50">
            <Settings className="h-4 w-4" /> Settings
          </NavLink>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-6">
          <p className="text-sm text-slate-500">
            Signed in as{' '}
            <span className="font-medium text-slate-900">
              {user.role === 'doctor' ? 'Dr. ' : ''}{user.full_name}
            </span>
          </p>
          <div className="flex items-center gap-1">
            {['patient', 'doctor'].includes(user.role) && <NotificationBell />}
            <button onClick={signOut}
              className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100">
              <LogOut className="h-4 w-4" /> Sign out
            </button>
          </div>
        </header>
        {user.role === 'patient' && <EmergencyBanner userId={user.id} />}
        <AppointmentBanner role={user.role} />
        <main className="min-w-0 flex-1 overflow-x-hidden p-6"><Outlet /></main>
      </div>
    </div>
  )
}