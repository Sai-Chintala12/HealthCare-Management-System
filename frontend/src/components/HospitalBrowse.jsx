import { useCallback, useEffect, useState } from 'react'
import { Building2, ChevronLeft, Search, Send } from 'lucide-react'
import { locationAPI, patientAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import { Avatar, Badge, Button, EmptyState, Field } from './ui'

const STATUS = { pending: ['amber', 'Request pending'], accepted: ['green', 'Your doctor'] }
const place = (h) => [h.address, h.city, h.state].filter(Boolean).join(', ') || 'Address not provided'

export default function HospitalBrowse({ onChanged }) {
  const toast = useToast()
  const [form, setForm] = useState({ q: '', area: '' })
  const [applied, setApplied] = useState({ q: '', area: '' })
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [open, setOpen] = useState(null)
  const [detail, setDetail] = useState(null)
  const [spec, setSpec] = useState('')
  const [busy, setBusy] = useState(null)

  useEffect(() => {
    let alive = true
    setData(null)
    locationAPI.hospitals({ q: applied.q || undefined, area: applied.area || undefined, page })
      .then((r) => alive && setData(r.data))
      .catch((e) => { if (alive) { toast.error(getErrorMessage(e)); setData({ items: [], total: 0, page: 1, pages: 1 }) } })
    return () => { alive = false }
  }, [applied, page, toast])

  const loadDoctors = useCallback(async () => {
    if (!open) return
    try {
      const { data } = await locationAPI.hospitalDoctors(open, spec)
      setDetail(data)
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }, [open, spec, toast])

  useEffect(() => { loadDoctors() }, [loadDoctors])

  const search = (e) => { e.preventDefault(); setPage(1); setApplied(form) }
  const goTo = (id) => { setOpen(id); setDetail(null); setSpec('') }

  const request = async (d) => {
    setBusy(d.doctor_id)
    try {
      await patientAPI.sendRequest({ doctor_id: d.doctor_id, message: '' })
      toast.success(`Request sent to Dr. ${d.full_name}`)
      loadDoctors()
      onChanged?.()
    } catch (e) {
      toast.error(getErrorMessage(e))
    } finally {
      setBusy(null)
    }
  }

  if (open) {
    return (
      <div className="space-y-4">
        <button onClick={() => { setOpen(null); setDetail(null) }}
          className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
          <ChevronLeft className="h-4 w-4" /> Back to results
        </button>
        {!detail ? <p className="text-sm text-slate-400">Loading…</p> : (
          <>
            <div>
              <p className="text-base font-semibold text-slate-900">{detail.hospital.name}</p>
              <p className="text-xs text-slate-500">{place(detail.hospital)}</p>
            </div>
            <Field id="hb-spec" label="Specialty" placeholder="e.g. Cardiology" value={spec}
              onChange={(e) => setSpec(e.target.value)} />
            {detail.doctors.length === 0 ? <p className="text-sm text-slate-400">No doctors match.</p> : (
              <ul className="divide-y divide-slate-100">
                {detail.doctors.map((d) => {
                  const st = d.relationship_status && STATUS[d.relationship_status]
                  return (
                    <li key={d.doctor_id} className="py-3">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-center gap-3">
                          <Avatar name={d.full_name} />
                          <div>
                            <p className="text-sm font-medium text-slate-900">Dr. {d.full_name}</p>
                            <p className="text-xs text-slate-500">
                              {[d.specialization, d.years_of_experience != null && `${d.years_of_experience} yrs`, d.qualifications].filter(Boolean).join(' · ')}
                            </p>
                          </div>
                        </div>
                        {st ? <Badge tone={st[0]}>{st[1]}</Badge> : (
                          <Button variant="secondary" loading={busy === d.doctor_id} onClick={() => request(d)}>
                            <Send className="h-4 w-4" /> Request
                          </Button>
                        )}
                      </div>
                      {d.also_at.length > 0 && (
                        <p className="mt-2 pl-[52px] text-xs text-slate-500">
                          Also works at{' '}
                          {d.also_at.map((o, i) => (
                            <span key={o.id}>
                              {i > 0 && ', '}
                              <button className="font-medium text-teal-700 hover:underline" onClick={() => goTo(o.id)}>{o.name}</button>
                            </span>
                          ))}
                        </p>
                      )}
                    </li>
                  )
                })}
              </ul>
            )}
            <p className="text-xs text-slate-400">
              Booking opens once the doctor accepts you. You then see only the slots of the hospital you booked at.
            </p>
          </>
        )}
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <form onSubmit={search} className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <Field id="hb-q" label="Hospital name" placeholder="e.g. City" value={form.q}
          onChange={(e) => setForm({ ...form, q: e.target.value })} />
        <Field id="hb-area" label="City, state or area" placeholder="e.g. Cincinnati" value={form.area}
          onChange={(e) => setForm({ ...form, area: e.target.value })} />
        <Button type="submit"><Search className="h-4 w-4" /> Search</Button>
      </form>

      {data === null ? <p className="text-sm text-slate-400">Loading…</p>
        : data.items.length === 0 ? (
          <EmptyState icon={Building2} title="No hospitals found" text="Try a different name or area." />
        ) : (
          <>
            <ul className="divide-y divide-slate-100">
              {data.items.map((h) => (
                <li key={h.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div>
                    <p className="text-sm font-medium text-slate-900">
                      {h.name} {h.is_clinic && <Badge tone="slate">Clinic</Badge>}
                    </p>
                    <p className="text-xs text-slate-500">{place(h)}{h.phone && ` · ${h.phone}`}</p>
                  </div>
                  <Button variant="secondary" onClick={() => goTo(h.id)}>{h.doctors} doctor{h.doctors === 1 ? '' : 's'}</Button>
                </li>
              ))}
            </ul>
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>{data.total} hospital{data.total === 1 ? '' : 's'}</span>
              {data.pages > 1 && (
                <span className="flex items-center gap-2">
                  <Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
                  Page {data.page} of {data.pages}
                  <Button variant="secondary" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Next</Button>
                </span>
              )}
            </div>
          </>
        )}
    </div>
  )
}