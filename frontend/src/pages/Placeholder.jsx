export default function Placeholder({ title, note = 'This page is built in a later milestone.' }) {
  return (
    <div className="mx-auto max-w-5xl">
      <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
      <p className="mt-1 text-sm text-slate-500">{note}</p>
    </div>
  )
}