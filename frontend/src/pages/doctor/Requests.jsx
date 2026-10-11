import { useCallback, useEffect, useState } from 'react'
import { Check, X, Inbox } from 'lucide-react'
import { doctorAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import { Avatar, Button, Card, EmptyState } from '../../components/ui'

export default function Requests() {
  const toast = useToast()
  const [requests, setRequests] = useState(null)
  const [busyId, setBusyId] = useState(null)

  const load = useCallback(async () => {
    try {
      const { data } = await doctorAPI.getRequests()
      setRequests(data)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setRequests([])
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const respond = async (req, action) => {
    setBusyId(req.id)
    try {
      await doctorAPI.respond(req.id, action)
      toast.success(action === 'accept'
        ? `${req.patient.full_name} is now your patient`
        : 'Request declined')
      setRequests((list) => list.filter((r) => r.id !== req.id))
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Patient requests</h1>
        <p className="text-sm text-slate-500">Accepting gives you access to the patient's health data.</p>
      </div>

      <Card>
        {requests === null ? (
          <p className="text-sm text-slate-400">Loading…</p>
        ) : requests.length === 0 ? (
          <EmptyState icon={Inbox} title="No pending requests" text="New requests will appear here." />
        ) : (
          <ul className="divide-y divide-slate-100">
            {requests.map((r) => (
              <li key={r.id} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-start gap-3">
                  <Avatar name={r.patient.full_name} />
                  <div>
                    <p className="text-sm font-medium text-slate-900">{r.patient.full_name}</p>
                    <p className="text-xs text-slate-500">
                      {[r.patient.age != null && `${r.patient.age} yrs`, r.patient.gender, r.patient.blood_group]
                        .filter(Boolean).join(' · ') || 'No profile details'}
                    </p>
                    {r.message && <p className="mt-2 text-sm italic text-slate-600">"{r.message}"</p>}
                    <p className="mt-1 text-xs text-slate-400">Requested {new Date(r.created_at).toLocaleDateString()}</p>
                  </div>
                </div>
                <div className="flex gap-2">
                  <Button onClick={() => respond(r, 'accept')} loading={busyId === r.id}>
                    <Check className="h-4 w-4" /> Accept
                  </Button>
                  <Button variant="secondary" onClick={() => respond(r, 'reject')} disabled={busyId === r.id}>
                    <X className="h-4 w-4" /> Decline
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}