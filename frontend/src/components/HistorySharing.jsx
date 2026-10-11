import { useCallback, useEffect, useState } from 'react'
import { Inbox, Share2 } from 'lucide-react'
import { historyAPI, patientAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import ConfirmDialog from './ConfirmDialog'
import { Badge, Button, Card, Select } from './ui'

const DURATIONS = [
  { value: '30', label: '30 days' },
  { value: '90', label: '90 days' },
  { value: '0', label: 'Until I revoke it' },
]
const TONE = { pending: 'amber', approved: 'green', declined: 'red', expired: 'slate' }
const day = (iso) => new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })
const when = (iso) => new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

function Picker({ items, doctors, needDoctor, busy, onSubmit, onCancel }) {
  const [eps, setEps] = useState([])
  const [docs, setDocs] = useState([])
  const [days, setDays] = useState('30')
  const [doctor, setDoctor] = useState('')
  const flip = (list, set, id) => set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id])

  const submit = (e) => {
    e.preventDefault()
    onSubmit({
      doctor_id: needDoctor ? Number(doctor) : undefined,
      episode_ids: eps, document_ids: docs, days: Number(days),
    })
  }

  return (
    <form onSubmit={submit} className="mt-3 space-y-4 rounded-lg bg-slate-50 p-4">
      {needDoctor && (
        <Select id="share-doctor" label="Share with" placeholder="Choose a doctor" value={doctor}
          onChange={(e) => setDoctor(e.target.value)} required
          options={doctors.map((d) => ({ value: String(d.id), label: `Dr. ${d.name}` }))} />
      )}
      <div>
        <p className="mb-2 text-sm font-medium text-slate-700">Health problems (episodes)</p>
        {items.episodes.length === 0 ? <p className="text-sm text-slate-400">You have no episodes yet.</p> : (
          <div className="space-y-2">
            {items.episodes.map((e) => (
              <label key={e.id} className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={eps.includes(e.id)} onChange={() => flip(eps, setEps, e.id)} />
                {e.title} <span className="text-slate-400">({e.status}, {e.visits} visit{e.visits === 1 ? '' : 's'})</span>
              </label>
            ))}
          </div>
        )}
        <p className="mt-1 text-xs text-slate-400">Sharing an episode shares all its visits and the notes you added to it.</p>
      </div>
      <div>
        <p className="mb-2 text-sm font-medium text-slate-700">Documents</p>
        {items.documents.length === 0 ? <p className="text-sm text-slate-400">You have no documents yet.</p> : (
          <div className="space-y-2">
            {items.documents.map((d) => (
              <label key={d.id} className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={docs.includes(d.id)} onChange={() => flip(docs, setDocs, d.id)} />
                {d.title} <span className="text-slate-400">{d.document_date ? `(${day(d.document_date)})` : ''}</span>
              </label>
            ))}
          </div>
        )}
      </div>
      <Select id="share-days" label="For how long" placeholder="Choose" options={DURATIONS} value={days}
        onChange={(e) => setDays(e.target.value)} required />
      <p className="text-xs text-slate-400">The doctor can only view this. They cannot edit or download it, and every view is recorded below.</p>
      <div className="flex gap-2">
        <Button type="submit" loading={busy} disabled={eps.length + docs.length === 0}>Share</Button>
        <Button type="button" variant="secondary" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  )
}

export default function HistorySharing() {
  const toast = useToast()
  const [requests, setRequests] = useState(null)
  const [grants, setGrants] = useState(null)
  const [items, setItems] = useState({ episodes: [], documents: [] })
  const [doctors, setDoctors] = useState([])
  const [picking, setPicking] = useState(null)      // { req } to answer a request, { proactive: true } to share now
  const [busy, setBusy] = useState(false)
  const [declining, setDeclining] = useState(null)
  const [revoking, setRevoking] = useState(null)

  const load = useCallback(async () => {
    try {
      const [a, b, c, d] = await Promise.all([
        historyAPI.requests(), historyAPI.grants(), historyAPI.shareable(), patientAPI.getMyDoctors()])
      setRequests(a.data)
      setGrants(b.data)
      setItems(c.data)
      setDoctors(d.data.map((m) => ({ id: m.doctor.doctor_id, name: m.doctor.full_name })))
    } catch (e) {
      toast.error(getErrorMessage(e))
      setRequests((r) => r ?? [])
      setGrants((g) => g ?? [])
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const submit = async (data) => {
    setBusy(true)
    try {
      if (picking.req) await historyAPI.approve(picking.req.id, data)
      else await historyAPI.share(data)
      toast.success('Shared. You can revoke it at any time.')
      setPicking(null)
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const confirmDecline = async () => {
    setBusy(true)
    try {
      await historyAPI.decline(declining.id)
      toast.success('Request declined')
      setDeclining(null)
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const confirmRevoke = async () => {
    setBusy(true)
    try {
      await historyAPI.revoke(revoking.id)
      toast.success('Access revoked')
      setRevoking(null)
      load()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const open = (requests || []).filter((r) => r.status === 'pending')
  const earlier = (requests || []).filter((r) => r.status !== 'pending')

  return (
    <>
      <Card title={`Requests for older history${open.length ? ` (${open.length})` : ''}`}>
        {requests === null ? <p className="text-sm text-slate-400">Loading…</p> : (
          <div className="space-y-4">
            {open.length === 0 && <p className="flex items-center gap-2 text-sm text-slate-400"><Inbox className="h-4 w-4" /> No open requests.</p>}
            {open.map((r) => (
              <div key={r.id} className="rounded-lg border border-slate-200 p-4">
                <p className="text-sm font-medium text-slate-900">
                  Dr. {r.doctor_name} <span className="font-normal text-slate-400">· {r.specialization || 'General practice'}</span>
                </p>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">"{r.message}"</p>
                <p className="mt-1 text-xs text-slate-400">Asked {when(r.created_at)}. Expires {day(r.expires_at)}.</p>
                {picking?.req?.id === r.id ? (
                  <Picker items={items} busy={busy} onSubmit={submit} onCancel={() => setPicking(null)} />
                ) : (
                  <div className="mt-3 flex gap-2">
                    <Button onClick={() => setPicking({ req: r })}>Choose what to share</Button>
                    <Button variant="secondary" onClick={() => setDeclining(r)}>Decline</Button>
                  </div>
                )}
              </div>
            ))}
            {earlier.length > 0 && (
              <ul className="divide-y divide-slate-100 border-t border-slate-100 pt-2">
                {earlier.map((r) => (
                  <li key={r.id} className="flex items-center justify-between py-2 text-sm">
                    <span className="text-slate-600">Dr. {r.doctor_name} · {when(r.created_at)}</span>
                    <Badge tone={TONE[r.status]}>{r.status}</Badge>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-xs text-slate-400">
              Requests expire after 7 days. If you decline, that doctor cannot ask again for 30 days. You can still share with them yourself at any time.
            </p>
          </div>
        )}
      </Card>

      <Card title="Share older history"
        action={!picking?.proactive && <Button variant="secondary" onClick={() => setPicking({ proactive: true })}>
          <Share2 className="h-4 w-4" /> Share without a request</Button>}>
        {picking?.proactive
          ? <Picker items={items} doctors={doctors} needDoctor busy={busy} onSubmit={submit} onCancel={() => setPicking(null)} />
          : <p className="text-sm text-slate-500">For example, before a first visit with a new doctor, share only the history that matters.</p>}
        <h3 className="mb-2 mt-6 text-sm font-semibold text-slate-900">Currently shared</h3>
        {grants === null ? <p className="text-sm text-slate-400">Loading…</p>
          : grants.length === 0 ? <p className="text-sm text-slate-400">Nothing is shared right now.</p> : (
            <ul className="divide-y divide-slate-100">
              {grants.map((g) => (
                <li key={g.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
                  <div>
                    <p className="text-sm font-medium text-slate-900">Dr. {g.doctor_name}</p>
                    <p className="text-sm text-slate-600">
                      {[...g.episodes, ...g.documents].join(', ')}
                    </p>
                    <p className="text-xs text-slate-400">{g.expires_at ? `Until ${day(g.expires_at)}` : 'Until you revoke it'} · view only</p>
                  </div>
                  <Button variant="secondary" onClick={() => setRevoking(g)}>Revoke</Button>
                </li>
              ))}
            </ul>
          )}
      </Card>

      <ConfirmDialog open={!!declining} title="Decline this request?"
        message={declining ? `Dr. ${declining.doctor_name} will not be able to ask again for 30 days. You can still share with them yourself.` : ''}
        confirmText="Decline" loading={busy} onConfirm={confirmDecline} onCancel={() => setDeclining(null)} />
      <ConfirmDialog open={!!revoking} title="Revoke access?"
        message={revoking ? `Dr. ${revoking.doctor_name} will immediately lose access to what you shared.` : ''}
        confirmText="Revoke" loading={busy} onConfirm={confirmRevoke} onCancel={() => setRevoking(null)} />
    </>
  )
}