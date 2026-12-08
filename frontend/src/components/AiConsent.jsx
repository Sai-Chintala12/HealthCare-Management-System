import { useEffect, useState } from 'react'
import { aiAPI, getErrorMessage } from '../api'
import { useToast } from './Toast'
import { Card, Switch } from './ui'

export default function AiConsent() {
  const toast = useToast()
  const [on, setOn] = useState(null)

  useEffect(() => { aiAPI.consent().then((r) => setOn(r.data.allow_ai)).catch(() => {}) }, [])

  const toggle = async (value) => {
    setOn(value)
    try {
      await aiAPI.setConsent(value)
    } catch (e) {
      toast.error(getErrorMessage(e))
      setOn(!value)
    }
  }

  return (
    <Card title="AI analysis by your doctors">
      <div className="flex items-center justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-800">Let my doctors use an AI assistant on my data</p>
          <p className="mt-1 text-xs text-slate-500">
            When on, a doctor on your care team can ask an AI service to analyse only the information that doctor is already
            allowed to see. Your name, email and phone are not added automatically, but text you or your doctors typed (notes, symptoms) is sent as written. The AI service is run by a third party, so it is off by default.
            Every use appears in your access history below.
          </p>
        </div>
        {on !== null && <Switch checked={on} label="Allow AI analysis by my doctors" onChange={toggle} />}
      </div>
    </Card>
  )
}