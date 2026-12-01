import { useEffect, useMemo, useState } from 'react'
import { aiAPI, doctorAPI } from '../../api'
import AiChat from '../../components/AiChat'
import { Card, Select } from '../../components/ui'

export default function Assistant() {
  const [patients, setPatients] = useState([])
  const [pid, setPid] = useState('')

  useEffect(() => {
    doctorAPI.getPatients().then((r) => setPatients(r.data.map((p) => ({ value: String(p.patient_id), label: p.full_name })))).catch(() => {})
  }, [])

  const api = useMemo(() => pid ? ({
    history: () => aiAPI.doctorHistory(pid),
    clear: () => aiAPI.doctorClear(pid),
    send: (p) => aiAPI.doctorChat(pid, p),
  }) : null, [pid])

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">AI assistant</h1>
        <p className="text-sm text-slate-500">
          Choose a patient. The assistant sees only what you are allowed to see for that patient.
        </p>
      </div>
      <Card>
        <Select id="ai-pat" label="Patient" placeholder="Choose a patient" options={patients} value={pid}
          onChange={(e) => setPid(e.target.value)} />
      </Card>
      {api && <AiChat key={pid} api={api} doctor />}
    </div>
  )
}