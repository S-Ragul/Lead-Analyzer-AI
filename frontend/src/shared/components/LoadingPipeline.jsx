const STEPS = {
  lead: [
    { label: 'Resolving domain', icon: '🔍' },
    { label: 'Company research', icon: '🏢' },
    { label: 'Prospect profile', icon: '👤' },
    { label: 'Signal detection', icon: '📡' },
    { label: 'Decision hierarchy', icon: '🏗️' },
    { label: 'Scoring & persisting', icon: '💾' },
  ],
  prospect: [
    { label: 'Loading lead data', icon: '📂' },
    { label: 'Gap analysis', icon: '🔎' },
    { label: 'JD analysis', icon: '📄' },
    { label: 'Enrichment agents', icon: '⚡' },
    { label: 'RAG retrieval', icon: '🧠' },
    { label: 'Scoring & persisting', icon: '💾' },
  ],
  opportunity: [
    { label: 'Loading prospect data', icon: '📂' },
    { label: 'Similar leads search', icon: '🔗' },
    { label: 'Market insights', icon: '📊' },
    { label: 'Scoring & persisting', icon: '💾' },
  ],
}

const STAGE_COLORS = {
  lead: { accent: 'bg-indigo-500', ring: 'ring-indigo-500/30', text: 'text-indigo-600', label: 'Lead Analysis', bg: 'from-indigo-950 to-slate-900' },
  prospect: { accent: 'bg-violet-500', ring: 'ring-violet-500/30', text: 'text-violet-600', label: 'Prospect Intel', bg: 'from-violet-950 to-slate-900' },
  opportunity: { accent: 'bg-emerald-500', ring: 'ring-emerald-500/30', text: 'text-emerald-600', label: 'Opportunity Map', bg: 'from-emerald-950 to-slate-900' },
}

export default function LoadingPipeline({ stage = 'lead', activeStep = 0 }) {
  const steps = STEPS[stage] || STEPS.lead
  const colors = STAGE_COLORS[stage] || STAGE_COLORS.lead
  const progress = Math.min(Math.round((activeStep / steps.length) * 100), 95)

  return (
    <div className={`min-h-[60vh] flex items-center justify-center bg-gradient-to-br ${colors.bg}`}>
      <div className="w-full max-w-md px-6">
        {/* Header */}
        <div className="text-center mb-8">
          <div className={`inline-flex items-center justify-center w-14 h-14 rounded-2xl ${colors.accent} shadow-xl mb-4`}>
            <svg className="w-7 h-7 text-white animate-spin" viewBox="0 0 24 24" fill="none">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3"/>
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
            </svg>
          </div>
          <h2 className="text-xl font-bold text-white">{colors.label}</h2>
          <p className="text-slate-400 text-sm mt-1">AI agents working in parallel…</p>
        </div>

        {/* Progress bar */}
        <div className="mb-6">
          <div className="flex justify-between text-xs text-slate-500 mb-1.5">
            <span>Progress</span>
            <span>{progress}%</span>
          </div>
          <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
            <div
              className={`h-full ${colors.accent} rounded-full transition-all duration-700`}
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>

        {/* Steps */}
        <div className="space-y-2.5">
          {steps.map((step, i) => {
            const done = i < activeStep
            const active = i === activeStep
            return (
              <div key={i} className={`flex items-center gap-3 px-4 py-2.5 rounded-xl transition-all ${
                active ? 'bg-white/10 border border-white/10' : ''
              }`}>
                <div className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0 ${
                  done ? `${colors.accent} text-white` :
                  active ? `${colors.accent} text-white animate-pulse` :
                  'bg-slate-800 text-slate-600'
                }`}>
                  {done ? (
                    <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                    </svg>
                  ) : (
                    <span>{i + 1}</span>
                  )}
                </div>
                <span className={`text-sm ${
                  done ? 'text-slate-400 line-through' :
                  active ? 'text-white font-medium' :
                  'text-slate-600'
                }`}>
                  {step.label}
                </span>
                {active && (
                  <div className="ml-auto flex gap-0.5">
                    {[0,1,2].map(j => (
                      <div
                        key={j}
                        className={`w-1 h-1 rounded-full ${colors.accent} animate-bounce`}
                        style={{ animationDelay: `${j * 0.15}s` }}
                      />
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>

        <p className="text-center text-xs text-slate-600 mt-6">This may take 30–60 seconds</p>
      </div>
    </div>
  )
}
