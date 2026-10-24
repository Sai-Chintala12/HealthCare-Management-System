import { useState } from 'react'
import { helpdeskAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import { Button, Field } from './ui'

export default function HospitalDetailsForm({ hospital, onSaved }) {
  const toast = useToast()
  const [form, setForm] = useState({
    address: hospital.address || '', city: hospital.city || '', state: hospital.state || '', phone: hospital.phone || '' })
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await helpdeskAPI.saveDetails(form)
      toast.success('Hospital details saved')
      onSaved()
    } catch (err) {
      toast.error(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={save} className="mt-4 space-y-3 rounded-lg bg-slate-50 p-4">
      <p className="text-sm font-medium text-slate-800">Address shown to patients</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="hd-addr" label="Street address" maxLength={255} value={form.address} onChange={set('address')} />
        <Field id="hd-phone" label="Phone" maxLength={30} value={form.phone} onChange={set('phone')} />
        <Field id="hd-city" label="City" maxLength={80} value={form.city} onChange={set('city')} />
        <Field id="hd-state" label="State" maxLength={40} value={form.state} onChange={set('state')} />
      </div>
      <Button type="submit" loading={busy}>Save details</Button>
    </form>
  )
}