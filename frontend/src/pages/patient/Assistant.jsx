import { aiAPI } from '../../api'
import AiChat from '../../components/AiChat'

const api = { history: aiAPI.history, clear: aiAPI.clear, send: (p) => aiAPI.chat(p.message) }

export default function Assistant() {
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">AI assistant</h1>
        <p className="text-sm text-slate-500">Ask about your own readings and record. It explains. It does not diagnose.</p>
      </div>
      <AiChat api={api} />
    </div>
  )
}