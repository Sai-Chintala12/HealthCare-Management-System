import { useCallback, useEffect, useState } from 'react'
import { Eye, FileText, Send } from 'lucide-react'
import { historyAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import EpisodeList from './EpisodeList'
import { Badge, Button, Card, TextArea } from './ui'

const day = (iso) => new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })
const STATUS = {
  pending: ['amber', 'Pending'], approved: ['green', 'Approved'], declined: ['red', 'Declined'],
  expired: ['slate', 'Expired'], ended: ['slate', 'Access ended'],
}

export default function SharedHistory({ patientId }) {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [message, setMessage] = useState('')
  const [sending, setSending] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await historyAPI.doctorView(patientId)
      setData(data)
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }, [patientId, toast])

  useEffect(() => { setData(null); load() }, [load])

  const send = async (e) => {
    e.preventDefault()
    setSending(true)
    try {
      await historyAPI.doctorRequest(patientId, message)
      toast.success('Request sent. It stays open for 7 days.')
      setMessage('')
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setSending(false)
    }
  }

  const view = async (d) => {
    const win = window.open('', '_blank')
    try {
      const { data: blob } = await historyAPI.doctorFile(patientId, d.id)
      const url = URL.createObjectURL(blob)
      if (win) win.location.href = url
    } catch {
      if (win) win.close()
      toast.error('Could not open the file')
    }
  }

  if (!data) return <p className="text-sm text-slate-400">Loading…</p>
  const r = data.request
  const [tone, label] = r ? STATUS[r.status] : []
  const hasContent = data.episodes.length > 0 || data.documents.length > 0
  const ends = data.grants.map((g) => (g.expires_at ? day(g.expires_at) : 'until the patient revokes it')).join(', ')

  return (
    <div className="space-y-6">
      <Card title="Request older history">
        <div className="space-y-3">
          <p className="text-sm text-slate-500">
            You only see what the patient chooses to share. Do not put medical details in your message.
          </p>
          {r && (
            <p className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
              Last request: <Badge tone={tone}>{label}</Badge>
              <span className="text-slate-400">"{r.message}"</span>
            </p>
          )}
          {data.can_request ? (
            <form onSubmit={send} className="space-y-3">
              <TextArea id="hist-msg" label="What do you need and why? (10 to 300 characters)" minLength={10} maxLength={300}
                placeholder="e.g. Need the earlier heart history before prescribing for the skin condition"
                value={message} onChange={(e) => setMessage(e.target.value)} required />
              <Button type="submit" loading={sending}><Send className="h-4 w-4" /> Send request</Button>
            </form>
          ) : data.retry_after ? (
            <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
              The patient declined your last request. You can ask again after {day(data.retry_after)}.
              You can also discuss it with the patient during the consultation, and they can share it with you directly.
            </p>
          ) : (
            <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
              Waiting for the patient. This request expires on {r && day(r.expires_at)}.
            </p>
          )}
        </div>
      </Card>

      {hasContent && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Shared by the patient. Read-only, no downloads, and your views are recorded. Access ends: {ends}.
        </div>
      )}

      {data.episodes.length > 0 && (
        <Card title="Shared episodes">
          <EpisodeList episodes={data.episodes} emptyText="" />
        </Card>
      )}

      {data.documents.length > 0 && (
        <Card title="Shared documents">
          <ul className="divide-y divide-slate-100">
            {data.documents.map((d) => (
              <li key={d.id} className="flex items-center justify-between py-3">
                <div className="flex items-center gap-3">
                  <div className="rounded-lg bg-teal-50 p-2 text-teal-700"><FileText className="h-5 w-5" /></div>
                  <div>
                    <p className="text-sm font-medium text-slate-900">{d.title}</p>
                    <p className="text-xs text-slate-500">{d.doc_type.replace('_', ' ')}{d.document_date && ` · ${day(d.document_date)}`}</p>
                  </div>
                </div>
                <Button variant="secondary" onClick={() => view(d)}><Eye className="h-4 w-4" /> View</Button>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-400">Each file is stamped with your name and the time you opened it.</p>
        </Card>
      )}

      {!hasContent && <p className="text-sm text-slate-400">Nothing has been shared with you yet.</p>}
    </div>
  )
}