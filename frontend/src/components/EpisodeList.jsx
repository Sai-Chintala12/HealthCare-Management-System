import { useState } from 'react'
import { Trash2, CheckCircle2, StickyNote, Pill, Pencil, Plus, History, ClipboardList } from 'lucide-react'
import { Badge, Button, EmptyState } from './ui'

const fmt = (iso) => new Date(iso.length === 10 ? iso + 'T00:00:00' : iso)
  .toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' })
const fmtTime = (iso) => new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const LABEL = { symptom: 'Symptom', medication: 'Medication', allergy: 'Allergy', condition: 'Condition' }
const WHEN = { fasting: 'fasting', before_meal: 'before a meal', after_meal: 'after a meal', bedtime: 'bedtime' }

export function EntryItem({ entry, onDelete }) {
  const danger = entry.entry_type === 'allergy'
  return (
    <div className="flex items-start justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2">
      <div>
        <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-slate-900">
          <Badge tone={danger ? 'red' : 'slate'}>{LABEL[entry.entry_type]}</Badge>
          {entry.title}
          <span className="text-xs font-normal text-slate-400">Patient-reported</span>
        </p>
        {entry.details && <p className="mt-1 text-sm text-slate-600">{entry.details}</p>}
        {entry.start_date && <p className="mt-0.5 text-xs text-slate-400">Since {fmt(entry.start_date)}</p>}
      </div>
      {onDelete && (
        <button onClick={() => onDelete(entry)} aria-label="Delete entry"
          className="rounded p-1.5 text-slate-400 hover:bg-slate-200 hover:text-red-600">
          <Trash2 className="h-4 w-4" />
        </button>
      )}
    </div>
  )
}

/** The fields of one visit, used for the current version and for old versions. */
function VisitBody({ v }) {
  return (
    <dl className="space-y-2 text-sm">
      <div><dt className="text-xs text-slate-400">Patient reported</dt>
        <dd className="whitespace-pre-wrap text-slate-700">{v.reported_symptoms}</dd></div>
      <div><dt className="text-xs text-slate-400">Diagnosis</dt>
        <dd className="whitespace-pre-wrap text-slate-700">{v.diagnosis}</dd></div>
      {(v.weight_kg != null || v.sugar_value != null) && (
        <div><dt className="text-xs text-slate-400">Recorded at the visit</dt>
          <dd className="flex flex-wrap gap-2 text-slate-700">
            {v.weight_kg != null && <Badge tone="slate">Weight {v.weight_kg} kg</Badge>}
            {v.sugar_value != null && <Badge tone="slate">Sugar {v.sugar_value} mg/dL ({WHEN[v.sugar_context]})</Badge>}
          </dd></div>
      )}
      {v.medications.length > 0 && (
        <div><dt className="mb-1 text-xs text-slate-400">Medications</dt>
          <dd><ul className="space-y-1">
            {v.medications.map((m, i) => (
              <li key={i} className="flex items-center gap-2 text-slate-700">
                <Pill className="h-3.5 w-3.5 text-teal-600" />
                <span className="font-medium">{m.name}</span>
                <span className="text-slate-500">{[m.dose, m.frequency, m.duration].filter(Boolean).join(' · ')}</span>
              </li>
            ))}
          </ul></dd></div>
      )}
      {v.advice && <div><dt className="text-xs text-slate-400">Advice and precautions</dt>
        <dd className="whitespace-pre-wrap text-slate-700">{v.advice}</dd></div>}
      {v.follow_up_date && <div><dt className="text-xs text-slate-400">Follow-up</dt>
        <dd className="text-slate-700">{fmt(v.follow_up_date)}</dd></div>}
    </dl>
  )
}

export default function EpisodeList({ episodes, onResolve, onAddendum, onEdit, onFollowUp, onDeleteEntry, emptyText }) {
  const [drafts, setDrafts] = useState({})
  const [busy, setBusy] = useState(null)
  const [openHistory, setOpenHistory] = useState({})

  const saveAddendum = async (v) => {
    const text = (drafts[v.id] || '').trim()
    if (!text) return
    setBusy(v.id)
    try {
      await onAddendum(v.id, text)
      setDrafts((d) => ({ ...d, [v.id]: '' }))
    } finally {
      setBusy(null)
    }
  }

  if (episodes.length === 0) return <EmptyState icon={ClipboardList} title="Nothing here yet" text={emptyText} />

  return (
    <div className="space-y-5">
      {episodes.map((ep) => (
        <section key={ep.id} className="rounded-xl border border-slate-200">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
            <div className="flex flex-wrap items-center gap-3">
              <h3 className="text-sm font-semibold text-slate-900">{ep.title}</h3>
              <Badge tone={ep.status === 'active' ? 'amber' : 'green'}>{ep.status === 'active' ? 'Active' : 'Resolved'}</Badge>
              {ep.follow_up && (
                <Badge tone={ep.follow_up.overdue ? 'red' : 'amber'}>
                  {ep.follow_up.overdue ? 'Follow-up overdue' : 'Follow-up due'} {fmt(ep.follow_up.date)}
                </Badge>
              )}
              <span className="text-xs text-slate-400">
                Started {ep.started_on ? fmt(ep.started_on) : '-'}{ep.resolved_at && `, resolved ${fmt(ep.resolved_at)}`}
              </span>
            </div>
            <div className="flex gap-2">
              {onFollowUp && ep.status === 'active' && (
                <Button variant="secondary" onClick={() => onFollowUp(ep)}><Plus className="h-4 w-4" /> Add follow-up visit</Button>
              )}
              {onResolve && ep.status === 'active' && (
                <Button variant="secondary" onClick={() => onResolve(ep)}><CheckCircle2 className="h-4 w-4" /> Mark resolved</Button>
              )}
            </div>
          </div>

          <div className="space-y-4 p-5">
            {ep.visits.map((v) => (
              <div key={v.id} className="rounded-lg border border-slate-100 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-slate-900">
                    {fmt(v.visit_date)} · Dr. {v.doctor_name}
                    {v.doctor_specialization && <span className="font-normal text-slate-400">· {v.doctor_specialization}</span>}
                    {v.edited_at && <Badge tone="amber">Edited {fmtTime(v.edited_at)}</Badge>}
                  </p>
                  {onEdit && v.can_edit && (
                    <Button variant="secondary" onClick={() => onEdit(v, ep)}>
                      <Pencil className="h-4 w-4" /> Edit (until {fmtTime(v.edit_until)})
                    </Button>
                  )}
                </div>
                <div className="mt-2"><VisitBody v={v} /></div>

                {v.revisions.length > 0 && (
                  <div className="mt-3">
                    <button onClick={() => setOpenHistory((o) => ({ ...o, [v.id]: !o[v.id] }))}
                      className="flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline">
                      <History className="h-3.5 w-3.5" />
                      {openHistory[v.id] ? 'Hide' : 'Show'} earlier versions ({v.revisions.length})
                    </button>
                    {openHistory[v.id] && v.revisions.map((r) => (
                      <div key={r.id} className="mt-2 rounded-lg border border-dashed border-slate-300 bg-slate-50 p-3">
                        <p className="mb-2 text-xs font-medium text-slate-500">Version before the edit on {fmtTime(r.edited_at)}</p>
                        <VisitBody v={r.snapshot} />
                      </div>
                    ))}
                  </div>
                )}

                {v.addenda.map((a) => (
                  <div key={a.id} className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-slate-700">
                    <p className="flex items-center gap-1 text-xs font-medium text-amber-800">
                      <StickyNote className="h-3 w-3" /> Addendum · Dr. {a.doctor_name} · {fmt(a.created_at)}
                    </p>
                    <p className="mt-1 whitespace-pre-wrap">{a.text}</p>
                  </div>
                ))}
                {onAddendum && ep.status === 'active' && (
                  <div className="mt-3 flex gap-2">
                    <input value={drafts[v.id] || ''} maxLength={3000} aria-label="Add an addendum"
                      onChange={(e) => setDrafts((d) => ({ ...d, [v.id]: e.target.value }))}
                      placeholder="Add a correction or addition (the original stays visible)"
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20" />
                    <Button variant="secondary" onClick={() => saveAddendum(v)} loading={busy === v.id}>Add</Button>
                  </div>
                )}
              </div>
            ))}
            {ep.entries.map((e) => <EntryItem key={e.id} entry={e} onDelete={onDeleteEntry} />)}
            {ep.visits.length === 0 && ep.entries.length === 0 && (
              <p className="text-sm text-slate-400">No visits or notes in this episode yet.</p>
            )}
          </div>
        </section>
      ))}
    </div>
  )
}