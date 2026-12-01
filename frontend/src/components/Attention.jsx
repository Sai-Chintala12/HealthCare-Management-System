import { Link } from 'react-router-dom'
import { CheckCircle2 } from 'lucide-react'
import { Card } from './ui'

/** items = [{ count, text, to }]. Items with a count of 0 are hidden. */
export default function Attention({ items }) {
  const shown = items.filter((i) => i.count > 0)
  return (
    <Card title="Needs your attention">
      {shown.length === 0 ? (
        <p className="flex items-center gap-2 text-sm text-slate-500">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Nothing is waiting for you.
        </p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {shown.map((i) => (
            <li key={i.text}>
              <Link to={i.to} className="flex items-center justify-between gap-3 py-2.5 text-sm hover:text-teal-700">
                <span className="text-slate-700">{i.text}</span>
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">{i.count}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}