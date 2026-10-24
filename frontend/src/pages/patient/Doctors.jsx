import { useCallback, useEffect, useState } from 'react'
import { Search, Send, Trash2, Stethoscope, MapPin } from 'lucide-react'
import { patientAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import ConfirmDialog from '../../components/ConfirmDialog'
import CareInvitations from '../../components/CareInvitations'
import HospitalBrowse from '../../components/HospitalBrowse'
import { Avatar, Badge, Button, Card, EmptyState, Field } from '../../components/ui'

const STATUS_TONE = { pending: 'amber', accepted: 'green', rejected: 'red', removed: 'slate', invited: 'amber' }
const TABS = [{ key: 'doctor', label: 'By doctor' }, { key: 'hospital', label: 'By hospital' }]

function DoctorInfo({ doctor }) {
  return (
    <div className="flex items-center gap-3">
      <Avatar name={doctor.full_name} />
      <div className="min-w-0">
        <p className="text-sm font-medium text-slate-900">Dr. {doctor.full_name}</p>
        <p className="flex flex-wrap items-center gap-x-2 text-xs text-slate-500">
          <span>{doctor.specialization || 'General practice'}</span>
          {doctor.location && <span className="flex items-center gap-1"><MapPin className="h-3 w-3" />{doctor.location}</span>}
          {doctor.years_of_experience != null && <span>{doctor.years_of_experience} yrs</span>}
        </p>
      </div>
    </div>
  )
}

export default function Doctors() {
  const toast = useToast()
  const [tab, setTab] = useState('doctor')
  const [mine, setMine] = useState([])
  const [requests, setRequests] = useState([])
  const [q, setQ] = useState('')
  const [spec, setSpec] = useState('')
  const [results, setResults] = useState(null)
  const [searching, setSearching] = useState(false)
  const [composeFor, setComposeFor] = useState(null)
  const [message, setMessage] = useState('')
  const [sending, setSending] = useState(false)
  const [removing, setRemoving] = useState(null)
  const [removeBusy, setRemoveBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([patientAPI.getMyDoctors(), patientAPI.getRequests()])
      setMine(a.data)
      setRequests(b.data)
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const search = async (e) => {
    e.preventDefault()
    setSearching(true)
    try {
      const { data } = await patientAPI.searchDoctors(q, spec)
      setResults(data)
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setSearching(false)
    }
  }

  const send = async (doctor) => {
    setSending(true)
    try {
      await patientAPI.sendRequest({ doctor_id: doctor.doctor_id, message })
      toast.success(`Request sent to Dr. ${doctor.full_name}`)
      setResults((r) => r.map((d) => d.doctor_id === doctor.doctor_id ? { ...d, relationship_status: 'pending' } : d))
      setComposeFor(null)
      setMessage('')
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setSending(false)
    }
  }

  const confirmRemove = async () => {
    setRemoveBusy(true)
    try {
      await patientAPI.removeRelationship(removing.relationship_id)
      toast.success('Doctor removed from your care team')
      setResults((r) => r && r.map((d) =>
        d.doctor_id === removing.doctor.doctor_id ? { ...d, relationship_status: 'removed' } : d))
      setRemoving(null)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setRemoveBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Doctors</h1>
        <p className="text-sm text-slate-500">
          Only doctors you add here can see your health data. You can remove a doctor at any time.
        </p>
      </div>

      <CareInvitations onChanged={load} />

      <Card title={`My care team (${mine.length})`}>
        {mine.length === 0 ? (
          <EmptyState icon={Stethoscope} title="No doctors yet" text="Search below and send a request." />
        ) : (
          <ul className="divide-y divide-slate-100">
            {mine.map((m) => (
              <li key={m.relationship_id} className="flex items-center justify-between py-3">
                <DoctorInfo doctor={m.doctor} />
                <Button variant="secondary" onClick={() => setRemoving(m)} aria-label="Remove doctor">
                  <Trash2 className="h-4 w-4" /> Remove
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Find a doctor">
        <div className="mb-4 flex gap-1 rounded-lg bg-slate-100 p-1 sm:w-fit">
          {TABS.map((t) => (
            <button key={t.key} onClick={() => setTab(t.key)}
              className={`rounded-md px-4 py-1.5 text-sm font-medium transition ${
                tab === t.key ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}>
              {t.label}
            </button>
          ))}
        </div>

        {tab === 'hospital' ? <HospitalBrowse onChanged={load} /> : (
          <>
            <form onSubmit={search} className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
              <Field id="q" label="Doctor name" placeholder="e.g. Sarah" value={q} onChange={(e) => setQ(e.target.value)} />
              <Field id="spec" label="Specialization" placeholder="e.g. Cardiology" value={spec} onChange={(e) => setSpec(e.target.value)} />
              <Button type="submit" loading={searching}><Search className="h-4 w-4" /> Search</Button>
            </form>

            {results && (
              <div className="mt-5">
                {results.length === 0 ? (
                  <EmptyState icon={Search} title="No doctors found" text="Try a different name or specialization." />
                ) : (
                  <ul className="divide-y divide-slate-100">
                    {results.map((d) => {
                      const canRequest = !d.relationship_status || ['rejected', 'removed'].includes(d.relationship_status)
                      return (
                        <li key={d.doctor_id} className="py-3">
                          <div className="flex items-center justify-between gap-3">
                            <DoctorInfo doctor={d} />
                            {canRequest ? (
                              <Button variant="secondary" onClick={() => { setComposeFor(d.doctor_id); setMessage('') }}>
                                <Send className="h-4 w-4" /> Request
                              </Button>
                            ) : (
                              <Badge tone={STATUS_TONE[d.relationship_status]}>
                                {d.relationship_status === 'accepted' ? 'Your doctor' : 'Request pending'}
                              </Badge>
                            )}
                          </div>
                          {composeFor === d.doctor_id && (
                            <div className="mt-3 rounded-lg bg-slate-50 p-4">
                              <label htmlFor="msg" className="mb-1.5 block text-sm font-medium text-slate-700">
                                Message to the doctor (optional)
                              </label>
                              <textarea id="msg" rows="3" maxLength={500} value={message}
                                onChange={(e) => setMessage(e.target.value)}
                                placeholder="Briefly describe why you'd like to be their patient"
                                className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20" />
                              <div className="mt-3 flex gap-2">
                                <Button onClick={() => send(d)} loading={sending}>Send request</Button>
                                <Button variant="secondary" onClick={() => setComposeFor(null)}>Cancel</Button>
                              </div>
                            </div>
                          )}
                        </li>
                      )
                    })}
                  </ul>
                )}
              </div>
            )}
          </>
        )}
      </Card>

      <Card title="My requests">
        {requests.length === 0 ? (
          <p className="text-sm text-slate-400">You haven't sent any requests.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {requests.map((r) => (
              <li key={r.id} className="flex items-center justify-between py-3">
                <div>
                  <DoctorInfo doctor={r.doctor} />
                  <p className="mt-1 pl-[52px] text-xs text-slate-400">
                    Sent {new Date(r.created_at).toLocaleDateString()}
                  </p>
                </div>
                <Badge tone={STATUS_TONE[r.status]}>{r.status}</Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <ConfirmDialog
        open={!!removing}
        title="Remove this doctor?"
        message={removing ? `Dr. ${removing.doctor.full_name} will no longer be able to see your health data. Your data is not deleted.` : ''}
        confirmText="Remove doctor"
        loading={removeBusy}
        onConfirm={confirmRemove}
        onCancel={() => setRemoving(null)}
      />
    </div>
  )
}