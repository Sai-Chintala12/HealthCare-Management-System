import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle } from 'lucide-react'
import { authAPI, getErrorMessage } from '../../api'
import { checkPassword } from '../../lib/password'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../components/Toast'
import PasswordInput from '../../components/PasswordInput'
import { Button, Card, Field, Select, TextArea } from '../../components/ui'
import NotificationPrefs from '../../components/NotificationPrefs'

const GENDERS = [{ value: 'male', label: 'Male' }, { value: 'female', label: 'Female' }, { value: 'other', label: 'Other' }]
const BLOOD = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']
const orEmpty = (x) => (x == null ? '' : String(x))
const Alert = ({ children }) => (
  <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{children}</div>
)

const toForm = (u) => ({
  full_name: orEmpty(u.full_name), phone: orEmpty(u.phone),
  date_of_birth: orEmpty(u.date_of_birth), gender: orEmpty(u.gender), blood_group: orEmpty(u.blood_group),
  height_cm: orEmpty(u.height_cm), weight_kg: orEmpty(u.weight_kg),
  specialization: orEmpty(u.specialization), license_number: orEmpty(u.license_number),
  years_of_experience: orEmpty(u.years_of_experience), location: orEmpty(u.location),
  qualifications: orEmpty(u.qualifications), availability: orEmpty(u.availability), bio: orEmpty(u.bio),
})

function ProfileCard() {
  const { user, updateUser } = useAuth()
  const toast = useToast()
  const [form, setForm] = useState(toForm(user))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  useEffect(() => {
    authAPI.me().then((r) => { updateUser(r.data); setForm(toForm(r.data)) }).catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const save = async (e) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      const { data } = await authAPI.updateProfile(form)
      updateUser(data)
      toast.success('Profile saved')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Profile">
      <form onSubmit={save} className="space-y-4">
        {error && <Alert>{error}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="p-name" label="Full name" maxLength={120} value={form.full_name} onChange={set('full_name')} required />
          <Field id="p-phone" label="Phone" type="tel" maxLength={30} value={form.phone} onChange={set('phone')} />
        </div>
        <div>
          <p className="mb-1.5 text-sm font-medium text-slate-700">Email</p>
          <p className="text-sm text-slate-600">{user.email} <span className="text-xs text-slate-400">(cannot be changed here)</span></p>
        </div>

        {user.role === 'patient' && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="p-dob" label="Date of birth" type="date" value={form.date_of_birth} onChange={set('date_of_birth')} />
            <Select id="p-gender" label="Gender" options={GENDERS} value={form.gender} onChange={set('gender')} />
            <Select id="p-blood" label="Blood group" options={BLOOD} value={form.blood_group} onChange={set('blood_group')} />
            <div className="grid grid-cols-2 gap-3">
              <Field id="p-h" label="Height (cm)" type="number" step="0.1" value={form.height_cm} onChange={set('height_cm')} />
              <Field id="p-w" label="Weight (kg)" type="number" step="0.1" value={form.weight_kg} onChange={set('weight_kg')} />
            </div>
          </div>
        )}

        {user.role === 'doctor' && (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="d-spec" label="Specialization" maxLength={120} value={form.specialization} onChange={set('specialization')} />
              <Field id="d-lic" label="License number" maxLength={60} value={form.license_number} onChange={set('license_number')} />
              <Field id="d-years" label="Years of experience" type="number" min="0" value={form.years_of_experience} onChange={set('years_of_experience')} />
              <Field id="d-loc" label="Location" maxLength={255} value={form.location} onChange={set('location')} />
            </div>
            <Field id="d-qual" label="Qualifications" maxLength={255} value={form.qualifications} onChange={set('qualifications')} />
            <Field id="d-avail" label="Availability (shown as a note)" maxLength={255} value={form.availability} onChange={set('availability')} />
            <TextArea id="d-bio" label="About you" maxLength={2000} value={form.bio} onChange={set('bio')} />
          </div>
        )}
        <Button type="submit" loading={busy}>Save profile</Button>
      </form>
    </Card>
  )
}

function PasswordCard() {
  const { user } = useAuth()
  const toast = useToast()
  const [form, setForm] = useState({ current: '', next: '', again: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    const { problems } = checkPassword(form.next, { email: user.email, name: user.full_name })
    if (problems.length) return setError(problems[0] + '.')
    if (form.next !== form.again) return setError('The new passwords do not match.')
    setBusy(true)
    try {
      const { data } = await authAPI.changePassword(form.current, form.next)
      localStorage.setItem('token', data.token)      // this device stays signed in
      toast.success(data.message)
      setForm({ current: '', next: '', again: '' })
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Change password">
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert>{error}</Alert>}
        <PasswordInput id="cur" label="Current password" autoComplete="current-password" value={form.current} onChange={set('current')} />
        <PasswordInput id="new" label="New password" meter context={{ email: user.email, name: user.full_name }}
          value={form.next} onChange={set('next')} />
        <PasswordInput id="again" label="Repeat the new password" value={form.again} onChange={set('again')} />
        <p className="text-xs text-slate-400">Changing your password signs you out on every other device.</p>
        <Button type="submit" loading={busy}>Update password</Button>
      </form>
    </Card>
  )
}

function DeleteCard() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const isPatient = user.role === 'patient'

  if (!['patient', 'doctor'].includes(user.role)) return null

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await authAPI.deleteRequest(password, confirm)
      logout()
      navigate('/login', { replace: true })
    } catch (err) {
      setError(getErrorMessage(err))
      setBusy(false)
    }
  }

  return (
    <Card title="Delete my account">
      {!open ? (
        <div className="space-y-3">
          <p className="text-sm text-slate-600">
            Deleting your account starts a 14-day countdown. If you sign in during that time, the deletion is cancelled.
          </p>
          <Button variant="danger" onClick={() => setOpen(true)}>Delete my account</Button>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <div className="flex gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            {isPatient ? (
              <ul className="list-disc space-y-1 pl-4">
                <li>Your health readings, devices, documents, entries and sharing settings are permanently erased.</li>
                <li>Your name, email, phone and profile are removed. Doctors see "Deleted patient".</li>
                <li>Visit notes your doctors wrote stay in their clinical records, as medical record rules usually require.</li>
                <li>Future appointments are cancelled. Download your record book first if you want a copy.</li>
              </ul>
            ) : (
              <ul className="list-disc space-y-1 pl-4">
                <li>You leave every hospital, your schedule is removed and future appointments are cancelled.</li>
                <li>Visits you wrote stay in patients' records, marked "(former doctor)".</li>
                <li>Your email, phone and license details are removed.</li>
              </ul>
            )}
          </div>
          {error && <Alert>{error}</Alert>}
          <PasswordInput id="del-pw" label="Your password" autoComplete="current-password" value={password}
            onChange={(e) => setPassword(e.target.value)} />
          <Field id="del-confirm" label='Type DELETE to confirm' value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
          <div className="flex gap-2">
            <Button type="submit" variant="danger" loading={busy} disabled={confirm !== 'DELETE'}>Schedule deletion</Button>
            <Button type="button" variant="secondary" onClick={() => { setOpen(false); setError('') }}>Cancel</Button>
          </div>
        </form>
      )}
    </Card>
  )
}

export default function Settings() {
  const { user } = useAuth()
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Settings</h1>
      <ProfileCard />
      {['patient', 'doctor'].includes(user.role) && <NotificationPrefs />}
      <PasswordCard />
      <DeleteCard />
    </div>
  )
}