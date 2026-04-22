import { useEffect, useState } from 'react'

const SIZE = 140
const RADIUS = 52
const STROKE = 9
const CX = SIZE / 2
const CY = SIZE / 2
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

function scoreColor(s) {
  if (s >= 70) return '#10b981'
  if (s >= 40) return '#f59e0b'
  return '#ef4444'
}

function scoreLabel(s) {
  if (s >= 70) return 'High'
  if (s >= 40) return 'Medium'
  return 'Low'
}

export default function ScoreGauge({ score = 0 }) {
  const [displayed, setDisplayed] = useState(0)

  useEffect(() => {
    const t = setTimeout(() => setDisplayed(Math.max(0, Math.min(100, score))), 120)
    return () => clearTimeout(t)
  }, [score])

  const offset = CIRCUMFERENCE * (1 - displayed / 100)
  const color = scoreColor(score)

  return (
    <div className="flex flex-col items-center gap-1">
      <div style={{ width: SIZE, height: SIZE }} className="relative">
        <svg width={SIZE} height={SIZE} style={{ transform: 'rotate(-90deg)' }}>
          {/* Track */}
          <circle cx={CX} cy={CY} r={RADIUS} fill="none" stroke="#1e293b" strokeWidth={STROKE} />
          {/* Glow layer */}
          <circle
            cx={CX} cy={CY} r={RADIUS} fill="none"
            stroke={color} strokeWidth={STROKE + 4}
            strokeLinecap="round"
            strokeDasharray={CIRCUMFERENCE}
            strokeDashoffset={offset}
            opacity={0.15}
            style={{ transition: 'stroke-dashoffset 1.2s cubic-bezier(0.4,0,0.2,1)' }}
          />
          {/* Fill */}
          <circle
            cx={CX} cy={CY} r={RADIUS} fill="none"
            stroke={color} strokeWidth={STROKE}
            strokeLinecap="round"
            strokeDasharray={CIRCUMFERENCE}
            strokeDashoffset={offset}
            style={{ transition: 'stroke-dashoffset 1.2s cubic-bezier(0.4,0,0.2,1)' }}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-4xl font-bold text-white leading-none">{Math.round(score)}</span>
          <span className="text-xs text-slate-500 mt-1 font-medium">/ 100</span>
        </div>
      </div>
      <span
        className="text-xs font-semibold px-2.5 py-0.5 rounded-full"
        style={{ backgroundColor: `${color}20`, color }}
      >
        {scoreLabel(score)} Signal
      </span>
    </div>
  )
}
