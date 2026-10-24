import { useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { checkPassword } from '../lib/password'

const LEVELS = [['bg-red-500', 'Weak'], ['bg-red-500', 'Weak'], ['bg-amber-500', 'Fair'], ['bg-teal-500', 'Good'], ['bg-emerald-600', 'Strong']]

export default function PasswordInput({ id, label, value, onChange, context, meter = false, autoComplete = 'new-password', placeholder }) {
  const [show, setShow] = useState(false)
  const { problems, score } = checkPassword(value, context)
  const [color, text] = LEVELS[score]
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-slate-700">{label}</label>
      <div className="relative">
        <input id={id} type={show ? 'text' : 'password'} value={value} onChange={onChange} required
          autoComplete={autoComplete} placeholder={placeholder}
          className="w-full rounded-lg border border-slate-300 bg-white py-2.5 pl-3.5 pr-10 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20" />
        <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1.5 text-slate-400 hover:text-slate-700">
          {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        </button>
      </div>
      {meter && value && (
        <div className="mt-2">
          <div className="flex gap-1">
            {[1, 2, 3, 4].map((i) => (
              <span key={i} className={`h-1.5 flex-1 rounded-full ${i <= score ? color : 'bg-slate-200'}`} />
            ))}
          </div>
          <p className="mt-1 text-xs text-slate-500">{text}</p>
          {problems.length > 0 && (
            <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs text-amber-700">
              {problems.map((p) => <li key={p}>{p}</li>)}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}