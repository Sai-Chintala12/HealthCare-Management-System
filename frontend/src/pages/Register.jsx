import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { User, Stethoscope } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { getErrorMessage } from '../api'
import { checkPassword } from '../lib/password'
import AuthShell from '../components/AuthShell'
import PasswordInput from '../components/PasswordInput'
import { Button, Field, Select } from '../components/ui'

const BLOOD_GROUPS = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']
const GENDERS = [
  { value: 'male', label: 'Male' },
  { value: 'female', label: 'Female' },
  { value: 'other', label: 'Other' },
]

const initial = {
  role: 'patient', full_name: '', email: '', phone: '', password: '', confirmPassword: '',
  date_of_birth: '', gender: '', blood_group: '',
  specialization: '', license_number: '', location: '', years_of_experience: '', qualifications: '',
  hospital_code: '',
}

export default function Register() {
  const [form, setForm] = useState(initial)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { register } = useAuth()
  const navigate = useNavigate()
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const isDoctor = form.role === 'doctor'

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    const { problems } = checkPassword(form.password, { email: form.email, name: form.full_name })
    if (problems.length) return setError(problems[0] + '.')
    if (form.password !== form.confirmPassword) return setError('Passwords do not match.')

    const { confirmPassword: _confirmPassword, ...payload } = form
    setLoading(true)
    try {
      await register(payload)
      navigate('/login', { state: { registered: true } })
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  const roles = [
    { value: 'patient', label: 'Patient', icon: User },
    { value: 'doctor', label: 'Doctor', icon: Stethoscope },
  ]

  return (
    <AuthShell title="Create your account" subtitle="Choose your role to get started">
      <form onSubmit={submit} className="space-y-5">
        {error && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        <div className="grid grid-cols-2 gap-3">
          {roles.map(({ value, label, icon: Icon }) => (
            <button key={value} type="button" onClick={() => setForm({ ...form, role: value })}
              className={`flex items-center justify-center gap-2 rounded-lg border px-4 py-3 text-sm font-medium transition ${
                form.role === value
                  ? 'border-teal-600 bg-teal-50 text-teal-800'
                  : 'border-slate-300 text-slate-600 hover:bg-slate-50'}`}>
              <Icon className="h-4 w-4" /> {label}
            </button>
          ))}
        </div>

        <Field id="full_name" label="Full name" autoComplete="name" value={form.full_name} onChange={set('full_name')} required />
        <Field id="email" label="Email" type="email" autoComplete="email" value={form.email} onChange={set('email')} required />
        <Field id="phone" label="Phone (optional)" type="tel" autoComplete="tel" value={form.phone} onChange={set('phone')} />

        {isDoctor ? (
          <>
            <Field id="specialization" label="Specialization" placeholder="e.g. Cardiology"
              value={form.specialization} onChange={set('specialization')} />
            <Field id="license_number" label="License number" value={form.license_number} onChange={set('license_number')} />
            <div className="grid grid-cols-2 gap-3">
              <Field id="years" label="Years of experience" type="number" min="0"
                value={form.years_of_experience} onChange={set('years_of_experience')} />
              <Field id="location" label="Location" placeholder="Clinic / hospital"
                value={form.location} onChange={set('location')} />
            </div>
            <Field id="qualifications" label="Qualifications" placeholder="e.g. MD, Board Certified"
              value={form.qualifications} onChange={set('qualifications')} />
            <Field id="hospital_code" label="Hospital code (optional)" placeholder="e.g. K7M2-9QXD" maxLength={12}
              value={form.hospital_code} onChange={set('hospital_code')} />
          </>
        ) : (
          <>
            <Field id="dob" label="Date of birth" type="date" value={form.date_of_birth} onChange={set('date_of_birth')} />
            <div className="grid grid-cols-2 gap-3">
              <Select id="gender" label="Gender" options={GENDERS} value={form.gender} onChange={set('gender')} />
              <Select id="blood" label="Blood group" options={BLOOD_GROUPS} value={form.blood_group} onChange={set('blood_group')} />
            </div>
          </>
        )}

        <PasswordInput id="password" label="Password" meter placeholder="At least 10 characters"
          context={{ email: form.email, name: form.full_name }} value={form.password} onChange={set('password')} />
        <PasswordInput id="confirmPassword" label="Confirm password" value={form.confirmPassword} onChange={set('confirmPassword')} />

        <Button type="submit" loading={loading} className="w-full">Create account</Button>
        <p className="text-xs text-slate-400">We will email you a link to confirm your address before you can sign in.</p>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        Already registered?{' '}
        <Link to="/login" className="font-medium text-teal-700 hover:underline">Sign in</Link>
      </p>
    </AuthShell>
  )
}