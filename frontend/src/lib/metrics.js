import { Heart, Activity, Thermometer, Wind, Droplet, Footprints, Flame, Moon } from 'lucide-react'

export const CARDS = [
  { key: 'heartbeat', label: 'Heart rate', unit: 'bpm', icon: Heart, color: '#e11d48',
    range: [60, 100], rangeText: 'Normal 60–100 bpm', decimals: 0 },
  { key: 'blood_pressure', label: 'Blood pressure', unit: 'mmHg', icon: Activity, color: '#2563eb',
    series: ['blood_pressure_systolic', 'blood_pressure_diastolic'], seriesLabels: ['Systolic', 'Diastolic'],
    range: [90, 120], rangeText: 'Normal 90–120 / 60–80' },
  { key: 'temperature', label: 'Temperature', unit: '°F', icon: Thermometer, color: '#ea580c',
    range: [97, 99.5], rangeText: 'Normal 97–99.5 °F', decimals: 1 },
  { key: 'blood_oxygen', label: 'Blood oxygen', unit: '%', icon: Wind, color: '#0d9488',
    range: [95, 100], rangeText: 'Normal 95–100 %', decimals: 0 },
  { key: 'sugar_level', label: 'Blood sugar', unit: 'mg/dL', icon: Droplet, color: '#7c3aed',
    range: [70, 140], rangeText: 'Normal 70–140 mg/dL', decimals: 0 },
  { key: 'steps', label: 'Steps today', unit: '', icon: Footprints, color: '#4f46e5',
    rangeText: 'Goal 8,000+', decimals: 0 },
  { key: 'calories', label: 'Calories today', unit: 'kcal', icon: Flame, color: '#ca8a04', decimals: 0 },
  { key: 'sleep_hours', label: "Last night's sleep", unit: '', icon: Moon, color: '#64748b',
    range: [7, 9], rangeText: 'Normal 7–9 h', timeOnly: true },
]

export const RANGES = [
  { days: 0, label: 'Live' },
  { days: 1, label: '24 h' },
  { days: 7, label: '7 days' },
  { days: 30, label: '30 days' },
  { days: 90, label: '90 days' },
]

export function formatSleep(hours) {
  const total = Math.round(hours * 60)
  return `${Math.floor(total / 60)}h ${String(total % 60).padStart(2, '0')}m`
}

export function displayValue(card, metrics) {
  if (card.key === 'blood_pressure') {
    const s = metrics.blood_pressure_systolic, d = metrics.blood_pressure_diastolic
    return s && d ? `${Math.round(s.value)}/${Math.round(d.value)}` : null
  }
  const m = metrics[card.key]
  if (!m) return null
  if (card.timeOnly) return formatSleep(m.value)
  return Number(m.value).toLocaleString(undefined, {
    minimumFractionDigits: card.decimals ?? 0, maximumFractionDigits: card.decimals ?? 0,
  })
}

export function statusOf(card, metrics) {
  if (!card.range) return null
  const m = metrics[card.series ? card.series[0] : card.key]
  if (!m) return null
  if (m.value < card.range[0]) return 'Low'
  if (m.value > card.range[1]) return 'High'
  return 'Normal'
}