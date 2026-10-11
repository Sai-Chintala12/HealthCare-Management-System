import { useCallback, useEffect, useState } from 'react'
import { CalendarPlus } from 'lucide-react'
import { appointmentAPI, patientAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import SlotPicker from '../../components/SlotPicker'
import AppointmentList from '../../components/AppointmentList'
import { Button, Card, Select, TextArea } from '../../components/ui'

const day = (iso) => new Date(iso + 'T00:00:00').toLocaleDateString([], { month: 'short', day: 'numeric' })

export default function Appointments() {
  const toast = useToast()
  const [items, setItems] = useState(null)
  const [doctors, setDoctors] = useState([])
  const [followups, setFollowups] = useState([])
  const [form, setForm] = useState({ doctor_id: '', episode_id: '', reason: '' })
  const [slot, setSlot] = useState(null)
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

  const fetchSlots = useCallback((date) => appointmentAPI.slots(form.doctor_id, date), [form.doctor_id])
  const myFollowups = followups.filter((f) => String(f.doctor_id) === form.doctor_id)

  const chooseDoctor = (e) => {
    setForm({ ...form, doctor_id: e.target.value, episode_id: '' })
    setSlot(null)
    setPickerKey((k) => k + 1)
  }

  const submit = async (e) => {
    e.preventDefault()
    if (!slot) return toast.error('Choose a time')
    setSaving(true)
    try {
      await appointmentAPI.book({
        doctor_id: Number(form.doctor_id), episode_id: form.episode_id ? Number(form.episode_id) : null,
        reason: form.reason, date: slot.date, time: slot.time,
      })
      toast.success('Request sent. The doctor will confirm.')
      setForm({ doctor_id: '', episode_id: '', reason: '' })
      setSlot(null)
      setPickerKey((k) => k + 1)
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
      toast.success(kind === 'accept' ? 'Appointment confirmed' : 'Updated')
      load()
      return true
    } catch (e) {
      toast.error(getErrorMessage(e))
      return false
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Appointments</h1>
        <p className="text-sm text-slate-500">Pick a date and one of the doctor's open times. The doctor confirms your request.</p>
      </div>

      <Card title="Request an appointment">
        {doctors.length === 0 && items !== null ? (
          <p className="text-sm text-slate-500">You can book doctors on your care team. Add a doctor on the Doctors page first.</p>
        ) : (
          <form onSubmit={submit} className="space-y-4">
            <Select id="ap-doc" label="Doctor" placeholder="Choose a doctor" options={doctors}
              value={form.doctor_id} onChange={chooseDoctor} required />
            {myFollowups.length > 0 && (
              <Select id="ap-ep" label="Follow-up for (optional)" placeholder="Not a follow-up"
                options={myFollowups.map((f) => ({
                  value: String(f.episode_id),
                  label: `${f.title}${f.follow_up_date ? ` (follow-up suggested ${day(f.follow_up_date)})` : ''}`,
                }))}
                value={form.episode_id} onChange={(e) => setForm({ ...form, episode_id: e.target.value })} />
            )}
            {form.doctor_id && <SlotPicker key={pickerKey} fetchSlots={fetchSlots} value={slot} onChange={setSlot} />}
            <TextArea id="ap-reason" label="Reason for the visit" maxLength={300} value={form.reason}
              onChange={(e) => setForm({ ...form, reason: e.target.value })} required />
            <p className="text-xs text-slate-400">
              Keep it short and general. Do not include detailed medical information. The doctor can see it, and so can the clinic's help desk.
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