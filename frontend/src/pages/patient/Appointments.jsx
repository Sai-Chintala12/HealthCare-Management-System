import { useCallback, useEffect, useState } from 'react'
import { CalendarPlus } from 'lucide-react'
import { appointmentAPI, patientAPI, locationAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import SlotPicker from '../../components/SlotPicker'
import AppointmentList from '../../components/AppointmentList'
import { Badge, Button, Card, Select, TextArea } from '../../components/ui'

const day = (iso) => new Date(iso + 'T00:00:00').toLocaleDateString([], { month: 'short', day: 'numeric' })
const DONE = {
  accept: 'Appointment confirmed', refuse: 'Declined', cancel: 'Appointment cancelled',
  acknowledge: 'Thank you. The appointment is acknowledged.',
  reschedule: 'Sent. The doctor will propose a new time.',
}
const blank = { doctor_id: '', hospital_id: '', episode_id: '', reason: '' }

export default function Appointments() {
  const toast = useToast()
  const [items, setItems] = useState(null)
  const [doctors, setDoctors] = useState([])
  const [followups, setFollowups] = useState([])
  const [locations, setLocations] = useState([])
  const [form, setForm] = useState(blank)
  const [slot, setSlot] = useState(null)
  const [info, setInfo] = useState(null)
  const [alternatives, setAlternatives] = useState([])
  const [pickerKey, setPickerKey] = useState(0)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      const [a, b, c] = await Promise.all([appointmentAPI.list(), patientAPI.getMyDoctors(), appointmentAPI.followups()])
      setItems(a.data)
      setDoctors(b.data.map((m) => ({ value: String(m.doctor.doctor_id), label: `Dr. ${m.doctor.full_name}` })))
      setFollowups(c.data)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setItems((x) => x ?? [])
    }
  }, [toast])

  useEffect(() => {
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [load])

  const fetchSlots = useCallback((date) => appointmentAPI.slots(form.doctor_id, date, form.hospital_id),
    [form.doctor_id, form.hospital_id])
  const myFollowups = followups.filter((f) => String(f.doctor_id) === form.doctor_id)
  const needsLocation = locations.length > 0
  const showPicker = form.doctor_id && (!needsLocation || form.hospital_id)

  const resetPicker = () => { setSlot(null); setInfo(null); setAlternatives([]); setPickerKey((k) => k + 1) }

  const chooseDoctor = (e) => {
    const id = e.target.value
    setForm({ ...form, doctor_id: id, hospital_id: '', episode_id: '' })
    setLocations([])
    resetPicker()
    if (!id) return
    locationAPI.doctorLocations(id).then((r) => {
      setLocations(r.data)
      if (r.data.length === 1) setForm((f) => ({ ...f, hospital_id: String(r.data[0].hospital_id) }))
    }).catch(() => {})
  }

  const chooseHospital = (e) => {
    setForm({ ...form, hospital_id: e.target.value })
    resetPicker()
  }

  // When the chosen day has no free time, suggest other doctors of the same specialty at that hospital
  useEffect(() => {
    const full = info && info.hospital_id && info.slots.length > 0 && info.slots.every((s) => !s.available)
    if (!full || !form.doctor_id) { setAlternatives([]); return }
    let alive = true
    locationAPI.alternatives(form.doctor_id, info.hospital_id)
      .then((r) => alive && setAlternatives(r.data)).catch(() => {})
    return () => { alive = false }
  }, [info, form.doctor_id])

  const submit = async (e) => {
    e.preventDefault()
    if (!slot) return toast.error('Choose a time')
    setSaving(true)
    try {
      await appointmentAPI.book({
        doctor_id: Number(form.doctor_id), reason: form.reason, date: slot.date, time: slot.time,
        hospital_id: form.hospital_id ? Number(form.hospital_id) : undefined,
        episode_id: form.episode_id ? Number(form.episode_id) : null,
      })
      toast.success('Request sent. The doctor will confirm.')
      setForm(blank)
      setLocations([])
      resetPicker()
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
      load()
    } finally {
      setSaving(false)
    }
  }

  const act = async (kind, a, p = {}) => {
    try {
      if (kind === 'accept') await appointmentAPI.respond(a.id, 'accept')
      else if (kind === 'refuse') await appointmentAPI.respond(a.id, 'decline')
      else if (kind === 'cancel') await appointmentAPI.cancel(a.id, p.reason)
      else if (kind === 'acknowledge') await appointmentAPI.acknowledge(a.id)
      else if (kind === 'reschedule') await appointmentAPI.reschedule(a.id, p.note)
      toast.success(DONE[kind])
      load()
      return true
    } catch (e) {
      toast.error(getErrorMessage(e))
      load()
      return false
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Appointments</h1>
        <p className="text-sm text-slate-500">Pick a date and one of the doctor's open times. The doctor confirms your request.</p>
      </div>

      <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
        This app is not an emergency service. In a real emergency call 911 or go to the nearest emergency room.
        For an urgent visit, phone the hospital's help desk.
      </div>

      <Card title="Request an appointment">
        {doctors.length === 0 && items !== null ? (
          <p className="text-sm text-slate-500">
            You can book doctors on your care team. Add a doctor on the Doctors page first (you can browse by hospital there).
          </p>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            <Select id="ap-doc" label="Doctor" placeholder="Choose a doctor" options={doctors}
              value={form.doctor_id} onChange={chooseDoctor} required />
            {needsLocation && (
              <Select id="ap-loc" label="Location" placeholder="Choose a location"
                options={locations.map((l) => ({ value: String(l.hospital_id), label: l.name }))}
                value={form.hospital_id} onChange={chooseHospital} required />
            )}
            {myFollowups.length > 0 && (
              <Select id="ap-ep" label="Follow-up for (optional)" placeholder="Not a follow-up"
                options={myFollowups.map((f) => ({
                  value: String(f.episode_id),
                  label: `${f.title}${f.follow_up_date ? ` (follow-up suggested ${day(f.follow_up_date)})` : ''}`,
                }))}
                value={form.episode_id} onChange={(e) => setForm({ ...form, episode_id: e.target.value })} />
            )}
            {showPicker && <SlotPicker key={pickerKey} fetchSlots={fetchSlots} value={slot} onChange={setSlot} onInfo={setInfo} />}
            {alternatives.length > 0 && (
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="mb-2 text-sm font-medium text-slate-700">
                  No free times on this day. Other {alternatives[0].specialization || 'doctors'} at {info?.hospital_name}:
                </p>
                <ul className="space-y-1 text-sm text-slate-600">
                  {alternatives.map((d) => (
                    <li key={d.doctor_id} className="flex items-center gap-2">
                      Dr. {d.full_name}
                      {d.relationship_status === 'accepted' ? <Badge tone="green">On your care team</Badge>
                        : <span className="text-xs text-slate-400">Connect from Doctors, Browse by hospital</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <TextArea id="ap-reason" label="Reason for the visit" maxLength={300} value={form.reason}
              onChange={(e) => setForm({ ...form, reason: e.target.value })} required />
            <p className="text-xs text-slate-400">
              Keep it short and general. Do not include detailed medical information. The doctor can see it, and so can the hospital's help desk.
            </p>
            <Button type="submit" loading={saving} disabled={!slot}><CalendarPlus className="h-4 w-4" /> Send request</Button>
          </form>
        )}
      </Card>

      {items === null ? <p className="text-sm text-slate-400">Loading…</p>
        : <AppointmentList items={items} role="patient" onAction={act} />}
    </div>
  )
}