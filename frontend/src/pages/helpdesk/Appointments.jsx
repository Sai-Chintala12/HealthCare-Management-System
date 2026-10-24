import { useCallback, useEffect, useState } from 'react'
import { Calendar } from 'lucide-react'
import { helpdeskAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import SlotPicker, { t12, dayLabel } from '../../components/SlotPicker'
import { Badge, Button, Card, EmptyState } from '../../components/ui'

const TONE = { pending: 'amber', proposed: 'amber', approved: 'green', cancelled: 'slate',
  declined: 'red', completed: 'slate', expired: 'slate' }
const inputCls = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm'

function Item({ a, onDone }) {
  const toast = useToast()
  const [panel, setPanel] = useState(null)
  const [text, setText] = useState('')
  const [slot, setSlot] = useState(null)
  const [busy, setBusy] = useState(false)
  const active = ['pending', 'proposed', 'approved'].includes(a.status) && new Date(a.start_at) > new Date()
  const fetchSlots = useCallback((date) => helpdeskAPI.slots(a.member_id, date, false), [a.member_id])

  const run = async (fn, ok) => {
    setBusy(true)
    try {
      await fn()
      toast.success(ok)
      setPanel(null)
      onDone()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className="py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-slate-900">{dayLabel(a.date)} · {t12(a.time)}</p>
          <p className="text-sm text-slate-700">
            {a.patient.name}{a.patient.phone && <span className="text-slate-400"> · {a.patient.phone}</span>}
          </p>
          <p className="text-xs text-slate-500">
            Dr. {a.doctor_name}{a.reason ? ` · ${a.reason}` : ''}
            {a.booked_by_role === 'helpdesk' && a.booked_by_name ? ` · booked by ${a.booked_by_name}` : ''}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {a.urgent && <Badge tone="red">Urgent</Badge>}
          <Badge tone={TONE[a.status] || 'slate'}>{a.status}</Badge>
        </div>
      </div>
      {active && !panel && a.member_id && (
        <div className="mt-3 flex gap-2">
          <Button variant="secondary" onClick={() => setPanel('move')}>Move</Button>
          <Button variant="secondary" onClick={() => setPanel('cancel')}>Cancel</Button>
        </div>
      )}
      {panel === 'cancel' && (
        <div className="mt-3 space-y-3 rounded-lg bg-slate-50 p-3">
          <input aria-label="Reason" maxLength={300} value={text} onChange={(e) => setText(e.target.value)}
            placeholder="Reason (optional)" className={inputCls} />
          <div className="flex gap-2">
            <Button variant="danger" loading={busy} onClick={() => run(() => helpdeskAPI.cancel(a.id, text), 'Appointment cancelled')}>
              Confirm cancellation</Button>
            <Button variant="secondary" onClick={() => setPanel(null)}>Back</Button>
          </div>
        </div>
      )}
      {panel === 'move' && (
        <div className="mt-3 space-y-3 rounded-lg bg-slate-50 p-3">
          <SlotPicker fetchSlots={fetchSlots} value={slot} onChange={setSlot} />
          <div className="flex gap-2">
            <Button loading={busy} disabled={!slot}
              onClick={() => run(() => helpdeskAPI.move(a.id, { date: slot.date, time: slot.time }), 'Appointment moved')}>
              Move here</Button>
            <Button variant="secondary" onClick={() => setPanel(null)}>Back</Button>
          </div>
        </div>
      )}
    </li>
  )
}

export default function Appointments() {
  const toast = useToast()
  const [day, setDay] = useState('')
  const [items, setItems] = useState(null)
  const [waiting, setWaiting] = useState(null)

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([helpdeskAPI.appointments(day), helpdeskAPI.waiting()])
      setItems(a.data)
      setWaiting(b.data)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setItems((x) => x ?? [])
      setWaiting((x) => x ?? [])
    }
  }, [day, toast])

  useEffect(() => {
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [load])

  const close = async (w, outcome) => {
    try {
      const { data } = await helpdeskAPI.closeWaiting(w.id, outcome)
      toast.success(data.next ? `Updated. Next in line: ${data.next}.` : 'Updated')
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Appointments</h1>
        <p className="text-sm text-slate-500">Appointments at this hospital. Book from the Patients page.</p>
      </div>

      <Card title="Waiting list"
        action={waiting && <span className="text-xs text-slate-400">{waiting.length} waiting</span>}>
        {waiting === null ? <p className="text-sm text-slate-400">Loading…</p>
          : waiting.length === 0 ? <p className="text-sm text-slate-400">Nobody is waiting.</p> : (
            <ul className="divide-y divide-slate-100">
              {waiting.map((w) => (
                <li key={w.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div>
                    <p className="text-sm font-medium text-slate-900">
                      {w.position}. {w.patient.name}
                      <span className="font-normal text-slate-400"> · {w.patient.phone || w.patient.email}</span>
                    </p>
                    <p className="text-xs text-slate-500">
                      {[w.doctor_name ? `Dr. ${w.doctor_name}` : 'Any doctor', `since ${w.since}`, w.note].filter(Boolean).join(' · ')}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Button variant="secondary" onClick={() => close(w, 'left')}>Patient left</Button>
                    <Button variant="secondary" onClick={() => close(w, 'removed')}>Remove</Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        <p className="mt-3 text-xs text-slate-400">
          Booking a waiting patient from the Patients page removes them from this list automatically.
        </p>
      </Card>

      <Card title="Appointments"
        action={
          <input type="date" aria-label="Show a day" value={day} onChange={(e) => setDay(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" />
        }>
        {items === null ? <p className="text-sm text-slate-400">Loading…</p>
          : items.length === 0 ? (
            <EmptyState icon={Calendar} title="No appointments" text={day ? 'Nothing on this day.' : 'Nothing from today onward.'} />
          ) : (
            <ul className="divide-y divide-slate-100">
              {items.map((a) => <Item key={a.id} a={a} onDone={load} />)}
            </ul>
          )}
        {day && <button onClick={() => setDay('')} className="mt-3 text-xs font-medium text-teal-700 hover:underline">Show everything from today</button>}
      </Card>
    </div>
  )
}