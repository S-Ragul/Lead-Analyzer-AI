export default function ConfidencePill({ value }) {
  if (value == null) return null
  const pct = typeof value === 'number' && value <= 1 ? Math.round(value * 100) : Math.round(value)
  const { bg, text } =
    pct >= 80
      ? { bg: 'bg-emerald-50', text: 'text-emerald-700' }
      : pct >= 50
        ? { bg: 'bg-amber-50', text: 'text-amber-700' }
        : { bg: 'bg-gray-100', text: 'text-gray-500' }
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${bg} ${text}`}>
      {pct}% confidence
    </span>
  )
}
