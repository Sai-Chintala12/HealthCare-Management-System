import { useCallback, useEffect, useState } from 'react'
import { Check, MapPin, Stethoscope, X } from 'lucide-react'
import { helpdeskAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import ConfirmDialog from '../../components/ConfirmDialog'
import { Avatar, Badge, Button, Card, EmptyState, Switch } from '../../components/ui'
import HospitalDetailsForm from '../../components/HospitalDetailsForm'

const STATE_TEXT = {
  here: 'At your hospital',
  working: 'Working today. No fixed location is set for this doctor.',
  elsewhere: 'Working at another location',
  hidden: 'Not at your hospital. The doctor has not shared where.',
  off_shift: 'Not on shift right now',
}
const ACTION_TEXT = {
  approve: ['Approve this doctor?', 'They will join your hospital and you will see their details.', 'Approve'],
  decline: ['Decline this request?', 'The doctor will see that the request was declined.', 'Decline'],
  remove: ['Remove this doctor?', 'They will no longer be part of your hospital. Their other locations are not affected.', 'Remove'],
}

function Detail({ label, value }) {
  return (
    <div>
      <dt className="text-xs text-slate-400">{label}</dt>
      <dd className="text-sm text-slate-700">{value || 'Not given'}</dd>
    </div>
  )
}

export default function Doctors() {
  const toast = useToast()
  const [me, setMe] = useState(null)
  const [list, setList] = useState(null)
  const [where, setWhere] = useState({})
  const [looking, setLooking] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([helpdeskAPI.me(), helpdeskAPI.doctors()])
      setMe(a.data)
      setList(b.data)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setList((l) => l ?? { pending: [], approved: [] })
    }
  }, [toast])

  useEffect(() => {
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [load])

  const answer = async () => {
    setSaving(true)
    try {
      await helpdeskAPI.respond(confirm.m.id, confirm.action)
      toast.success('Done')
      setConfirm(null)
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  const lookup = async (m) => {
    setLooking(m.id)
    try {
      const { data } = await helpdeskAPI.where(m.id)
      setWhere((w) => ({ ...w, [m.id]: data }))
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setLooking(null)
    }
  }

  const toggleVisible = async (value) => {
    try {
      await helpdeskAPI.setVisible(value)
      toast.success(value ? 'Patients can now see this hospital' : 'This hospital is hidden from patients')
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }

  if (!me || !list) return <p className="text-sm text-slate-400">Loading…</p>
  const h = me.hospital

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{h.name}</h1>
        <p className="text-sm text-slate-500">
          Help desk{me.is_admin ? ' admin' : ''} · {me.name} · time zone {h.timezone}
        </p>
      </div>

      <Card title="Hospital">
        <div className="grid gap-4 sm:grid-cols-3">
          <Detail label="Join code (give it to doctors who work here)" value={h.code} />
          <Detail label="Address" value={h.address} />
          <Detail label="Phone" value={h.phone} />
        </div>
                {me.is_admin && <HospitalDetailsForm key={`${h.address}${h.city}${h.state}${h.phone}`} hospital={h} onSaved={load} />}
        {me.is_admin && (
          <div className="mt-4 flex items-center justify-between gap-4 rounded-lg bg-slate-50 px-4 py-3">
            <div>
              <p className="text-sm font-medium text-slate-800">Patients can find this hospital</p>
              <p className="text-xs text-slate-500">When off, patients cannot browse this hospital or book here.</p>
            </div>
            <Switch checked={h.patient_visible} label="Patients can find this hospital" onChange={toggleVisible} />
          </div>
        )}
      </Card>

      <Card title={`Waiting for approval (${list.pending.length})`}>
        {list.pending.length === 0 ? (
          <p className="text-sm text-slate-400">No doctors are waiting.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {list.pending.map((m) => (
              <li key={m.id} className="flex flex-wrap items-start justify-between gap-3 py-4">
                <div className="flex items-start gap-3">
                  <Avatar name={m.name} />
                  <div>
                    <p className="text-sm font-medium text-slate-900">Dr. {m.name}</p>
                    <p className="text-xs text-slate-500">
                      {[m.specialization, m.years_of_experience != null && `${m.years_of_experience} yrs`].filter(Boolean).join(' · ') || 'No details given'}
                    </p>
                    <p className="text-xs text-slate-500">{[m.email, m.phone].filter(Boolean).join(' · ')}</p>
                    {me.is_admin && <p className="mt-1 text-xs text-slate-600">License number: {m.license_number || 'Not given'}</p>}
                  </div>
                </div>
                {me.is_admin ? (
                  <div className="flex gap-2">
                    <Button onClick={() => setConfirm({ m, action: 'approve' })}><Check className="h-4 w-4" /> Approve</Button>
                    <Button variant="secondary" onClick={() => setConfirm({ m, action: 'decline' })}><X className="h-4 w-4" /> Decline</Button>
                  </div>
                ) : <Badge tone="amber">The admin decides</Badge>}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title={`Doctors at this hospital (${list.approved.length})`}>
        {list.approved.length === 0 ? (
          <EmptyState icon={Stethoscope} title="No approved doctors yet" text="Approved doctors appear here." />
        ) : (
          <ul className="divide-y divide-slate-100">
            {list.approved.map((m) => {
              const w = where[m.id]
              return (
                <li key={m.id} className="py-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <Avatar name={m.name} />
                      <div>
                        <p className="text-sm font-medium text-slate-900">
                          Dr. {m.name} {!m.listed && <Badge tone="slate">Not shown to patients</Badge>}
                        </p>
                        <p className="text-xs text-slate-500">{m.specialization || 'General practice'}</p>
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <Button variant="secondary" loading={looking === m.id} onClick={() => lookup(m)}>
                        <MapPin className="h-4 w-4" /> Where is the doctor now?
                      </Button>
                      {me.is_admin && (
                        <Button variant="secondary" onClick={() => setConfirm({ m, action: 'remove' })}>Remove</Button>
                      )}
                    </div>
                  </div>
                  <dl className="mt-3 grid gap-3 sm:grid-cols-4">
                    <Detail label="Experience" value={m.years_of_experience != null ? `${m.years_of_experience} years` : null} />
                    <Detail label="Qualifications" value={m.qualifications} />
                    <Detail label="Phone" value={m.phone} />
                    <Detail label="Email" value={m.email} />
                  </dl>
                  {w && (
                    <div className="mt-3 rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-700">
                      <p className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{STATE_TEXT[w.state]}</span>
                        {w.location && w.state === 'elsewhere' && <Badge tone="slate">{w.location}</Badge>}
                        {w.free != null && <Badge tone={w.free ? 'green' : 'amber'}>{w.free ? 'Free right now' : 'With a patient'}</Badge>}
                      </p>
                      {w.until && <p className="mt-1 text-xs text-slate-500">Session until {w.until}</p>}
                      <p className="mt-1 text-xs text-slate-400">This lookup is recorded.</p>
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </Card>

      <ConfirmDialog open={!!confirm}
        title={confirm ? ACTION_TEXT[confirm.action][0] : ''}
        message={confirm ? `Dr. ${confirm.m.name}. ${ACTION_TEXT[confirm.action][1]}` : ''}
        confirmText={confirm ? ACTION_TEXT[confirm.action][2] : ''}
        loading={saving} onConfirm={answer} onCancel={() => setConfirm(null)} />
    </div>
  )
}