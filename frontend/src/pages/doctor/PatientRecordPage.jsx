import { Link, useParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import DoctorRecord from '../../components/DoctorRecord'

export default function PatientRecordPage() {
  const { patientId } = useParams()
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Link to="/doctor/patients" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800">
        <ArrowLeft className="h-4 w-4" /> Back to patients
      </Link>
      <h1 className="text-xl font-semibold text-slate-900">Visit record (read-only)</h1>
      <DoctorRecord patientId={patientId} />
    </div>
  )
}