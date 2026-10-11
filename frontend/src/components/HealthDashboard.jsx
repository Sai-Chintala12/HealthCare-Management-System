import { useEffect, useState } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, ReferenceArea, Legend } from 'recharts'
import { Activity } from 'lucide-react'
import { getErrorMessage } from '../api'
import { Badge, Card, EmptyState } from './ui'
import { CARDS, RANGES, displayValue, statusOf } from '../lib/metrics'

const POLL_MS = 5000

export default function HealthDashboard({ fetchLatest, fetchSeries, emptyText }) {
  const [latest, setLatest] = useState(null)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState('heartbeat')
  const [days, setDays] = useState(0)
  const [points, setPoints] = useState([])
  const [chartLoading, setChartLoading] = useState(true)

  // Latest values: refresh every 5 seconds
  useEffect(() => {
    let alive = true
    const load = async () => {
      try {
        const { data } = await fetchLatest()
        if (alive) { setLatest(data); setError('') }
      } catch (e) {
        if (alive) setError(getErrorMessage(e))
      }
    }
    load()
    const id = setInterval(load, POLL_MS)
    return () => { alive = false; clearInterval(id) }
  }, [fetchLatest])

  const card = CARDS.find((c) => c.key === selected)

  // Chart: live view refreshes every 5 s, other ranges every minute
  useEffect(() => {
    let alive = true
    setChartLoading(true)
    setPoints([])
    const keys = card.series || [card.key]
    const load = async () => {
      try {
        const results = await Promise.all(keys.map((k) => fetchSeries(k, days)))
        if (!alive) return
        const merged = new Map()
        results.forEach((res, i) => res.data.forEach((p) => {
          const row = merged.get(p.t) || { t: p.t }
          row[`v${i}`] = p.value
          merged.set(p.t, row)
        }))
        setPoints([...merged.values()].sort((a, b) => new Date(a.t) - new Date(b.t)))
      } catch { /* the cards already show connection errors */ }
      finally { if (alive) setChartLoading(false) }
    }
    load()
    const id = setInterval(load, days === 0 ? POLL_MS : 60000)
    return () => { alive = false; clearInterval(id) }
  }, [card, days, fetchSeries])

  const tickLabel = (t) => {
    const d = new Date(t)
    if (days === 0) return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', second: '2-digit' })
    if (days === 1) return d.toLocaleTimeString([], { hour: 'numeric' })
    return d.toLocaleDateString([], { month: 'short', day: 'numeric' })
  }

  if (error && !latest) {
    return <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
  }
  if (!latest) return <p className="text-sm text-slate-400">Loading…</p>
  if (Object.keys(latest.metrics).length === 0) {
    return <Card><EmptyState icon={Activity} title="No health data yet" text={emptyText} /></Card>
  }

  const lastUpdate = latest.last_update ? new Date(latest.last_update) : null
  const isLive = lastUpdate && Date.now() - lastUpdate.getTime() < 60000
  const seriesNames = card.seriesLabels || [card.label]
  const seriesColors = card.series ? ['#e11d48', '#2563eb'] : [card.color]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <span className={`h-2.5 w-2.5 rounded-full ${isLive ? 'animate-pulse bg-emerald-500' : 'bg-slate-300'}`} />
          {isLive ? 'Live. Updating automatically' : 'Device offline. Showing the last readings'}
          {lastUpdate && <span className="text-slate-400">· {lastUpdate.toLocaleTimeString()}</span>}
        </div>
        <div className="flex gap-1 rounded-lg bg-slate-100 p-1">
          {RANGES.map((r) => (
            <button key={r.days} onClick={() => setDays(r.days)}
              className={`rounded-md px-3 py-1 text-sm font-medium transition ${
                days === r.days ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}>
              {r.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {CARDS.map((c) => {
          const value = displayValue(c, latest.metrics)
          const status = statusOf(c, latest.metrics)
          const Icon = c.icon
          const body = (
            <>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm text-slate-500">
                  <Icon className="h-4 w-4" style={{ color: c.color }} /> {c.label}
                </div>
                {status && <Badge tone={status === 'Normal' ? 'green' : 'amber'}>{status}</Badge>}
              </div>
              <p className="mt-3 text-2xl font-semibold text-slate-900">
                {value ?? '—'}
                {value && !c.timeOnly && c.unit && <span className="ml-1 text-sm font-normal text-slate-400">{c.unit}</span>}
              </p>
              {c.rangeText && <p className="mt-1 text-xs text-slate-400">{c.rangeText}</p>}
            </>
          )
          if (c.timeOnly) {
            return <div key={c.key} className="rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm">{body}</div>
          }
          return (
            <button key={c.key} onClick={() => setSelected(c.key)}
              className={`rounded-xl border bg-white p-5 text-left shadow-sm transition hover:border-teal-300 ${
                selected === c.key ? 'border-teal-600 ring-2 ring-teal-600/20' : 'border-slate-200'}`}>
              {body}
            </button>
          )
        })}
      </div>

      <Card title={`${card.label} · ${RANGES.find((r) => r.days === days).label}`}>
        <div className="h-72">
          {chartLoading ? (
            <p className="pt-28 text-center text-sm text-slate-400">Loading…</p>
          ) : points.length === 0 ? (
            <p className="pt-28 text-center text-sm text-slate-400">No readings in this period.</p>
          ) : (
            <ResponsiveContainer>
              <LineChart data={points}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                {card.range && !card.series && (
                  <ReferenceArea y1={card.range[0]} y2={card.range[1]} fill="#0d9488" fillOpacity={0.07} ifOverflow="hidden" />
                )}
                <XAxis dataKey="t" tickFormatter={tickLabel} tick={{ fontSize: 12, fill: '#64748b' }} minTickGap={40} />
                <YAxis domain={['auto', 'auto']} tick={{ fontSize: 12, fill: '#64748b' }} width={48} />
                <Tooltip labelFormatter={tickLabel} allowEscapeViewBox={{ x: false, y: false }}
                  isAnimationActive={false} wrapperStyle={{ outline: 'none' }} />
                {card.series && <Legend />}
                {seriesNames.map((name, i) => (
                  <Line key={name} type="monotone" dataKey={`v${i}`} name={name} stroke={seriesColors[i]}
                    strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                ))}
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
        {card.range && <p className="mt-2 text-xs text-slate-400">The shaded band is the typical healthy range. It is a general guide, not a diagnosis.</p>}
      </Card>
    </div>
  )
}