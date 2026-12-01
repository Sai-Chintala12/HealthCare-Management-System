import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, CalendarClock, Clock, UserPlus, ShieldAlert, Share2 } from 'lucide-react'
import { notificationAPI } from '../api'

const ICON = { appointment: CalendarClock, reminder: Clock, request: UserPlus, access: ShieldAlert, share: Share2 }
const TONE = { access: 'text-red-600 bg-red-50', reminder: 'text-amber-600 bg-amber-50' }

const ago = (iso) => {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return new Date(iso).toLocaleDateString([], { month: 'short', day: 'numeric' })
}

export default function NotificationBell() {
  const navigate = useNavigate()
  const box = useRef(null)
  const [data, setData] = useState({ unread: 0, items: [] })
  const [open, setOpen] = useState(false)

  const load = useCallback(() => notificationAPI.list().then((r) => setData(r.data)).catch(() => {}), [])

  useEffect(() => {
    load()
    const id = setInterval(load, 30000)
    return () => clearInterval(id)
  }, [load])

  useEffect(() => {
    if (!open) return
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false) }
    const esc = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc) }
  }, [open])

  const choose = async (n) => {
    setOpen(false)
    if (!n.read) { await notificationAPI.read(n.id).catch(() => {}); load() }
    if (n.link) navigate(n.link)
  }

  const readAll = async () => { await notificationAPI.readAll().catch(() => {}); load() }

  return (
    <div className="relative" ref={box}>
      <button onClick={() => setOpen(!open)} aria-label={`Notifications${data.unread ? `, ${data.unread} unread` : ''}`}
        aria-expanded={open}
        className="relative rounded-lg p-2 text-slate-600 hover:bg-slate-100">
        <Bell className="h-5 w-5" />
        {data.unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-semibold text-white">
            {data.unread > 9 ? '9+' : data.unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-40 mt-2 w-80 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <p className="text-sm font-semibold text-slate-900">Notifications</p>
            {data.unread > 0 && (
              <button onClick={readAll} className="text-xs font-medium text-teal-700 hover:underline">Mark all as read</button>
            )}
          </div>
          {data.items.length === 0 ? (
            <p className="px-4 py-8 text-center text-sm text-slate-400">You are all caught up.</p>
          ) : (
            <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto">
              {data.items.map((n) => {
                const Icon = ICON[n.kind] || Bell
                return (
                  <li key={n.id}>
                    <button onClick={() => choose(n)}
                      className={`flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-slate-50 ${n.read ? '' : 'bg-teal-50/40'}`}>
                      <span className={`mt-0.5 rounded-lg p-1.5 ${TONE[n.kind] || 'bg-slate-100 text-slate-600'}`}>
                        <Icon className="h-4 w-4" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className={`block text-sm ${n.read ? 'text-slate-700' : 'font-semibold text-slate-900'}`}>{n.title}</span>
                        {n.body && <span className="block text-xs text-slate-500">{n.body}</span>}
                        <span className="mt-0.5 block text-xs text-slate-400">{ago(n.created_at)}</span>
                      </span>
                      {!n.read && <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-teal-600" aria-hidden="true" />}
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}