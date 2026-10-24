import { useCallback, useEffect, useState } from 'react'
import { careAPI, patientAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import { Button, Card } from './ui'

export default function CareInvitations({ onChanged }) {
  const toast = useToast()
  const [invites, setInvites] = useState([])
  const [refs, setRefs] = useState([])

  const load = useCallback(async () => {
    try {
      const [a, b] = await Promise.all([careAPI.invitations(), careAPI.referrals()])
      setInvites(a.data)
      setRefs(b.data)
    } catch { /* the page already shows connection errors */ }
  }, [])

  useEffect(() => { load() }, [load])

  const answer = async (i, action) => {
    try {
      await careAPI.respondInvitation(i.id, action)
      toast.success(action === 'accept' ? 'Sent. The doctor will confirm you as a patient.' : 'Declined')
      load()
      onChanged?.()
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }

  const request = async (r) => {
    try {
      await patientAPI.sendRequest({ doctor_id: r.doctor_id, message: `Suggested by ${r.hospital}` })
      await careAPI.dismissReferral(r.id)
      toast.success(`Request sent to Dr. ${r.name}`)
      load()
      onChanged?.()
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }

  const dismiss = async (r) => {
    try {
      await careAPI.dismissReferral(r.id)
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }

  if (invites.length === 0 && refs.length === 0) return null
  return (
    <Card title="From a hospital help desk">
      <div className="space-y-4">
        {invites.map((i) => (
          <div key={i.id} className="rounded-lg border border-slate-200 p-4">
            <p className="text-sm font-medium text-slate-900">Dr. {i.doctor_name}
              <span className="font-normal text-slate-400"> · {i.specialization || 'General practice'}</span></p>
            <p className="mt-1 text-sm text-slate-600">
              An appointment was booked for you by phone. Confirm to connect with this doctor so they can see your health information.
              Until you confirm, they see only the appointment.
            </p>
            <div className="mt-3 flex gap-2">
              <Button onClick={() => answer(i, 'accept')}>Confirm connection</Button>
              <Button variant="secondary" onClick={() => answer(i, 'decline')}>No thanks</Button>
            </div>
          </div>
        ))}
        {refs.map((r) => (
          <div key={r.id} className="rounded-lg border border-slate-200 p-4">
            <p className="text-sm font-medium text-slate-900">Suggested doctor: Dr. {r.name}
              <span className="font-normal text-slate-400"> · {r.specialization || 'General practice'}
                {r.years_of_experience != null && ` · ${r.years_of_experience} yrs`}</span></p>
            <p className="text-xs text-slate-500">{r.hospital}{r.hospital_phone && ` · ${r.hospital_phone}`}</p>
            <div className="mt-3 flex gap-2">
              <Button onClick={() => request(r)}>Request this doctor</Button>
              <Button variant="secondary" onClick={() => dismiss(r)}>Dismiss</Button>
            </div>
          </div>
        ))}
      </div>
    </Card>
  )
}