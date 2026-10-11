import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { recordAPI } from '../api'
import { Avatar, Card } from './ui'

export default function FormerPatientsCard() {
  const [list, setList] = useState([])
  useEffect(() => { recordAPI.formerPatients().then((r) => setList(r.data)).catch(() => {}) }, [])
  if (list.length === 0) return null
  return (
    <Card title="Former patients (read-only)">
      <p className="mb-3 text-sm text-slate-500">
        These patients are no longer on your list. You can still read your own notes for episodes that are still active.
      </p>
      <ul className="divide-y divide-slate-100">
        {list.map((p) => (
          <li key={p.patient_id} className="flex items-center justify-between py-3">
            <div className="flex items-center gap-3"><Avatar name={p.full_name} /><p className="text-sm font-medium text-slate-900">{p.full_name}</p></div>
            <Link to={`/doctor/patients/${p.patient_id}/record`} className="text-sm font-medium text-teal-700 hover:underline">View my notes</Link>
          </li>
        ))}
      </ul>
    </Card>
  )
}