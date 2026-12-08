import { useEffect, useRef, useState } from 'react'
import { Bot, Send, Sparkles, Trash2 } from 'lucide-react'
import { aiAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import ConfirmDialog from './ConfirmDialog'
import { Badge, Button, Card } from './ui'

/** api = { history, send(payload), clear }  (must be a stable object) */
export default function AiChat({ api, doctor = false }) {
  const toast = useToast()
  const box = useRef(null)
  const [mode, setMode] = useState(null)
  const [messages, setMessages] = useState(null)
  const [allowed, setAllowed] = useState(true)
  const [input, setInput] = useState('')
  const [note, setNote] = useState('')
  const [pending, setPending] = useState('')
  const [busy, setBusy] = useState(false)
  const [clearing, setClearing] = useState(false)

  useEffect(() => { aiAPI.status().then((r) => setMode(r.data.mode)).catch(() => {}) }, [])

  useEffect(() => {
    setMessages(null)
    api.history()
      .then((r) => { setMessages(r.data.messages); setAllowed(r.data.allowed !== false) })
      .catch((e) => { toast.error(getErrorMessage(e)); setMessages([]) })
  }, [api, toast])

  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight }, [messages, pending])

  const send = async (payload, shown) => {
    setBusy(true)
    setPending(shown)
    try {
      const { data } = await api.send(payload)
      setMessages((m) => [...m, data.user, data.assistant])
      setInput('')
      setNote('')
    } catch (e) {
      if (e.response?.data?.code === 'ai_off') setAllowed(false)
      else toast.error(getErrorMessage(e))
    } finally {
      setBusy(false)
      setPending('')
    }
  }

  const submit = (e) => {
    e.preventDefault()
    const text = input.trim()
    if (!text || busy) return
    send({ message: text, consultation_note: note }, text)
  }

  const clear = async () => {
    try {
      await api.clear()
      setMessages([])
      setClearing(false)
    } catch (e) {
      toast.error(getErrorMessage(e))
    }
  }

  const field = 'w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20'

  return (
    <div className="space-y-4">
      <div className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
        <p className="font-medium">
          {doctor
            ? 'Decision support only. This is not a diagnosis. You make every decision.'
            : 'General information only. This is not medical advice or a diagnosis. In an emergency call 911.'}
        </p>
        {mode === 'demo' ? (
          <p>Demo mode: no AI service is connected, so nothing leaves this server. Answers show the information the assistant would receive.</p>
        ) : mode === 'live' ? (
          <p>
            {doctor ? 'The information you are allowed to see for this patient' : 'Your readings and record'} is sent to an AI service
            to produce each answer. Names and contact details are not added automatically, but text people typed (notes, symptoms, your questions) is sent as written, so avoid typing names.
          </p>
        ) : null}
      </div>

      {!allowed ? (
        <Card>
          <p className="text-sm font-medium text-slate-900">The patient has not allowed AI analysis.</p>
          <p className="mt-1 text-sm text-slate-500">
            They can switch it on under Privacy, "AI analysis by your doctors". You can ask them during the consultation.
          </p>
        </Card>
      ) : (
        <Card title="Assistant"
          action={messages?.length > 0 && (
            <button onClick={() => setClearing(true)} className="flex items-center gap-1 text-xs text-slate-500 hover:text-red-600">
              <Trash2 className="h-3.5 w-3.5" /> Clear conversation
            </button>
          )}>
          <div ref={box} className="mb-4 h-[26rem] space-y-3 overflow-y-auto rounded-lg bg-slate-50 p-4">
            {messages === null ? <p className="text-sm text-slate-400">Loading…</p>
              : messages.length === 0 && !pending ? (
                <div className="flex h-full flex-col items-center justify-center text-center">
                  <Bot className="h-10 w-10 text-slate-300" />
                  <p className="mt-2 text-sm text-slate-500">
                    {doctor ? 'Ask a question about this patient, or use "Analyze this patient".'
                      : 'Ask about your readings or your record, for example "How has my heart rate been this week?"'}
                  </p>
                </div>
              ) : (
                <>
                  {messages.map((m) => (
                    <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                      <div className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${
                        m.role === 'user' ? 'bg-teal-600 text-white' : 'border border-slate-200 bg-white text-slate-800'}`}>
                        <p className="whitespace-pre-wrap break-words">{m.content}</p>
                        {m.role === 'assistant' && m.mode === 'demo' && <div className="mt-2"><Badge tone="amber">Demo</Badge></div>}
                      </div>
                    </div>
                  ))}
                  {pending && (
                    <>
                      <div className="flex justify-end">
                        <div className="max-w-[85%] rounded-2xl bg-teal-600 px-4 py-2.5 text-sm text-white">{pending}</div>
                      </div>
                      <p className="text-xs text-slate-400">Thinking…</p>
                    </>
                  )}
                </>
              )}
          </div>

          <form onSubmit={submit} className="space-y-3">
            {doctor && (
              <div>
                <label htmlFor="ai-note" className="mb-1.5 block text-xs font-medium text-slate-600">
                  What the patient told you today (optional, included with your next question)
                </label>
                <textarea id="ai-note" rows="2" maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} className={field} />
              </div>
            )}
            <div className="flex gap-2">
              <input aria-label="Your question" maxLength={1500} value={input} onChange={(e) => setInput(e.target.value)}
                placeholder="Type your question" className={field} disabled={busy} />
              <Button type="submit" loading={busy} disabled={!input.trim()}><Send className="h-4 w-4" /> Send</Button>
            </div>
            {doctor && (
              <Button type="button" variant="secondary" disabled={busy}
                onClick={() => send({ analyze: true, message: '', consultation_note: note }, 'Analyze this patient')}>
                <Sparkles className="h-4 w-4" /> Analyze this patient
              </Button>
            )}
          </form>
        </Card>
      )}

      <ConfirmDialog open={clearing} title="Clear this conversation?"
        message="The messages disappear from this screen. The patient's access history still shows that the assistant was used."
        confirmText="Clear" onConfirm={clear} onCancel={() => setClearing(false)} />
    </div>
  )
}