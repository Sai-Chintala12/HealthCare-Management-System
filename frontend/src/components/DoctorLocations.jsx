import { useCallback, useEffect, useState } from 'react'
import { MapPin, Plus, X } from 'lucide-react'
import { locationAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import ConfirmDialog from './ConfirmDialog'
import { t12 } from './SlotPicker'
import { Button, Card, Field } from './ui'

const NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const TIMES = Array.from({ length: 48 }, (_, i) => `${String(Math.floor(i / 2)).padStart(2, '0')}:${i % 2 ? '30' : '00'}`)
const sel = 'rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm'
const todayIso = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const blankCancel = { date: '', hospital_id: '', reason: '', emergency: false }

export default function DoctorLocations() {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [blocks, setBlocks] = useState([])
  const [started, setStarted] = useState(false)
  const [saving, setSaving] = useState(false)
  const [cancel, setCancel] = useState(blankCancel)
  const [pending, setPending] = useState(false)
  const [busy, setBusy] = useState(false)
  const [offAsk, setOffAsk] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await locationAPI.blocks()
      setData(data)
      setBlocks(data.blocks)
      setStarted(false)
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  if (!data) return null
  const editing = data.multi_location || started
  const hospitals = data.hospitals
  const zoneOf = (id) => hospitals.find((h) => h.id === id)?.timezone
  const patch = (i, p) => setBlocks((list) => list.map((b, j) => (j === i ? { ...b, ...p } : b)))

  const addBlock = () => setBlocks((list) => [...list,
    { weekday: 0, hospital_id: hospitals[0]?.id ?? null, start: '09:00', end: '13:00' }])

  const save = async () => {
    if (blocks.some((b) => !b.hospital_id)) return toast.error('Choose a location for every block')
    setSaving(true)
    try {
      const { data: res } = await locationAPI.saveBlocks(
        blocks.map((b) => ({ ...b, weekday: Number(b.weekday), hospital_id: Number(b.hospital_id) })))
      toast.success(res.message)
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  const turnOff = async () => {
    setBusy(true)
    try {
      const { data: res } = await locationAPI.turnOff()
      toast.success(res.message)
      setOffAsk(false)
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const cancelOptions = [...hospitals.map((h) => ({ value: String(h.id), label: h.name })),
    ...(!data.multi_location && hospitals.length !== 1 ? [{ value: '', label: 'No fixed location' }] : [])]

  const doCancel = async () => {
    setBusy(true)
    try {
      const { data: res } = await locationAPI.cancelBlock({
        date: cancel.date, hospital_id: cancel.hospital_id ? Number(cancel.hospital_id) : null,
        reason: cancel.reason, emergency: cancel.emergency })
      toast.success(res.message)
      setPending(false)
      setCancel(blankCancel)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setPending(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Card title="Locations">
        {hospitals.length === 0 ? (
          <p className="text-sm text-slate-500">Join a hospital, or create your clinic, on the Hospitals page first.</p>
        ) : !editing ? (
          <div className="space-y-3">
            <p className="text-sm text-slate-600">
              {hospitals.length === 1
                ? `You work at ${hospitals[0].name}. Your weekly hours below apply there.`
                : 'You belong to several hospitals. Your weekly hours below apply without a fixed location.'}
            </p>
            <p className="text-sm text-slate-500">
              If you work at different places on different days, or at two places in one day, set it up per location.
              Each block is a day, a time range and a location. Different locations on the same day need a 1-hour gap,
              and you can work at up to {data.max_locations} locations.
            </p>
            <Button variant="secondary" onClick={() => setStarted(true)}>
              <MapPin className="h-4 w-4" /> I work at more than one location
            </Button>
          </div>
        ) : (
          <div className="space-y-4">
            <p className="text-sm text-slate-500">
              Times are in each hospital's own time zone. Patients only see the slots of the hospital they are looking at.
              Saving does not change appointments that are already booked.
            </p>
            <ul className="space-y-2">
              {blocks.map((b, i) => (
                <li key={i} className="flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 p-2">
                  <select aria-label="Day" className={sel} value={b.weekday} onChange={(e) => patch(i, { weekday: Number(e.target.value) })}>
                    {NAMES.map((n, wd) => <option key={n} value={wd}>{n}</option>)}
                  </select>
                  <select aria-label="Location" className={sel} value={b.hospital_id ?? ''}
                    onChange={(e) => patch(i, { hospital_id: e.target.value ? Number(e.target.value) : null })}>
                    <option value="">Choose a location</option>
                    {hospitals.map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
                  </select>
                  <select aria-label="Start" className={sel} value={b.start} onChange={(e) => patch(i, { start: e.target.value })}>
                    {TIMES.map((t) => <option key={t} value={t}>{t12(t)}</option>)}
                  </select>
                  <span className="text-sm text-slate-400">to</span>
                  <select aria-label="End" className={sel} value={b.end} onChange={(e) => patch(i, { end: e.target.value })}>
                    {TIMES.map((t) => <option key={t} value={t}>{t12(t)}</option>)}
                  </select>
                  {zoneOf(b.hospital_id) && <span className="text-xs text-slate-400">{zoneOf(b.hospital_id).replace('_', ' ')}</span>}
                  <button aria-label="Remove block" onClick={() => setBlocks((list) => list.filter((_, j) => j !== i))}
                    className="ml-auto rounded p-1.5 text-slate-400 hover:bg-slate-200 hover:text-red-600"><X className="h-4 w-4" /></button>
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={addBlock}><Plus className="h-4 w-4" /> Add a block</Button>
              <Button onClick={save} loading={saving} disabled={blocks.length === 0}>Save locations</Button>
              {data.multi_location
                ? <Button variant="secondary" onClick={() => setOffAsk(true)}>Back to simple weekly hours</Button>
                : <Button variant="secondary" onClick={load}>Cancel</Button>}
            </div>
          </div>
        )}
      </Card>

      {hospitals.length > 0 && (
        <Card title="Cancel a session">
          <form onSubmit={(e) => { e.preventDefault(); setPending(true) }} className="space-y-3">
            <p className="text-sm text-slate-500">
              Cancels your working session at a location on one date, and every appointment in it. Patients and the help desk
              see it straight away. Normally do it at least 2 hours before the session starts.
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field id="cs-date" label="Date" type="date" min={todayIso()} value={cancel.date}
                onChange={(e) => setCancel({ ...cancel, date: e.target.value })} required />
              <div>
                <label htmlFor="cs-loc" className="mb-1.5 block text-sm font-medium text-slate-700">Location</label>
                <select id="cs-loc" className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm"
                  value={cancel.hospital_id || (cancelOptions.length === 1 ? cancelOptions[0].value : '')}
                  onChange={(e) => setCancel({ ...cancel, hospital_id: e.target.value })}>
                  {cancelOptions.length > 1 && <option value="" disabled={!cancelOptions.some((o) => o.value === '')}>Choose</option>}
                  {cancelOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </div>
            </div>
            <Field id="cs-reason" label="Reason (optional)" maxLength={300} value={cancel.reason}
              onChange={(e) => setCancel({ ...cancel, reason: e.target.value })} />
            <label className="flex items-start gap-2 text-sm text-slate-700">
              <input type="checkbox" className="mt-1" checked={cancel.emergency}
                onChange={(e) => setCancel({ ...cancel, emergency: e.target.checked })} />
              <span>Emergency, unable to attend
                <span className="block text-xs text-slate-400">
                  Allowed at any time. It is recorded as an emergency, not a late cancellation.
                </span></span>
            </label>
            <Button type="submit" variant="danger">Cancel this session</Button>
          </form>
        </Card>
      )}

      <ConfirmDialog open={pending} title="Cancel this session?"
        message="Every appointment in that session will be cancelled and the patients will see it. This cannot be undone."
        confirmText="Cancel session" loading={busy} onConfirm={doCancel} onCancel={() => setPending(false)} />
      <ConfirmDialog open={offAsk} title="Go back to simple weekly hours?"
        message="Your location blocks are removed and your weekly hours apply again. Appointments already booked are not changed."
        confirmText="Go back" loading={busy} onConfirm={turnOff} onCancel={() => setOffAsk(false)} />
    </>
  )
}