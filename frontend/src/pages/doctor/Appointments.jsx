import { useCallback, useEffect, useState } from 'react'
import { CalendarPlus } from 'lucide-react'
import { appointmentAPI, doctorAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import SlotPicker from '../../components/SlotPicker'
import AppointmentList from '../../components/AppointmentList'
import DoctorSchedule from '../../components/DoctorSchedule'
import { Button, Card, Field, Select } from '../../components/ui'

const fetchMySlots = (date) => appointmentAPI.doctorSlots(date)
const TABS = [{ key: 'list', label: 'Appointments' }, { key: 'schedule', label: 'My schedule' }]
const DONE = { approve: 'Approved', decline: 'Declined', propose: 'New time sent to the patient',
  cancel: 'Appointment cancelled', complete: 'Marked completed' }

export default function Appointments() {
  const toast = useToast()
  const [tab, setTab] = useState('list')
  const [items, setItems] = useState(null)
  const [patients, setPatients] = useState([])
  const [form, setForm] = useState({ patient_id: '', reason: '' })
  const [slot, setSlot] = useState(null)
  const [pickerKey, setPickerKey] = useState(0)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([appointmentAPI.doctorList(), doctorAPI.getPatients()])
      setItems(a.data)
      setPatients(b.data.map((p) => ({ value: String(p.patient_id), label: p.full_name })))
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

  const act = async (kind, a, p = {}) => {
    try {
      if (kind === 'approve') await appointmentAPI.approve(a.id)
      else if (kind === 'decline') await appointmentAPI.decline(a.id, p.note)
      else if (kind === 'propose') await appointmentAPI.propose(a.id, p)
      else if (kind === 'cancel') await appointmentAPI.cancel(a.id, p.reason)
      else if (kind === 'complete') await appointmentAPI.complete(a.id)
      toast.success(DONE[kind])
      load()
      return true
    } catch (e) {
      toast.error(getErrorMessage(e))
      load()
      return false
    }
  }

  const book = async (e) => {
    e.preventDefault()
    if (!slot) return toast.error('Choose a time')
    setSaving(true)
    try {
      await appointmentAPI.doctorBook({ patient_id: Number(form.patient_id), reason: form.reason, ...slot })
      toast.success('Appointment booked')
      setForm({ patient_id: '', reason: '' })
      setSlot(null)
      setPickerKey((k) => k + 1)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Appointments</h1>
        <p className="text-sm text-slate-500">Answer requests, book patients, and set the hours patients can book.</p>
      </div>

      <div className="flex gap-1 rounded-lg bg-slate-100 p-1 sm:w-fit">
        {TABS.map((t) => (
          <button key={t.key} onClick={() => setTab(t.key)}
            className={`rounded-md px-4 py-1.5 text-sm font-medium transition ${
              tab === t.key ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}>
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'schedule' ? <DoctorSchedule /> : (
        <>
          <Card title="Book for a patient">
            <form onSubmit={book} className="space-y-4">
              <Select id="db-pat" label="Patient" placeholder="Choose a patient" options={patients}
                value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })} required />
              <SlotPicker key={pickerKey} fetchSlots={fetchMySlots} value={slot} onChange={setSlot} />
              <Field id="db-reason" label="Reason (optional)" maxLength={300} value={form.reason}
                onChange={(e) => setForm({ ...form, reason: e.target.value })} />
              <Button type="submit" loading={saving} disabled={!slot}><CalendarPlus className="h-4 w-4" /> Book (confirmed)</Button>
            </form>
          </Card>
          {items === null ? <p className="text-sm text-slate-400">Loading…</p>
            : <AppointmentList items={items} role="doctor" onAction={act} fetchSlots={fetchMySlots} />}
        </>
      )}
    </div>
  )
}