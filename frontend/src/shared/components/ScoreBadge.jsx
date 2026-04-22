export default function ScoreBadge({ score }) {
  if (score == null) return null
  const { bg, text, label } =
    score >= 70
      ? { bg: 'bg-emerald-50', text: 'text-emerald-700', label: 'High' }
      : score >= 40
        ? { bg: 'bg-amber-50', text: 'text-amber-700', label: 'Medium' }
        : { bg: 'bg-rose-50', text: 'text-rose-700', label: 'Low' }
  return (
    <span className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg ${bg}`}>
      <span className={`text-xl font-bold ${text}`}>{Math.round(score)}</span>
      <span className={`text-xs font-medium ${text} opacity-75`}>{label}</span>
    </span>
  )
}
