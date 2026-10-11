import { useCallback, useEffect, useState } from 'react'
import { FileText, Upload, Download, Eye, Trash2, StickyNote, Share2, Lock } from 'lucide-react'
import { getErrorMessage } from '../api'
import { useToast } from './Toast'
import ConfirmDialog from './ConfirmDialog'
import { Badge, Button, Card, EmptyState, Field, Select } from './ui'

const TYPES = [
  { value: 'xray', label: 'X-ray' },
  { value: 'scan', label: 'Scan (CT / MRI / ultrasound)' },
  { value: 'lab_report', label: 'Lab report' },
  { value: 'prescription', label: 'Prescription' },
  { value: 'other', label: 'Other' },
]
const typeLabel = (v) => TYPES.find((t) => t.value === v)?.label.split(' (')[0] || v
const fmtSize = (b) => (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`)
const fmtDate = (iso) => new Date(iso).toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' })
const todayLocal = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const blank = () => ({ doc_type: '', title: '', document_date: todayLocal(), file: null, share: [] })

function DoctorChecks({ doctors, value, onChange }) {
  if (doctors.length === 0) return <p className="text-xs text-slate-400">You have no doctors on your care team yet.</p>
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-2">
      {doctors.map((d) => (
        <label key={d.id} className="flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={value.includes(d.id)}
            onChange={(e) => onChange(e.target.checked ? [...value, d.id] : value.filter((x) => x !== d.id))} />
          Dr. {d.name}
        </label>
      ))}
    </div>
  )
}

/**
 * actions = { list, upload(formData), file(id), remove(id), addNote?(id, text), share?(id, doctorIds) }
 * doctors = [{ id, name }]  (patient view only: enables the "share with" controls)
 * `actions` must be a stable object (module constant or useMemo).
 */
export default function DocumentsPanel({ actions, doctors, title = 'Medical documents', hint }) {
  const toast = useToast()
  const [docs, setDocs] = useState(null)
  const [form, setForm] = useState(blank())
  const [fileKey, setFileKey] = useState(0)
  const [uploading, setUploading] = useState(false)
  const [deleting, setDeleting] = useState(null)
  const [deleteBusy, setDeleteBusy] = useState(false)
  const [drafts, setDrafts] = useState({})
  const [noteBusy, setNoteBusy] = useState(null)
  const [sharing, setSharing] = useState(null)       // { id, ids }
  const [shareBusy, setShareBusy] = useState(false)
  const canShare = !!(doctors && actions.share)

  const load = useCallback(async () => {
    try {
      const { data } = await actions.list()
      setDocs(data)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setDocs((d) => d ?? [])
    }
  }, [actions, toast])

  useEffect(() => { load() }, [load])

  const submit = async (e) => {
    e.preventDefault()
    if (!form.file) return toast.error('Choose a file to upload')
    const fd = new FormData()
    fd.append('file', form.file)
    fd.append('doc_type', form.doc_type)
    fd.append('title', form.title)
    fd.append('document_date', form.document_date)
    if (canShare) fd.append('share_with', form.share.join(','))
    setUploading(true)
    try {
      await actions.upload(fd)
      toast.success('Document uploaded')
      setForm(blank())
      setFileKey((k) => k + 1)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setUploading(false)
    }
  }

  // Files need the login token, so we fetch them as a blob instead of using a plain link.
  const openFile = async (d, download) => {
    const win = download ? null : window.open('', '_blank')
    try {
      const { data } = await actions.file(d.id)
      const url = URL.createObjectURL(data)
      if (download) {
        const a = document.createElement('a')
        a.href = url
        a.download = d.original_name
        a.click()
        setTimeout(() => URL.revokeObjectURL(url), 10000)
      } else if (win) {
        win.location.href = url
      }
    } catch {
      if (win) win.close()
      toast.error('Could not open the file')
    }
  }

  const confirmDelete = async () => {
    setDeleteBusy(true)
    try {
      await actions.remove(deleting.id)
      toast.success('Document deleted')
      setDeleting(null)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setDeleteBusy(false)
    }
  }

  const saveNote = async (d) => {
    const text = (drafts[d.id] || '').trim()
    if (!text) return
    setNoteBusy(d.id)
    try {
      await actions.addNote(d.id, text)
      setDrafts((x) => ({ ...x, [d.id]: '' }))
      toast.success('Note added')
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setNoteBusy(null)
    }
  }

  const saveShares = async () => {
    setShareBusy(true)
    try {
      await actions.share(sharing.id, sharing.ids)
      toast.success('Sharing updated')
      setSharing(null)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setShareBusy(false)
    }
  }

  return (
    <Card title={`${title}${docs ? ` (${docs.length})` : ''}`}>
      <div className="space-y-6">
        <form onSubmit={submit} className="grid gap-3 rounded-lg bg-slate-50 p-4 sm:grid-cols-2">
          <Select id="doc-type" label="Type" options={TYPES} placeholder="Select type"
            value={form.doc_type} onChange={(e) => setForm({ ...form, doc_type: e.target.value })} required />
          <Field id="doc-date" label="Date of the document" type="date" max={todayLocal()}
            value={form.document_date} onChange={(e) => setForm({ ...form, document_date: e.target.value })} required />
          <div className="sm:col-span-2">
            <Field id="doc-title" label="Title" placeholder="e.g. Chest X-ray, right wrist" maxLength={150}
              value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="doc-file" className="mb-1.5 block text-sm font-medium text-slate-700">
              File (PDF, JPG or PNG, up to 15 MB)
            </label>
            <input key={fileKey} id="doc-file" type="file" accept=".pdf,.jpg,.jpeg,.png"
              onChange={(e) => setForm({ ...form, file: e.target.files[0] || null })}
              className="block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-teal-50 file:px-4 file:py-2 file:text-sm file:font-medium file:text-teal-800 hover:file:bg-teal-100" />
          </div>
          {canShare && (
            <div className="sm:col-span-2">
              <p className="mb-1.5 text-sm font-medium text-slate-700">Share with (optional)</p>
              <DoctorChecks doctors={doctors} value={form.share} onChange={(share) => setForm({ ...form, share })} />
              <p className="mt-1 text-xs text-slate-400">Only the doctors you tick can see this document. You can change this later.</p>
            </div>
          )}
          <div className="sm:col-span-2">
            <Button type="submit" loading={uploading}><Upload className="h-4 w-4" /> Upload</Button>
          </div>
        </form>
        {hint && <p className="text-xs text-slate-400">{hint}</p>}

        {docs === null ? (
          <p className="text-sm text-slate-400">Loading…</p>
        ) : docs.length === 0 ? (
          <EmptyState icon={FileText} title="No documents yet" text="Uploaded reports and scans will appear here." />
        ) : (
          <ul className="divide-y divide-slate-100">
            {docs.map((d) => (
              <li key={d.id} className="py-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <div className="rounded-lg bg-teal-50 p-2 text-teal-700"><FileText className="h-5 w-5" /></div>
                    <div>
                      <p className="text-sm font-medium text-slate-900">{d.title}</p>
                      <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
                        <Badge tone="slate">{typeLabel(d.doc_type)}</Badge>
                        {d.document_date && <span>{fmtDate(d.document_date)}</span>}
                        <span>{fmtSize(d.size_bytes)}</span>
                        <span>Uploaded by {d.uploaded_by_role === 'doctor' ? 'Dr. ' : ''}{d.uploaded_by_name}</span>
                      </p>
                      {canShare && (
                        <p className="mt-1 flex items-center gap-1 text-xs text-slate-500">
                          {d.shared_with.length === 0 && d.uploaded_by_role === 'patient'
                            ? <><Lock className="h-3 w-3" /> Private. Only you can see it</>
                            : <><Share2 className="h-3 w-3" /> Visible to you
                                {d.uploaded_by_role === 'doctor' && `, Dr. ${d.uploaded_by_name}`}
                                {d.shared_with.length > 0 && `, shared with ${d.shared_with.map((s) => 'Dr. ' + s.name).join(', ')}`}</>}
                        </p>
                      )}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <Button variant="secondary" onClick={() => openFile(d, false)}><Eye className="h-4 w-4" /> View</Button>
                    <Button variant="secondary" onClick={() => openFile(d, true)} aria-label="Download"><Download className="h-4 w-4" /></Button>
                    {canShare && (
                      <Button variant="secondary" onClick={() => setSharing({ id: d.id, ids: d.shared_with.map((s) => s.doctor_id) })}>
                        <Share2 className="h-4 w-4" /> Sharing
                      </Button>
                    )}
                    {d.can_delete && (
                      <Button variant="secondary" onClick={() => setDeleting(d)} aria-label="Delete"><Trash2 className="h-4 w-4" /></Button>
                    )}
                  </div>
                </div>

                {sharing?.id === d.id && (
                  <div className="ml-12 mt-3 rounded-lg bg-slate-50 p-4">
                    <p className="mb-2 text-sm font-medium text-slate-700">Who can see this document?</p>
                    <DoctorChecks doctors={doctors} value={sharing.ids} onChange={(ids) => setSharing({ ...sharing, ids })} />
                    <div className="mt-3 flex gap-2">
                      <Button onClick={saveShares} loading={shareBusy}>Save</Button>
                      <Button variant="secondary" onClick={() => setSharing(null)}>Cancel</Button>
                    </div>
                  </div>
                )}

                {(d.notes.length > 0 || actions.addNote) && (
                  <div className="ml-12 mt-3 space-y-2">
                    {d.notes.map((n) => (
                      <div key={n.id} className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-slate-700">
                        <p className="flex items-center gap-1 text-xs font-medium text-amber-800">
                          <StickyNote className="h-3 w-3" /> Dr. {n.doctor_name} · {fmtDate(n.created_at)}
                        </p>
                        <p className="mt-1 whitespace-pre-wrap">{n.note}</p>
                      </div>
                    ))}
                    {actions.addNote && (
                      <div className="flex gap-2">
                        <input value={drafts[d.id] || ''} maxLength={2000} aria-label="Add a note"
                          onChange={(e) => setDrafts((x) => ({ ...x, [d.id]: e.target.value }))}
                          onKeyDown={(e) => e.key === 'Enter' && saveNote(d)}
                          placeholder="Add a note, e.g. findings"
                          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20" />
                        <Button variant="secondary" onClick={() => saveNote(d)} loading={noteBusy === d.id}>Add note</Button>
                      </div>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      <ConfirmDialog open={!!deleting} title="Delete this document?"
        message={deleting ? `"${deleting.title}" and its notes will be permanently removed.` : ''}
        confirmText="Delete" loading={deleteBusy} onConfirm={confirmDelete} onCancel={() => setDeleting(null)} />
    </Card>
  )
}