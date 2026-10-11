import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Calendar, Check, X, CalendarClock, ClipboardCheck } from 'lucide-react'
import SlotPicker, { t12, dayLabel } from './SlotPicker'
import { Badge, Button, EmptyState } from './ui'

const STATUS = {
  pending: ['amber', 'Waiting for the doctor'], proposed: ['amber', 'New time proposed'],
  approved: ['green', 'Confirmed'], declined: ['red', 'Declined'], cancelled: ['slate', 'Cancelled'],
  completed: ['slate', 'Completed'], expired: ['slate', 'Expired'],
}
const BOOKED = { doctor: 'Booked by the doctor', helpdesk: 'Booked by the help desk' }
const field = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20'

function Item({ a, role, onAction, fetchSlots }) {
  const [panel, setPanel] = useState(null)
  const [text, setText] = useState('')
  const [slot, setSlot] = useState(null)
  const [busy, setBusy] = useState(false)
  const future = new Date(a.start_at) > new Date()
  const [tone, label] = STATUS[a.status] || ['slate', a.status]
  const shownLabel = role === 'doctor' && a.status === 'pending' ? 'Needs your answer' : label
  const who = role === 'patient' ? `Dr. ${a.doctor.name}` : a.patient.name

  const run = async (kind, payload) => {
    setBusy(true)
    const ok = await onAction(kind, a, payload)
    setBusy(false)
    if (ok) { setPanel(null); setText(''); setSlot(null) }
  }
  const close = () => { setPanel(null); setText(''); setSlot(null) }

  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-slate-900">
            {dayLabel(a.date)} · {t12(a.time)} to {t12(a.end_time)}
          </p>
          <p className="mt-0.5 text-sm text-slate-700">
            {who}
            {role === 'patient' && a.doctor.specialization && <span className="text-slate-400"> · {a.doctor.specialization}</span>}
            {role === 'doctor' && a.patient.phone && <span className="text-slate-400"> · {a.patient.phone}</span>}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {a.late_cancel && <Badge tone="amber">Late cancellation</Badge>}
          <Badge tone={tone}>{shownLabel}</Badge>
        </div>
      </div>

      <div className="mt-2 space-y-1 text-sm text-slate-600">
        {a.reason && <p>Reason: {a.reason}</p>}
        {a.episode_title && <p><Badge tone="slate">Follow-up</Badge> <span className="ml-1">{a.episode_title}</span></p>}
        {a.original && a.status === 'proposed' && (
          <p className="text-amber-700">Originally requested {dayLabel(a.original.date)} at {t12(a.original.time)}</p>
        )}
        {a.doctor_note && <p className="italic">Doctor's note: "{a.doctor_note}"</p>}
        {a.status === 'cancelled' && (
          <p>Cancelled by the {a.cancelled_by}{a.cancel_reason ? `: "${a.cancel_reason}"` : ''}</p>
        )}
        {BOOKED[a.booked_by_role] && <p className="text-xs text-slate-400">{BOOKED[a.booked_by_role]}</p>}
      </div>

      {panel === null && (
        <div className="mt-3 flex flex-wrap gap-2">
          {role === 'patient' && a.status === 'proposed' && future && (<>
            <Button loading={busy} onClick={() => run('accept')}><Check className="h-4 w-4" /> Accept new time</Button>
            <Button variant="secondary" disabled={busy} onClick={() => run('refuse')}><X className="h-4 w-4" /> Decline</Button>
          </>)}
          {role === 'patient' && ['pending', 'approved'].includes(a.status) && future && (
            <Button variant="secondary" onClick={() => setPanel('cancel')}>Cancel appointment</Button>
          )}
          {role === 'doctor' && a.status === 'pending' && future && (<>
            <Button loading={busy} onClick={() => run('approve')}><Check className="h-4 w-4" /> Approve</Button>
            <Button variant="secondary" onClick={() => setPanel('decline')}><X className="h-4 w-4" /> Decline</Button>
            <Button variant="secondary" onClick={() => setPanel('propose')}><CalendarClock className="h-4 w-4" /> Propose another time</Button>
          </>)}
          {role === 'doctor' && a.status === 'approved' && future && (
            <Button variant="secondary" onClick={() => setPanel('cancel')}>Cancel appointment</Button>
          )}
          {role === 'doctor' && a.status === 'approved' && !future && (
            <Button loading={busy} onClick={() => run('complete')}><ClipboardCheck className="h-4 w-4" /> Mark completed</Button>
          )}
          {role === 'doctor' && (a.status === 'completed' || (a.status === 'approved' && !future)) && (
            <Link to={`/doctor/patients/${a.patient.patient_id}`}
              className="inline-flex items-center rounded-lg border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50">
              Write the visit
            </Link>
          )}
        </div>
      )}

      {(panel === 'cancel' || panel === 'decline') && (
        <div className="mt-3 space-y-3 rounded-lg bg-slate-50 p-3">
          <input aria-label="Note" maxLength={300} value={text} onChange={(e) => setText(e.target.value)}
            placeholder={panel === 'cancel' ? 'Reason (optional)' : 'Note to the patient (optional)'} className={field} />
          <div className="flex gap-2">
            <Button variant="danger" loading={busy}
              onClick={() => run(panel, panel === 'cancel' ? { reason: text } : { note: text })}>
              {panel === 'cancel' ? 'Confirm cancellation' : 'Confirm decline'}
            </Button>
            <Button variant="secondary" onClick={close}>Back</Button>
          </div>
        </div>
      )}

      {panel === 'propose' && (
        <div className="mt-3 space-y-3 rounded-lg bg-slate-50 p-3">
          <SlotPicker fetchSlots={fetchSlots} value={slot} onChange={setSlot} />
          <input aria-label="Note" maxLength={300} value={text} onChange={(e) => setText(e.target.value)}
            placeholder="Note to the patient (optional)" className={field} />
          <div className="flex gap-2">
            <Button loading={busy} disabled={!slot} onClick={() => run('propose', { ...slot, note: text })}>Send new time</Button>
            <Button variant="secondary" onClick={close}>Back</Button>
          </div>
        </div>
      )}
    </div>
  )
}

function Section({ title, items, ...rest }) {
  if (items.length === 0) return null
  return (
    <section>
      <h3 className="mb-2 text-sm font-semibold text-slate-900">{title} ({items.length})</h3>
      <div className="space-y-3">{items.map((a) => <Item key={a.id} a={a} {...rest} />)}</div>
    </section>
  )
}

export default function AppointmentList({ items, role, onAction, fetchSlots }) {
  const now = new Date()
  const future = (a) => new Date(a.start_at) > now
  const needs = (a) => (role === 'doctor'
    ? (a.status === 'pending' && future(a)) || (a.status === 'approved' && !future(a))
    : a.status === 'proposed' && future(a))
  const attention = items.filter(needs)
  const upcoming = items.filter((a) => !needs(a) && future(a) && ['pending', 'proposed', 'approved'].includes(a.status))
    .sort((x, y) => new Date(x.start_at) - new Date(y.start_at))
  const past = items.filter((a) => !attention.includes(a) && !upcoming.includes(a))

  if (items.length === 0) {
    return <EmptyState icon={Calendar} title="No appointments yet" text="Booked appointments will appear here." />
  }
  const common = { role, onAction, fetchSlots }
  return (
    <div className="space-y-6">
      <Section title={role === 'doctor' ? 'Needs your attention' : 'Needs your answer'} items={attention} {...common} />
      <Section title="Upcoming" items={upcoming} {...common} />
      <Section title="Past" items={past} {...common} />
    </div>
  )
}