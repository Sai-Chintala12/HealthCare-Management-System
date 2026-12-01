import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Lock, ShieldAlert } from 'lucide-react'
import { doctorAPI, healthAPI, documentAPI, privacyAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import HealthDashboard from '../../components/HealthDashboard'
import SugarSection from '../../components/SugarSection'
import DocumentsPanel from '../../components/DocumentsPanel'
import DoctorRecord from '../../components/DoctorRecord'
import { Avatar, Button, Card, TextArea } from '../../components/ui'
import SharedHistory from '../../components/SharedHistory'
import AiChat from '../../components/AiChat'

const TABS = [
  { key: 'record', label: 'Visits and record' },
  { key: 'documents', label: 'Documents' },
  { key: 'live', label: 'Live data' },
  { key: 'history', label: 'Shared history' },
  { key: 'ai', label: 'AI assistant' },
]

const time = (iso) => new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })

function LockedLive({ patientId, onGranted }) {
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await privacyAPI.emergency(patientId, reason)
      toast.success('Emergency access granted for 2 hours. The patient has been notified.')
      setOpen(false)
      setReason('')
      onGranted()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <div className="flex items-start gap-3">
        <div className="rounded-lg bg-slate-100 p-2 text-slate-500"><Lock className="h-5 w-5" /></div>
        <div className="flex-1">
          <p className="text-sm font-medium text-slate-900">Live data is not shared with you</p>
          <p className="mt-1 text-sm text-slate-500">
            The patient decides what you can see. In a genuine emergency you can request temporary access
            to live metrics and allergy information. It lasts 2 hours, the patient is told immediately,
            and the request is recorded with your reason.
          </p>
          {!open ? (
            <Button variant="danger" className="mt-3" onClick={() => setOpen(true)}>
              <ShieldAlert className="h-4 w-4" /> Emergency access
            </Button>
          ) : (
            <form onSubmit={submit} className="mt-3 space-y-3">
              <TextArea id="em-reason" label="Reason (required, visible to the patient)" minLength={10} maxLength={300}
                placeholder="e.g. Patient called from an ambulance with chest pain" value={reason}
                onChange={(e) => setReason(e.target.value)} required />
              <div className="flex gap-2">
                <Button type="submit" variant="danger" loading={busy}>Grant me access</Button>
                <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </Card>
  )
}

export default function PatientDetail() {
  const { patientId } = useParams()
  const [patient, setPatient] = useState(null)
  const [access, setAccess] = useState(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState('record')

  useEffect(() => {
    setPatient(null)
    setError('')
    doctorAPI.getPatient(patientId)
      .then((res) => setPatient(res.data))
      .catch((e) => setError(e.response?.status === 404
        ? 'Patient not found, or you no longer have access.'
        : getErrorMessage(e)))
  }, [patientId])

  const loadAccess = useCallback(
    () => privacyAPI.doctorAccess(patientId).then((r) => setAccess(r.data)).catch(() => {}),
    [patientId])

  useEffect(() => {
    loadAccess()
    const id = setInterval(loadAccess, 30000)
    return () => clearInterval(id)
  }, [loadAccess])

  const fetchLatest = useCallback(() => healthAPI.doctorLatest(patientId), [patientId])
  const fetchSeries = useCallback((metric, days) => healthAPI.doctorSeries(patientId, metric, days), [patientId])
  const fetchSugar = useCallback((days) => healthAPI.doctorSugar(patientId, days), [patientId])
  const docActions = useMemo(() => ({
    list: () => documentAPI.doctorList(patientId),
    upload: (fd) => documentAPI.doctorUpload(patientId, fd),
    file: (id) => documentAPI.doctorFile(patientId, id),
    remove: documentAPI.remove,
    addNote: (id, note) => documentAPI.addNote(patientId, id, note),
  }), [patientId])
    const aiApi = useMemo(() => ({
    history: () => aiAPI.doctorHistory(patientId),
    clear: () => aiAPI.doctorClear(patientId),
    send: (p) => aiAPI.doctorChat(patientId, p),
  }), [patientId])

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Link to="/doctor/patients" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
        <ArrowLeft className="h-4 w-4" /> Back to patients
      </Link>

      {error ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
      ) : !patient ? (
        <p className="text-sm text-slate-400">Loading…</p>
      ) : (
        <>
          <Card>
            <div className="flex items-center gap-4">
              <Avatar name={patient.full_name} size="lg" />
              <div>
                <h1 className="text-xl font-semibold text-slate-900">{patient.full_name}</h1>
                <p className="text-sm text-slate-500">
                  {[patient.age != null && `${patient.age} yrs`, patient.gender, patient.blood_group,
                    patient.height_cm && `${patient.height_cm} cm`, patient.weight_kg && `${patient.weight_kg} kg`]
                    .filter(Boolean).join(' · ') || 'No profile details'}
                </p>
              </div>
            </div>
          </Card>

          {access?.emergency_until && (
            <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
              <ShieldAlert className="h-4 w-4" />
              Emergency access is active until {time(access.emergency_until)}. All of it is logged.
            </div>
          )}

          <div className="flex gap-1 rounded-lg bg-slate-100 p-1 sm:w-fit">
            {TABS.map((t) => (
              <button key={t.key} onClick={() => setTab(t.key)}
                className={`rounded-md px-4 py-1.5 text-sm font-medium transition ${
                  tab === t.key ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}>
                {t.label}
              </button>
            ))}
          </div>

          {tab === 'record' && <DoctorRecord patientId={patientId} />}
          {tab === 'documents' && (
            <DocumentsPanel actions={docActions}
              hint="You see documents you uploaded and documents the patient chose to share with you." />
          )}
                    {tab === 'history' && <SharedHistory patientId={patientId} />}
                              {tab === 'ai' && <AiChat doctor api={aiApi} />}
          {tab === 'live' && (!access ? <p className="text-sm text-slate-400">Loading…</p> : (
            <>
              {access.live
                ? <HealthDashboard fetchLatest={fetchLatest} fetchSeries={fetchSeries}
                    emptyText="This patient has no wearable connected. Use the visit form to record weight and blood sugar." />
                : <LockedLive patientId={patientId} onGranted={loadAccess} />}
              {access.sugar
                ? <SugarSection fetchSugar={fetchSugar} />
                : <Card><p className="text-sm text-slate-500">
                    Blood sugar history is not shared with you. Readings you record in your own visits appear in the visit record.
                  </p></Card>}
            </>
          ))}
        </>
      )}
    </div>
  )
}