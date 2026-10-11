import { healthAPI } from '../../api'
import HealthDashboard from '../../components/HealthDashboard'

export default function Health() {
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">My health</h1>
        <p className="text-sm text-slate-500">Readings from your connected device. Select a card to chart it.</p>
      </div>
      <HealthDashboard
        fetchLatest={healthAPI.latest}
        fetchSeries={healthAPI.series}
        emptyText="Connect a device on the Wearables page to start seeing data."
      />
    </div>
  )
}