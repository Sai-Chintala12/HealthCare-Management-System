import { HeartPulse, ShieldCheck, Watch, LineChart } from 'lucide-react'

const points = [
  { icon: Watch, text: 'Wearable health data in one place' },
  { icon: LineChart, text: 'Clear trends, not raw numbers' },
  { icon: ShieldCheck, text: 'Role-based, private access' },
]

export default function AuthShell({ title, subtitle, children }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-slate-900 p-12 text-white lg:flex">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <HeartPulse className="h-6 w-6 text-teal-400" /> CareConnect
        </div>
        <div>
          <h2 className="max-w-md text-3xl font-semibold leading-tight">
            Connecting patients and doctors through their health data.
          </h2>
          <ul className="mt-8 space-y-4">
            {points.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-3 text-slate-300">
                <Icon className="h-5 w-5 text-teal-400" /> {text}
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-slate-500">Academic project. Not for clinical use.</p>
      </div>

      <div className="flex items-center justify-center overflow-y-auto p-6">
        <div className="w-full max-w-sm py-8">
          <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
          <p className="mb-8 mt-1 text-sm text-slate-500">{subtitle}</p>
          {children}
        </div>
      </div>
    </div>
  )
}