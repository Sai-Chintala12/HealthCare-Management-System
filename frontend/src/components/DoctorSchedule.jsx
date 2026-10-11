import { useCallback, useEffect, useState } from 'react'
import { Plus, X } from 'lucide-react'
import { appointmentAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import { t12, dayLabel } from './SlotPicker'
import { Button, Card, Field } from './ui'

const NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const TIMES = Array.from({ length: 48 }, (_, i) => `${String(Math.floor(i / 2)).padStart(2, '0')}:${i % 2 ? '30' : '00'}`)
const sel = 'rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm disabled:bg-slate-50 disabled:text-slate-300'
const todayIso = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)

export default function DoctorSchedule() {
  const toast = useToast()
  const [days, setDays] = useState(null)
  const [off, setOff] = useState([])
  const [saving, setSaving] = useState(false)
  const [offForm, setOffForm] = useState({ day: '', note: '' })

  const load = useCallback(async () => {
    try {
      const { data } = await appointmentAPI.schedule()
      setDays(data.days)
      setOff(data.time_off)
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const edit = (wd, patch) => setDays((list) => list.map((d) => (d.weekday === wd ? { ...d, ...patch } : d)))

  const save = async () => {
    setSaving(true)
    try {
      const { data } = await appointmentAPI.saveSchedule(days)
      toast.success(data.message)
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  const addOff = async (e) => {
    e.preventDefault()
    try {
      const { data } = await appointmentAPI.addTimeOff(offForm)
      toast.success(data.clashes ? `Day blocked. ${data.clashes} appointment(s) already booked that day need your attention.` : 'Day blocked')
      setOffForm({ day: '', note: '' })
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const removeOff = async (id) => {
    try {
      await appointmentAPI.removeTimeOff(id)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  if (!days) return <p className="text-sm text-slate-400">Loading…</p>

  return (
    <div className="space-y-6">
      <Card title="Weekly working hours">
        <p className="mb-4 text-sm text-slate-500">
          Patients can only request times inside these hours, in 30-minute slots. Switch a day off if you do not work it.
          Changes do not affect appointments that are already booked.
        </p>
        <ul className="divide-y divide-slate-100">
          {days.map((d) => (
            <li key={d.weekday} className="flex flex-wrap items-center gap-3 py-3">
              <label className="flex w-40 items-center gap-2 text-sm font-medium text-slate-800">
                <input type="checkbox" checked={d.enabled} onChange={(e) => edit(d.weekday, { enabled: e.target.checked })} />
                {NAMES[d.weekday]}
              </label>
              <select aria-label={`${NAMES[d.weekday]} start`} className={sel} disabled={!d.enabled} value={d.start}
                onChange={(e) => edit(d.weekday, { start: e.target.value })}>
                {TIMES.map((t) => <option key={t} value={t}>{t12(t)}</option>)}
              </select>
              <span className="text-sm text-slate-400">to</span>
              <select aria-label={`${NAMES[d.weekday]} end`} className={sel} disabled={!d.enabled} value={d.end}
                onChange={(e) => edit(d.weekday, { end: e.target.value })}>
                {TIMES.map((t) => <option key={t} value={t}>{t12(t)}</option>)}
              </select>
              {!d.enabled && <span className="text-sm text-slate-400">Day off</span>}
            </li>
          ))}
        </ul>
        <Button className="mt-4" onClick={save} loading={saving}>Save schedule</Button>
      </Card>

      <Card title="Days off">
        <form onSubmit={addOff} className="grid gap-3 sm:grid-cols-[1fr_2fr_auto] sm:items-end">
          <Field id="off-day" label="Date" type="date" min={todayIso()} value={offForm.day}
            onChange={(e) => setOffForm({ ...offForm, day: e.target.value })} required />
          <Field id="off-note" label="Note (optional)" maxLength={150} placeholder="e.g. Conference"
            value={offForm.note} onChange={(e) => setOffForm({ ...offForm, note: e.target.value })} />
          <Button type="submit"><Plus className="h-4 w-4" /> Block day</Button>
        </form>
        {off.length === 0 ? <p className="mt-4 text-sm text-slate-400">No days blocked.</p> : (
          <ul className="mt-4 divide-y divide-slate-100">
            {off.map((o) => (
              <li key={o.id} className="flex items-center justify-between py-2 text-sm">
                <span className="text-slate-800">{dayLabel(o.day)}{o.note && <span className="text-slate-400"> · {o.note}</span>}</span>
                <button aria-label="Remove day off" onClick={() => removeOff(o.id)}
                  className="rounded p-1.5 text-slate-400 hover:bg-slate-100 hover:text-red-600"><X className="h-4 w-4" /></button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}