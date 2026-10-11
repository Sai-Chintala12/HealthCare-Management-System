import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, Plus, X } from 'lucide-react'
import { recordAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import ConfirmDialog from './ConfirmDialog'
import EpisodeList, { EntryItem } from './EpisodeList'
import { Button, Card, Field, Select, TextArea } from './ui'

const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const blankVisit = () => ({ visit_date: today(), episode_id: 'new', new_episode_title: '',
  reported_symptoms: '', diagnosis: '', advice: '', follow_up_date: '', weight_kg: '',
  sugar_value: '', sugar_context: '', medications: [] })
const blankMed = () => ({ name: '', dose: '', frequency: '', duration: '' })
const SUGAR_WHEN = [
  { value: 'fasting', label: 'Fasting' }, { value: 'before_meal', label: 'Before a meal' },
  { value: 'after_meal', label: 'After a meal' }, { value: 'bedtime', label: 'Bedtime' },
]
const orEmpty = (x) => (x == null ? '' : String(x))

export default function DoctorRecord({ patientId }) {
  const toast = useToast()
  const formRef = useRef(null)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState(blankVisit())
  const [editing, setEditing] = useState(null)       // visit id being edited, or null
  const [saving, setSaving] = useState(false)
  const [resolving, setResolving] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await recordAPI.doctorRecord(patientId)
      setData(data)
      setError('')
    } catch (e) {
      setError(e.response?.status === 404 ? 'No access to this record.' : getErrorMessage(e))
    }
  }, [patientId])

  useEffect(() => { setData(null); load() }, [load])

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const setMed = (i, k, v) => setForm({ ...form, medications: form.medications.map((m, j) => (j === i ? { ...m, [k]: v } : m)) })
  const toForm = () => formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })

  const startFollowUp = (ep) => {
    setEditing(null)
    setForm({ ...blankVisit(), episode_id: String(ep.id) })
    setTimeout(toForm, 50)
  }

  const startEdit = (v, ep) => {
    setEditing(v.id)
    setForm({
      visit_date: v.visit_date, episode_id: String(ep.id), new_episode_title: '',
      reported_symptoms: v.reported_symptoms, diagnosis: v.diagnosis, advice: orEmpty(v.advice),
      follow_up_date: orEmpty(v.follow_up_date), weight_kg: orEmpty(v.weight_kg),
      sugar_value: orEmpty(v.sugar_value), sugar_context: orEmpty(v.sugar_context),
      medications: v.medications.map((m) => ({ name: m.name, dose: orEmpty(m.dose), frequency: orEmpty(m.frequency), duration: orEmpty(m.duration) })),
    })
    setTimeout(toForm, 50)
  }

  const cancelEdit = () => { setEditing(null); setForm(blankVisit()) }

  const submit = async (e) => {
    e.preventDefault()
    const payload = {
      ...form,
      weight_kg: form.weight_kg === '' ? null : Number(form.weight_kg),
      sugar_value: form.sugar_value === '' ? null : Number(form.sugar_value),
      sugar_context: form.sugar_value === '' ? null : form.sugar_context,
      medications: form.medications.filter((m) => m.name.trim()),
    }
    setSaving(true)
    try {
      if (editing) {
        await recordAPI.editVisit(editing, payload)
        toast.success('Visit updated. The earlier version is kept in its history.')
      } else {
        await recordAPI.addVisit(patientId, { ...payload, episode_id: form.episode_id === 'new' ? null : Number(form.episode_id) })
        toast.success('Visit saved to the record')
      }
      setEditing(null)
      setForm(blankVisit())
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const confirmResolve = async () => {
    setBusy(true)
    try {
      await recordAPI.resolveEpisode(resolving.id)
      toast.success('Episode resolved. It now stays with the patient.')
      setResolving(null)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const addAddendum = async (visitId, text) => {
    try {
      await recordAPI.addAddendum(visitId, text)
      toast.success('Addendum added')
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
      throw err
    }
  }

  if (error) return <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
  if (!data) return <p className="text-sm text-slate-400">Loading record…</p>
  const full = data.mode === 'full'
  const input = 'rounded-lg border border-slate-300 px-3 py-2 text-sm'

  return (
    <div className="space-y-6">
      {!full && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          This patient is no longer on your list. You can read your own visit notes for this active episode, but you cannot change them.
        </div>
      )}

      {full && !data.safety_shared && (
        <div className="rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-500">
          The patient has not shared allergy and medication information with you.
        </div>
      )}

      {data.safety.length > 0 && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4">
          <p className="mb-3 flex items-center gap-2 text-sm font-semibold text-red-800">
            <AlertTriangle className="h-4 w-4" /> Safety information (patient-reported)
          </p>
          <div className="space-y-2">{data.safety.map((e) => <EntryItem key={e.id} entry={e} />)}</div>
        </div>
      )}

      {full && (
        <div ref={formRef}>
          <Card title={editing ? 'Edit visit (24-hour window)' : 'Write a visit'}>
            <form onSubmit={submit} className="space-y-4">
              {editing ? (
                <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
                  Saving keeps the earlier version in the visit's history, and the visit will show as edited.
                </p>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field id="v-date" label="Visit date" type="date" max={today()} value={form.visit_date} onChange={set('visit_date')} required />
                  <Select id="v-ep" label="Problem (episode)" placeholder="Select" value={form.episode_id} onChange={set('episode_id')}
                    options={[{ value: 'new', label: '+ New problem' },
                      ...data.episodes.map((e) => ({ value: String(e.id), label: `Follow-up: ${e.title}` }))]} />
                </div>
              )}
              {!editing && form.episode_id === 'new' && (
                <Field id="v-title" label="Name of the new problem" placeholder="e.g. Skin rash" maxLength={150}
                  value={form.new_episode_title} onChange={set('new_episode_title')} required />
              )}
              <TextArea id="v-sym" label="What the patient described" value={form.reported_symptoms} onChange={set('reported_symptoms')} required />
              <TextArea id="v-dx" label="Diagnosis / assessment" value={form.diagnosis} onChange={set('diagnosis')} required />

              <div className="grid gap-3 rounded-lg bg-slate-50 p-4 sm:grid-cols-3">
                <Field id="v-wt" label="Weight (kg, optional)" type="number" step="0.1" min="20" max="400" value={form.weight_kg} onChange={set('weight_kg')} />
                <Field id="v-sugar" label="Blood sugar (mg/dL, optional)" type="number" min="20" max="600" value={form.sugar_value} onChange={set('sugar_value')} />
                <Select id="v-sugar-when" label="Sugar taken" placeholder="Select" options={SUGAR_WHEN}
                  value={form.sugar_context} onChange={set('sugar_context')} required={form.sugar_value !== ''} />
              </div>

              <div>
                <p className="mb-2 text-sm font-medium text-slate-700">Medications</p>
                <div className="space-y-2">
                  {form.medications.map((m, i) => (
                    <div key={i} className="grid gap-2 sm:grid-cols-[2fr_1fr_1.2fr_1fr_auto]">
                      <input aria-label="Medication name" placeholder="Name" value={m.name} onChange={(e) => setMed(i, 'name', e.target.value)} className={input} />
                      <input aria-label="Dose" placeholder="Dose" value={m.dose} onChange={(e) => setMed(i, 'dose', e.target.value)} className={input} />
                      <input aria-label="Frequency" placeholder="How often" value={m.frequency} onChange={(e) => setMed(i, 'frequency', e.target.value)} className={input} />
                      <input aria-label="Duration" placeholder="How long" value={m.duration} onChange={(e) => setMed(i, 'duration', e.target.value)} className={input} />
                      <button type="button" aria-label="Remove medication"
                        onClick={() => setForm({ ...form, medications: form.medications.filter((_, j) => j !== i) })}
                        className="rounded p-2 text-slate-400 hover:bg-slate-100 hover:text-red-600"><X className="h-4 w-4" /></button>
                    </div>
                  ))}
                </div>
                <Button type="button" variant="secondary" className="mt-2"
                  onClick={() => setForm({ ...form, medications: [...form.medications, blankMed()] })}>
                  <Plus className="h-4 w-4" /> Add medication
                </Button>
              </div>

              <TextArea id="v-adv" label="Advice and precautions" value={form.advice} onChange={set('advice')} />
              <div className="max-w-xs">
                <Field id="v-fu" label="Follow-up date (optional)" type="date" min={form.visit_date} value={form.follow_up_date} onChange={set('follow_up_date')} />
              </div>
              {!editing && <p className="text-xs text-slate-400">After saving you can edit this visit for 24 hours. After that, add an addendum.</p>}
              <div className="flex gap-2">
                <Button type="submit" loading={saving}>{editing ? 'Save changes' : 'Save visit'}</Button>
                {editing && <Button type="button" variant="secondary" onClick={cancelEdit}>Cancel</Button>}
              </div>
            </form>
          </Card>
        </div>
      )}

      <Card title="Your visits for this patient">
        <EpisodeList episodes={data.episodes}
          onResolve={full ? setResolving : undefined}
          onAddendum={full ? addAddendum : undefined}
          onEdit={full ? startEdit : undefined}
          onFollowUp={full ? startFollowUp : undefined}
          emptyText="Visits you write will appear here." />
      </Card>

      <ConfirmDialog open={!!resolving} title="Mark this problem as resolved?"
        message={resolving ? `"${resolving.title}" will stay in the patient's record, but you will no longer be able to see or add to it unless the patient shares it with you again.` : ''}
        confirmText="Mark resolved" loading={busy} onConfirm={confirmResolve} onCancel={() => setResolving(null)} />
    </div>
  )
}