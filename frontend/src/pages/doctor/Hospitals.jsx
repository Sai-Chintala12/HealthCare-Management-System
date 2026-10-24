import { useCallback, useEffect, useState } from 'react'
import { Building2, Plus } from 'lucide-react'
import { hospitalAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import ConfirmDialog from '../../components/ConfirmDialog'
import { Badge, Button, Card, EmptyState, Field, Select, Switch } from '../../components/ui'

const TONE = {
  pending: ['amber', 'Waiting for approval'], approved: ['green', 'Approved'], declined: ['red', 'Declined'],
}
const ZONES = [
  'America/New_York', 'America/Chicago', 'America/Denver', 'America/Phoenix',
  'America/Los_Angeles', 'America/Anchorage', 'Pacific/Honolulu',
].map((z) => ({ value: z, label: z.replace('_', ' ') }))

export default function Hospitals() {
  const toast = useToast()
  const [items, setItems] = useState(null)
  const [share, setShare] = useState(null)
  const [code, setCode] = useState('')
  const [clinic, setClinic] = useState({ name: '', address: '', city: '', state: '', phone: '', timezone: 'America/New_York' })
  const [busy, setBusy] = useState(false)
  const [leaving, setLeaving] = useState(null)

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([hospitalAPI.mine(), hospitalAPI.settings()])
      setItems(a.data)
      setShare(b.data.share_location)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setItems((x) => x ?? [])
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const run = async (fn, okMessage, after) => {
    setBusy(true)
    try {
      const { data } = await fn()
      toast.success(okMessage || data.message)
      after?.()
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const toggleShare = async (value) => {
    setShare(value)
    try {
      await hospitalAPI.saveSettings(value)
    } catch (e) {
      toast.error(getErrorMessage(e))
      load()
    }
  }

  const toggleListed = async (m, value) => {
    setItems((list) => list.map((x) => (x.id === m.id ? { ...x, listed: value } : x)))
    try {
      await hospitalAPI.setListing(m.id, value)
    } catch (e) {
      toast.error(getErrorMessage(e))
      load()
    }
  }

  const hasClinic = (items || []).some((m) => m.hospital.is_clinic)

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Hospitals and clinics</h1>
        <p className="text-sm text-slate-500">
          Join the hospitals where you work. Once a hospital approves you, its help desk can see your name, specialty,
          experience, phone and email so they can help patients book with you. They cannot see any patient health data through you.
        </p>
      </div>

      <Card title="My locations">
        {items === null ? <p className="text-sm text-slate-400">Loading…</p>
          : items.length === 0 ? (
            <EmptyState icon={Building2} title="No hospital yet" text="Join with a hospital code, or create your own clinic below." />
          ) : (
            <ul className="divide-y divide-slate-100">
              {items.map((m) => (
                <li key={m.id} className="py-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-medium text-slate-900">
                        {m.hospital.name} {m.hospital.is_clinic && <Badge tone="slate">My clinic</Badge>}
                      </p>
                      <p className="text-xs text-slate-500">
                        {[m.hospital.address, m.hospital.phone, m.hospital.timezone].filter(Boolean).join(' · ')}
                      </p>
                      {m.hospital.code && (
                        <p className="mt-1 text-xs text-slate-600">
                          Clinic code for doctors who join you: <span className="font-mono font-semibold">{m.hospital.code}</span>
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-3">
                      <Badge tone={TONE[m.status][0]}>{TONE[m.status][1]}</Badge>
                      {!m.hospital.is_clinic && <Button variant="secondary" onClick={() => setLeaving(m)}>Leave</Button>}
                    </div>
                  </div>
                  {m.status === 'approved' && (
                    <div className="mt-3 flex items-center justify-between gap-4 rounded-lg bg-slate-50 px-4 py-2.5">
                      <div>
                        <p className="text-sm text-slate-800">Show me to patients at this location</p>
                        {!m.hospital.patient_visible && (
                          <p className="text-xs text-amber-700">This hospital is currently hidden from patients.</p>
                        )}
                      </div>
                      <Switch checked={m.listed} label={`Show me to patients at ${m.hospital.name}`}
                        onChange={(v) => toggleListed(m, v)} />
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
      </Card>

      <Card title="Urgent cases">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-slate-800">
              Let my other hospitals' help desks see where I am for urgent cases
            </p>
            <p className="text-xs text-slate-500">
              They see only the name of the place where you are working right now and whether you are free.
              They never see your schedule or any other hospital's appointments. Every lookup is recorded.
            </p>
          </div>
          {share !== null && <Switch checked={share} label="Share my current location" onChange={toggleShare} />}
        </div>
      </Card>

      <Card title="Join a hospital">
        <form onSubmit={(e) => { e.preventDefault(); run(() => hospitalAPI.join(code), null, () => setCode('')) }}
          className="flex flex-wrap items-end gap-3">
          <div className="min-w-[14rem] flex-1">
            <Field id="h-code" label="Hospital code" placeholder="e.g. K7M2-9QXD" maxLength={12}
              value={code} onChange={(e) => setCode(e.target.value)} required />
          </div>
          <Button type="submit" loading={busy}>Request to join</Button>
        </form>
        <p className="mt-2 text-xs text-slate-400">Ask the hospital's help desk for its code. They confirm that you work there.</p>
      </Card>

      {!hasClinic && (
        <Card title="I have my own clinic">
          <form onSubmit={(e) => { e.preventDefault(); run(() => hospitalAPI.createClinic(clinic), 'Clinic created',
            () => setClinic({ name: '', address: '', phone: '', timezone: 'America/New_York' })) }} className="space-y-3">
            <Field id="c-name" label="Clinic name" maxLength={150} value={clinic.name}
              onChange={(e) => setClinic({ ...clinic, name: e.target.value })} required />
            <div className="grid gap-3 sm:grid-cols-2">
              <Field id="c-addr" label="Address" maxLength={255} value={clinic.address}
                onChange={(e) => setClinic({ ...clinic, address: e.target.value })} />
              <Field id="c-phone" label="Phone" maxLength={30} value={clinic.phone}
                onChange={(e) => setClinic({ ...clinic, phone: e.target.value })} />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field id="c-city" label="City" maxLength={80} value={clinic.city}
                onChange={(e) => setClinic({ ...clinic, city: e.target.value })} />
              <Field id="c-state" label="State" maxLength={40} value={clinic.state}
                onChange={(e) => setClinic({ ...clinic, state: e.target.value })} />
            </div>            
            <Select id="c-zone" label="Time zone" options={ZONES} placeholder="Choose"
              value={clinic.timezone} onChange={(e) => setClinic({ ...clinic, timezone: e.target.value })} required />
            <Button type="submit" loading={busy}><Plus className="h-4 w-4" /> Create clinic</Button>
          </form>
        </Card>
      )}

      <ConfirmDialog open={!!leaving} title="Leave this hospital?"
        message={leaving ? `${leaving.hospital.name}'s help desk will no longer see your details. You can ask to join again later.` : ''}
        confirmText="Leave" loading={busy}
        onConfirm={() => run(() => hospitalAPI.leave(leaving.id), 'Removed', () => setLeaving(null))}
        onCancel={() => setLeaving(null)} />
    </div>
  )
}