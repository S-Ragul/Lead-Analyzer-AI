import { useLocation, Link } from 'react-router-dom'

const PAGE_META = {
  '/':                   { stage: 'lead',        color: 'indigo', title: 'Lead Analysis',     sub: 'Stage 1 of 3' },
  '/prospect':           { stage: 'prospect',    color: 'violet', title: 'Prospect Intel',    sub: 'Stage 2 of 3' },
}

const DYNAMIC = [
  { pattern: /^\/results\/lead\//,     stage: 'lead',        color: 'indigo', title: 'Lead Report',        sub: 'Stage 1 · Results'     },
  { pattern: /^\/results\/prospect\//, stage: 'prospect',    color: 'violet', title: 'Prospect Report',    sub: 'Stage 2 · Results'     },
  { pattern: /^\/opportunity\//,       stage: 'opportunity', color: 'emerald', title: 'Opportunity Map',   sub: 'Stage 3 · Results'     },
]

const STAGE_DOT = { indigo: 'bg-indigo-500', violet: 'bg-violet-500', emerald: 'bg-emerald-500' }
const STAGE_TEXT = { indigo: 'text-indigo-600', violet: 'text-violet-600', emerald: 'text-emerald-600' }
const STAGE_BG = { indigo: 'bg-indigo-50 border-indigo-100 text-indigo-700', violet: 'bg-violet-50 border-violet-100 text-violet-700', emerald: 'bg-emerald-50 border-emerald-100 text-emerald-700' }

export default function Topbar() {
  const { pathname } = useLocation()
  const meta = PAGE_META[pathname] || DYNAMIC.find(d => d.pattern.test(pathname))
  if (!meta) return null

  return (
    <div className="sticky top-0 z-10 flex items-center justify-between px-8 h-12 bg-white/80 backdrop-blur-sm border-b border-gray-100">
      <div className="flex items-center gap-3">
        <div className={`w-2 h-2 rounded-full ${STAGE_DOT[meta.color]}`} />
        <span className="text-sm font-semibold text-gray-900">{meta.title}</span>
        <span className={`text-xs font-medium px-2 py-0.5 rounded-full border ${STAGE_BG[meta.color]}`}>
          {meta.sub}
        </span>
      </div>
      <Link
        to="/"
        className="flex items-center gap-1.5 text-xs font-medium text-gray-400 hover:text-gray-700 transition-colors"
      >
        <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
        </svg>
        New Analysis
      </Link>
    </div>
  )
}
