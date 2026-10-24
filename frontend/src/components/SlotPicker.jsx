import { useEffect, useState } from 'react'

const isoDay = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)

export const t12 = (t) => {
  const [h, m] = t.split(':').map(Number)
  return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`
}
export const dayLabel = (iso) =>
  new Date(iso + 'T00:00:00').toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' })

const sameHospital = (a, b) => (a ?? null) === (b ?? null)

/** Pick a date, then one of the open slots. Give it a `key` that changes with the doctor or location. */
export default function SlotPicker({ fetchSlots, value, onChange, onInfo }) {
  const [date, setDate] = useState('')
  const [info, setInfo] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!date) { setInfo(null); onInfo?.(null); return }
    let alive = true
    setLoading(true)
    fetchSlots(date)
      .then((r) => { if (alive) { setInfo(r.data); onInfo?.(r.data) } })
      .catch((e) => {
        if (!alive) return
        const failed = { slots: [], message: e.response?.data?.error || 'Could not load times' }
        setInfo(failed)
        onInfo?.(failed)
      })
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, fetchSlots])

  const changeDate = (e) => { setDate(e.target.value); onChange(null) }
  const open = info?.slots.filter((s) => s.available).length

  const groups = []
  info?.slots.forEach((s) => {
    let g = groups.find((x) => sameHospital(x.id, s.hospital_id))
    if (!g) { g = { id: s.hospital_id, name: s.hospital_name, slots: [] }; groups.push(g) }
    g.slots.push(s)
  })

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
          <div className="space-y-3">
            <p className="text-sm font-medium text-slate-700">
              Time {open === 0 && <span className="font-normal text-amber-700">· no free times on this day</span>}
            </p>
            {groups.map((g) => (
              <div key={String(g.id)}>
                {g.name && <p className="mb-1.5 text-xs font-medium text-slate-500">Location: {g.name}</p>}
                <div className="flex flex-wrap gap-2">
                  {g.slots.map((s) => {
                    const selected = value?.date === date && value?.time === s.time && sameHospital(value?.hospital_id, s.hospital_id)
                    return (
                      <button key={`${s.hospital_id}-${s.time}`} type="button" disabled={!s.available} aria-pressed={selected}
                        title={s.booked_by ? `Booked: ${s.booked_by}` : undefined}
                        onClick={() => onChange({ date, time: s.time, hospital_id: s.hospital_id })}
                        className={`rounded-lg border px-3 py-1.5 text-sm transition ${
                          selected ? 'border-teal-600 bg-teal-600 text-white'
                            : s.available ? 'border-slate-300 bg-white text-slate-700 hover:border-teal-500'
                              : 'cursor-not-allowed border-slate-100 bg-slate-50 text-slate-300'}`}>
                        <span className={s.available ? '' : 'line-through'}>{t12(s.time)}</span>
                        {s.booked_by && <span className="block text-[10px] leading-tight text-slate-500">{s.booked_by.split(' ')[0]}</span>}
                      </button>
                    )
                  })}
                </div>
              </div>
            ))}
          </div>
        ))}
    </div>
  )
}