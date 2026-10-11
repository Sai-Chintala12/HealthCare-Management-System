import { useEffect, useState } from 'react'
import { documentAPI, patientAPI } from '../../api'
import DocumentsPanel from '../../components/DocumentsPanel'

const actions = {
  list: documentAPI.list,
  upload: documentAPI.upload,
  file: documentAPI.file,
  remove: documentAPI.remove,
  share: documentAPI.share,
}

export default function Documents() {
  const [doctors, setDoctors] = useState([])

  useEffect(() => {
    patientAPI.getMyDoctors()
      .then((res) => setDoctors(res.data.map((m) => ({ id: m.doctor.doctor_id, name: m.doctor.full_name }))))
      .catch(() => {})
  }, [])

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Medical documents</h1>
        <p className="text-sm text-slate-500">
          Your documents are private. You choose which doctor can see each one, and you can change it at any time.
        </p>
      </div>
      <DocumentsPanel actions={actions} doctors={doctors}
        hint="Documents uploaded by a doctor are visible to you and that doctor. You can share them with others." />
    </div>
  )
}