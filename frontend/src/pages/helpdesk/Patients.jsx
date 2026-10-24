import { useCallback, useEffect, useState } from 'react'
import { CalendarPlus, Clock, Search, UserPlus } from 'lucide-react'
import { helpdeskAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import SlotPicker from '../../components/SlotPicker'
import { Avatar, Button, Card, EmptyState, Field, Select } from '../../components/ui'

const inputCls = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20'

function Panel({ mode, patient, doctors, onDone, onClose }) {
  const toast = useToast()
  const [mid, setMid] = useState('')
  const [urgent, setUrgent] = useState(false)
  const [slot, setSlot] = useState(null)
  const [reason, setReason] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [key, setKey] = useState(0)

  const options = doctors.map((m) => ({
    value: String(m.id), label: `Dr. ${m.name}${m.specialization ? ` · ${m.specialization}` : ''}` }))
  const fetchSlots = useCallback((date) => helpdeskAPI.slots(mid, date, urgent), [mid, urgent])
  const resetSlots = () => { setSlot(null); setKey((k) => k + 1) }

  const run = async (fn, ok) => {
    setBusy(true)
    try {
      const { data } = await fn()
      toast.success(data.invited
        ? `${ok} The patient also received an invitation to connect with the doctor.` : ok)
      onDone()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const submit = (e) => {
    e.preventDefault()
    if (mode === 'book') {
      if (!slot) return toast.error('Choose a time')
      run(() => helpdeskAPI.book({ patient_id: patient.patient_id, member_id: Number(mid), reason, urgent,
        date: slot.date, time: slot.time }), 'Appointment booked.')
    } else if (mode === 'refer') {
      run(() => helpdeskAPI.refer(patient.patient_id, Number(mid)), 'Suggestion sent.')
    } else {
      run(() => helpdeskAPI.addWaiting({ patient_id: patient.patient_id, member_id: mid ? Number(mid) : null, note }),
        'Added to the waiting list.')
    }
  }

  return (
    <form onSubmit={submit} className="mt-3 space-y-3 rounded-lg bg-slate-50 p-4">
      <Select id={`pm-${mode}`} label={mode === 'wait' ? 'Doctor (optional)' : 'Doctor'}
        placeholder={mode === 'wait' ? 'Any doctor' : 'Choose a doctor'} options={options} value={mid}
        onChange={(e) => { setMid(e.target.value); resetSlots() }} required={mode !== 'wait'} />
      {mode === 'book' && mid && (
        <>
          <label className="flex items-start gap-2 text-sm text-slate-700">
            <input type="checkbox" className="mt-1" checked={urgent}
              onChange={(e) => { setUrgent(e.target.checked); resetSlots() }} />
            <span>Urgent. Allows a time starting from the next half-hour.</span>
          </label>
          <SlotPicker key={key} fetchSlots={fetchSlots} value={slot} onChange={setSlot} />
          <input aria-label="Reason" maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)}
            placeholder="Reason for calling (short and general)" className={inputCls} />
          <p className="text-xs text-slate-400">
            The patient agreed by phone, so this is confirmed. If they have no connection with this doctor yet,
            they receive an invitation to confirm it.
          </p>
        </>
      )}
      {mode === 'wait' && (
        <input aria-label="Note" maxLength={200} value={note} onChange={(e) => setNote(e.target.value)}
          placeholder="One-line note (no medical details)" className={inputCls} />
      )}
      {mode === 'refer' && <p className="text-xs text-slate-400">The patient sees this doctor as a suggestion in the app.</p>}
      <div className="flex gap-2">
        <Button type="submit" loading={busy} disabled={mode === 'book' && !slot}>
          {mode === 'book' ? 'Book' : mode === 'refer' ? 'Send suggestion' : 'Add to waiting list'}
        </Button>
        <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
      </div>
    </form>
  )
}

function PatientRow({ p, doctors, open, setOpen, onDone }) {
  const mode = open?.id === p.patient_id ? open.mode : null
  const toggle = (m) => setOpen(mode === m ? null : { id: p.patient_id, mode: m })
  return (
    <li className="py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <Avatar name={p.name} />
          <div>
            <p className="text-sm font-medium text-slate-900">{p.name}</p>
            <p className="text-xs text-slate-500">{[p.phone, p.email].filter(Boolean).join(' · ') || 'No contact details'}</p>
            {p.next && <p className="mt-1 text-xs text-teal-700">Next: {p.next.when} with Dr. {p.next.doctor}</p>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => toggle('book')}><CalendarPlus className="h-4 w-4" /> Book</Button>
          <Button variant="secondary" onClick={() => toggle('refer')}><UserPlus className="h-4 w-4" /> Suggest a doctor</Button>
          <Button variant="secondary" onClick={() => toggle('wait')}><Clock className="h-4 w-4" /> Waiting list</Button>
        </div>
      </div>
      {mode && <Panel mode={mode} patient={p} doctors={doctors} onClose={() => setOpen(null)}
        onDone={() => { setOpen(null); onDone() }} />}
    </li>
  )
}

export default function Patients() {
  const toast = useToast()
  const [email, setEmail] = useState('')
  const [found, setFound] = useState(null)
  const [searching, setSearching] = useState(false)
  const [list, setList] = useState(null)
  const [doctors, setDoctors] = useState([])
  const [open, setOpen] = useState(null)

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([helpdeskAPI.patients(), helpdeskAPI.doctors()])
      setList(a.data)
      setDoctors(b.data.approved)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setList((l) => l ?? [])
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const search = async (e) => {
    e.preventDefault()
    setSearching(true)
    setFound(null)
    try {
      const { data } = await helpdeskAPI.lookup(email)
      setFound(data)
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setSearching(false)
    }
  }

  const done = () => { load(); setFound(null); setEmail('') }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Patients</h1>
        <p className="text-sm text-slate-500">
          You see contact details only. Health information is never shown to the help desk. Every lookup is recorded
          and the patient can see it in their privacy history.
        </p>
      </div>

      <Card title="Find a patient by email">
        <form onSubmit={search} className="flex flex-wrap items-end gap-3">
          <div className="min-w-[16rem] flex-1">
            <Field id="hp-email" label="Exact registered email" type="email" value={email}
              onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <Button type="submit" loading={searching}><Search className="h-4 w-4" /> Look up</Button>
        </form>
        {found && (
          <ul className="mt-2 divide-y divide-slate-100">
            <PatientRow p={found} doctors={doctors} open={open} setOpen={setOpen} onDone={done} />
          </ul>
        )}
      </Card>

      <Card title={`Patients at this hospital${list ? ` (${list.length})` : ''}`}>
        {list === null ? <p className="text-sm text-slate-400">Loading…</p>
          : list.length === 0 ? (
            <EmptyState icon={UserPlus} title="No patients yet" text="Patients appear here once they have an appointment or are on the waiting list." />
          ) : (
            <ul className="divide-y divide-slate-100">
              {list.map((p) => <PatientRow key={p.patient_id} p={p} doctors={doctors} open={open} setOpen={setOpen} onDone={load} />)}
            </ul>
          )}
      </Card>
    </div>
  )
}