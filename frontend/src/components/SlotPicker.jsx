import { useEffect, useState } from 'react'

const isoDay = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)

export const t12 = (t) => {
  const [h, m] = t.split(':').map(Number)
  return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`
}
export const dayLabel = (iso) =>
  new Date(iso + 'T00:00:00').toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' })

/** Pick a date, then one of that doctor's open slots. Give it a `key` that changes with the doctor. */
export default function SlotPicker({ fetchSlots, value, onChange }) {
  const [date, setDate] = useState('')
  const [info, setInfo] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!date) { setInfo(null); return }
    let alive = true
    setLoading(true)
    fetchSlots(date)
      .then((r) => alive && setInfo(r.data))
      .catch((e) => alive && setInfo({ slots: [], message: e.response?.data?.error || 'Could not load times' }))
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [date, fetchSlots])

  const changeDate = (e) => { setDate(e.target.value); onChange(null) }
  const open = info?.slots.filter((s) => s.available).length

  return (
    <div className="space-y-3">
      <div>
        <label htmlFor="slot-date" className="mb-1.5 block text-sm font-medium text-slate-700">Preferred date</label>
        <input id="slot-date" type="date" value={date} onChange={changeDate} required
          min={isoDay(new Date())} max={isoDay(new Date(Date.now() + 60 * 86400000))}
          className="w-full max-w-xs rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20" />
      </div>
      {date && (loading ? <p className="text-sm text-slate-400">Loading times…</p>
        : info?.message ? <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">{info.message}. Try another date.</p>
        : info && (
          <div>
            <p className="mb-2 text-sm font-medium text-slate-700">
              Time {open === 0 && <span className="font-normal text-amber-700">· no free times on this day</span>}
            </p>
            <div className="flex flex-wrap gap-2">
              {info.slots.map((s) => {
                const selected = value?.time === s.time && value?.date === date
                return (
                  <button key={s.time} type="button" disabled={!s.available} aria-pressed={selected}
                    onClick={() => onChange({ date, time: s.time })}
                    className={`rounded-lg border px-3 py-1.5 text-sm transition ${
                      selected ? 'border-teal-600 bg-teal-600 text-white'
                        : s.available ? 'border-slate-300 bg-white text-slate-700 hover:border-teal-500'
                          : 'cursor-not-allowed border-slate-100 bg-slate-50 text-slate-300 line-through'}`}>
                    {t12(s.time)}
                  </button>
                )
              })}
            </div>
          </div>
        ))}
    </div>
  )
}