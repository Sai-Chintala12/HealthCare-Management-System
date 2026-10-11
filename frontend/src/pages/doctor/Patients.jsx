import { Link } from 'react-router-dom'
import { useCallback, useEffect, useState } from 'react'
import { Search, Trash2, Users } from 'lucide-react'
import { doctorAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import ConfirmDialog from '../../components/ConfirmDialog'
import { Avatar, Button, Card, EmptyState, Field } from '../../components/ui'
import FormerPatientsCard from '../../components/FormerPatientsCard'

export default function Patients() {
  const toast = useToast()
  const [patients, setPatients] = useState(null)
  const [filter, setFilter] = useState('')
  const [removing, setRemoving] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await doctorAPI.getPatients()
      setPatients(data)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setPatients([])
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const confirmRemove = async () => {
    setBusy(true)
    try {
      await doctorAPI.removeRelationship(removing.relationship_id)
      toast.success(`${removing.full_name} removed from your patients`)
      setRemoving(null)
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const shown = (patients || []).filter((p) => p.full_name.toLowerCase().includes(filter.toLowerCase()))

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">My patients</h1>
        <p className="text-sm text-slate-500">Patient records, metrics and documents open from here in the next milestones.</p>
      </div>

      <Card
        title={`Patients (${patients?.length ?? 0})`}
        action={
          <div className="relative w-56">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search patients"
              aria-label="Search patients"
              className="w-full rounded-lg border border-slate-300 py-1.5 pl-9 pr-3 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20" />
          </div>
        }>
        {patients === null ? (
          <p className="text-sm text-slate-400">Loading…</p>
        ) : shown.length === 0 ? (
          <EmptyState icon={Users} title={patients.length ? 'No matches' : 'No patients yet'}
            text={patients.length ? 'Try a different name.' : 'Accept requests to build your patient list.'} />
        ) : (
          <ul className="divide-y divide-slate-100">
            {shown.map((p) => (
              <li key={p.relationship_id} className="flex items-center justify-between py-3">
                <Link to={`/doctor/patients/${p.patient_id}`} className="flex items-center gap-3 hover:opacity-80">
                  <Avatar name={p.full_name} />
                  <div>
                    <p className="text-sm font-medium text-slate-900">{p.full_name}</p>
                    <p className="text-xs text-slate-500">
                      {[p.age != null && `${p.age} yrs`, p.gender, p.blood_group].filter(Boolean).join(' · ')}
                    </p>
                  </div>
                </Link>
                <div className="flex gap-2">
                  <Link to={`/doctor/patients/${p.patient_id}`}
                    className="inline-flex items-center rounded-lg bg-teal-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-teal-700">
                    View data
                  </Link>
                  <Button variant="secondary" onClick={() => setRemoving(p)}>
                    <Trash2 className="h-4 w-4" /> Remove
                  </Button>
                </div>
              </li>            ))}
          </ul>
        )}
      </Card>

    <FormerPatientsCard />
    
      <ConfirmDialog
        open={!!removing}
        title="Remove this patient?"
        message={removing ? `You will lose access to ${removing.full_name}'s health data. They can send a new request later.` : ''}
        confirmText="Remove patient"
        loading={busy}
        onConfirm={confirmRemove}
        onCancel={() => setRemoving(null)}
      />
    </div>
  )
}