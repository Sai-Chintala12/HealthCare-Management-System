import { useCallback, useEffect, useState } from 'react'
import { Download, Plus } from 'lucide-react'
import { recordAPI, getErrorMessage } from '../../api'
import { useToast } from '../../components/Toast'
import ConfirmDialog from '../../components/ConfirmDialog'
import EpisodeList, { EntryItem } from '../../components/EpisodeList'
import { Button, Card, Field, Select, TextArea } from '../../components/ui'

const TYPES = [
  { value: 'allergy', label: 'Allergy' }, { value: 'medication', label: 'Medication or supplement' },
  { value: 'condition', label: 'Condition' }, { value: 'symptom', label: 'Symptom' },
]
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const blank = () => ({ entry_type: '', title: '', details: '', start_date: '', episode_id: '', hide: false })

export default function Record() {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [form, setForm] = useState(blank())
  const [saving, setSaving] = useState(false)
  const [episodeName, setEpisodeName] = useState('')
  const [pdfBusy, setPdfBusy] = useState(false)
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await recordAPI.get()
      setData(data)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setData((d) => d ?? { episodes: [], other_entries: [] })
    }
  }, [toast])

  useEffect(() => { load() }, [load])
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const isSafety = ['allergy', 'medication'].includes(form.entry_type)

  const addEntry = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      await recordAPI.addEntry({
        entry_type: form.entry_type, title: form.title, details: form.details,
        start_date: form.start_date || null, episode_id: form.episode_id ? Number(form.episode_id) : null,
        safety_visible: !form.hide,
      })
      toast.success('Added to your record')
      setForm(blank())
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const addEpisode = async (e) => {
    e.preventDefault()
    try {
      await recordAPI.addEpisode(episodeName)
      toast.success('Episode created')
      setEpisodeName('')
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    }
  }

  const confirmDelete = async () => {
    setBusy(true)
    try {
      await recordAPI.deleteEntry(deleting.id)
      toast.success('Entry deleted')
      setDeleting(null)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const downloadPdf = async () => {
    setPdfBusy(true)
    try {
      const { data: blob } = await recordAPI.pdf()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `medical-record-${today()}.pdf`
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 10000)
    } catch (err) {
      toast.error('Could not create the PDF')
    } finally {
      setPdfBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Medical record book</h1>
          <p className="text-sm text-slate-500">Visits, medications and notes in one place. Download it to give to a new doctor.</p>
        </div>
        <Button onClick={downloadPdf} loading={pdfBusy}><Download className="h-4 w-4" /> Download full record (PDF)</Button>
      </div>

      <Card title="Add to my record">
        <form onSubmit={addEntry} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Select id="e-type" label="What are you adding?" options={TYPES} placeholder="Select"
              value={form.entry_type} onChange={set('entry_type')} required />
            <Field id="e-title" label="Title" placeholder="e.g. Penicillin allergy" maxLength={150}
              value={form.title} onChange={set('title')} required />
            <Field id="e-start" label="Since (optional)" type="date" max={today()} value={form.start_date} onChange={set('start_date')} />
            <Select id="e-ep" label="Episode (optional)" placeholder="None"
              options={(data?.episodes || []).map((x) => ({ value: String(x.id), label: x.title }))}
              value={form.episode_id} onChange={set('episode_id')} />
          </div>
          <TextArea id="e-details" label="Details (optional)" value={form.details} onChange={set('details')} maxLength={2000} />
          {isSafety && (
            <label className="flex items-start gap-2 text-sm text-slate-600">
              <input type="checkbox" checked={form.hide} onChange={(e) => setForm({ ...form, hide: e.target.checked })} className="mt-1" />
              <span>Hide from my doctors. <span className="text-amber-700">Not recommended: allergies and medications
                help doctors prescribe safely.</span></span>
            </label>
          )}
          <Button type="submit" loading={saving}><Plus className="h-4 w-4" /> Add</Button>
          <p className="text-xs text-slate-400">Entries you add are labeled "patient-reported" everywhere they appear.</p>
        </form>
      </Card>

      <Card title="Start a new episode">
        <form onSubmit={addEpisode} className="flex flex-wrap items-end gap-3">
          <div className="min-w-[14rem] flex-1">
            <Field id="ep-name" label="Name of the health problem" placeholder="e.g. Skin rash" maxLength={150}
              value={episodeName} onChange={(e) => setEpisodeName(e.target.value)} required />
          </div>
          <Button type="submit" variant="secondary">Create episode</Button>
        </form>
        <p className="mt-2 text-xs text-slate-400">Doctors also create episodes when they write a visit. An episode stays active until the doctor marks it resolved.</p>
      </Card>

      {data === null ? <p className="text-sm text-slate-400">Loading…</p> : (
        <>
          <Card title="Episodes and visits">
            <EpisodeList episodes={data.episodes} onDeleteEntry={setDeleting}
              emptyText="Your visits will appear here after your doctor saves them." />
          </Card>
          {data.other_entries.length > 0 && (
            <Card title="Other notes">
              <div className="space-y-2">
                {data.other_entries.map((e) => <EntryItem key={e.id} entry={e} onDelete={setDeleting} />)}
              </div>
            </Card>
          )}
        </>
      )}

      <ConfirmDialog open={!!deleting} title="Delete this entry?" message="This removes it from your record."
        confirmText="Delete" loading={busy} onConfirm={confirmDelete} onCancel={() => setDeleting(null)} />
    </div>
  )
}