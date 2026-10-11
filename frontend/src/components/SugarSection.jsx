import { useCallback, useEffect, useState } from 'react'
import { ScatterChart, Scatter, Cell, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import { Droplet, Plus, Trash2 } from 'lucide-react'
import { healthAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import ConfirmDialog from './ConfirmDialog'
import { Badge, Button, Card, Field, Select } from './ui'

const CONTEXTS = {
  fasting: { label: 'Fasting', range: [70, 99] },
  before_meal: { label: 'Before a meal', range: [70, 130] },
  after_meal: { label: 'After a meal (2 h)', range: [70, 140] },
  bedtime: { label: 'Bedtime', range: [100, 140] },
}
const CONTEXT_OPTIONS = Object.entries(CONTEXTS).map(([value, c]) => ({ value, label: c.label }))
const RANGES = [{ days: 1, label: '24 h' }, { days: 7, label: '7 days' }, { days: 30, label: '30 days' }, { days: 90, label: '90 days' }]

const statusOf = (value, context) => {
  const r = CONTEXTS[context]?.range
  if (!r) return null
  return value < r[0] ? 'Low' : value > r[1] ? 'High' : 'Normal'
}
const nowLocal = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16)
const blank = () => ({ value: '', context: '', when: nowLocal() })
const fmt = (iso) => new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

export default function SugarSection({ fetchSugar, canLog = false }) {
  const toast = useToast()
  const [days, setDays] = useState(7)
  const [res, setRes] = useState(null)
  const [form, setForm] = useState(blank())
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(null)
  const [deleteBusy, setDeleteBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const { data } = await fetchSugar(days)
      setRes(data)
    } catch {
      setRes((r) => r ?? { latest: null, readings: [] })
    }
  }, [fetchSugar, days])

  useEffect(() => {
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [load])

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      await healthAPI.logSugar({
        value: Number(form.value), context: form.context, recorded_at: new Date(form.when).toISOString(),
      })
      toast.success('Blood sugar saved')
      setForm(blank())
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const confirmDelete = async () => {
    setDeleteBusy(true)
    try {
      await healthAPI.deleteSugar(deleting.id)
      toast.success('Reading deleted')
      setDeleting(null)
      load()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setDeleteBusy(false)
    }
  }

  const latest = res?.latest
  const latestStatus = latest && statusOf(latest.value, latest.context)
  const points = (res?.readings || []).map((r) => ({
    ts: new Date(r.recorded_at).getTime(), value: r.value, context: r.context,
    status: statusOf(r.value, r.context),
  }))
  const to = Date.now()
  const from = to - days * 86400000

  return (
    <Card
      title="Blood sugar"
      action={
        <div className="flex gap-1 rounded-lg bg-slate-100 p-1">
          {RANGES.map((r) => (
            <button key={r.days} onClick={() => setDays(r.days)}
              className={`rounded-md px-3 py-1 text-sm font-medium transition ${
                days === r.days ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}>
              {r.label}
            </button>
          ))}
        </div>
      }>
      <div className="space-y-6">
        <div className="flex items-center gap-4">
          <div className="rounded-lg bg-violet-50 p-3 text-violet-700"><Droplet className="h-6 w-6" /></div>
          {latest ? (
            <div>
              <p className="text-2xl font-semibold text-slate-900">
                {latest.value} <span className="text-sm font-normal text-slate-400">mg/dL</span>
                {latestStatus && <span className="ml-3 align-middle">
                  <Badge tone={latestStatus === 'Normal' ? 'green' : 'amber'}>{latestStatus}</Badge></span>}
              </p>
              <p className="text-xs text-slate-500">
                {CONTEXTS[latest.context]?.label || 'Reading'} · {fmt(latest.recorded_at)}
              </p>
            </div>
          ) : (
            <p className="text-sm text-slate-500">
              {canLog ? 'No readings yet. Log your first one below.' : 'This patient has not logged blood sugar yet.'}
            </p>
          )}
        </div>

        {canLog && (
          <form onSubmit={submit} className="grid gap-3 rounded-lg bg-slate-50 p-4 sm:grid-cols-[1fr_1fr_1.2fr_auto] sm:items-end">
            <Field id="sugar" label="Blood sugar (mg/dL)" type="number" min="20" max="600" step="1"
              value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} required />
            <Select id="sugar-ctx" label="When" options={CONTEXT_OPTIONS} placeholder="Select"
              value={form.context} onChange={(e) => setForm({ ...form, context: e.target.value })} required />
            <Field id="sugar-when" label="Date and time" type="datetime-local" max={nowLocal()}
              value={form.when} onChange={(e) => setForm({ ...form, when: e.target.value })} required />
            <Button type="submit" loading={saving}><Plus className="h-4 w-4" /> Log</Button>
          </form>
        )}

        <div className={points.length ? 'h-64' : ''}>
          {points.length === 0 ? (
            <p className="py-2 text-center text-sm text-slate-400">No readings in this period.</p>
          ) : (
            <ResponsiveContainer>
              <ScatterChart margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" dataKey="ts" domain={[from, to]} scale="time"
                  tickFormatter={(t) => days === 1
                    ? new Date(t).toLocaleTimeString([], { hour: 'numeric' })
                    : new Date(t).toLocaleDateString([], { month: 'short', day: 'numeric' })}
                  tick={{ fontSize: 12, fill: '#64748b' }} />
                <YAxis type="number" dataKey="value" domain={['dataMin - 10', 'dataMax + 10']}
                  tick={{ fontSize: 12, fill: '#64748b' }} width={48} />
                <Tooltip cursor={{ strokeDasharray: '3 3' }} content={({ active, payload }) => {
                  if (!active || !payload?.length) return null
                  const p = payload[0].payload
                  return (
                    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow">
                      <p className="font-semibold text-slate-900">{p.value} mg/dL</p>
                      <p className="text-slate-500">{CONTEXTS[p.context]?.label} · {fmt(new Date(p.ts).toISOString())}</p>
                    </div>
                  )
                }} />
                <Scatter data={points} fill="#0d9488" isAnimationActive={false}>
                  {points.map((p, i) => <Cell key={i} fill={p.status === 'Normal' ? '#0d9488' : '#d97706'} />)}
                </Scatter>
              </ScatterChart>
            </ResponsiveContainer>
          )}
        </div>

        {points.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-400">
                <tr><th className="py-2 font-medium">Date</th><th className="font-medium">Reading</th>
                  <th className="font-medium">When</th><th className="font-medium">Status</th>{canLog && <th />}</tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {res.readings.slice(0, 10).map((r) => {
                  const s = statusOf(r.value, r.context)
                  return (
                    <tr key={r.id}>
                      <td className="py-2 text-slate-600">{fmt(r.recorded_at)}</td>
                      <td className="font-medium text-slate-900">{r.value} mg/dL</td>
                      <td className="text-slate-600">
                        {CONTEXTS[r.context]?.label}{r.source === 'clinic' && ' (clinic)'}
                      </td>
                      <td>{s && <Badge tone={s === 'Normal' ? 'green' : 'amber'}>{s}</Badge>}</td>
                      {canLog && (
                        <td className="text-right">
                          {r.source !== 'clinic' && (
                            <button onClick={() => setDeleting(r)} aria-label="Delete reading"
                              className="rounded p-1.5 text-slate-400 hover:bg-slate-100 hover:text-red-600">
                              <Trash2 className="h-4 w-4" />
                            </button>
                          )}
                        </td>
                      )}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        <p className="text-xs text-slate-400">
          Typical ranges depend on timing (fasting 70–99, after a meal under 140 mg/dL). They are a general guide, not a diagnosis.
        </p>
      </div>

      <ConfirmDialog open={!!deleting} title="Delete this reading?"
        message="This removes the reading from your history."
        confirmText="Delete" loading={deleteBusy} onConfirm={confirmDelete} onCancel={() => setDeleting(null)} />
    </Card>
  )
}