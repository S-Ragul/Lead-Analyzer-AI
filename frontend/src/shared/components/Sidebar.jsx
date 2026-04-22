import { Link, useLocation, useNavigate } from 'react-router-dom'

const NAV = [
  {
    stage: 'lead',
    label: 'Lead Analysis',
    sub: 'Stage 1 · Company Intel',
    href: '/',
    match: (p) => p === '/' || p.startsWith('/results/lead'),
    colors: {
      active: 'bg-indigo-500/10 border-indigo-500/30',
      icon: 'text-indigo-400',
      text: 'text-white',
      sub: 'text-indigo-400',
      dot: 'bg-indigo-400',
    },
    icon: (
      <svg className="w-4.5 h-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 3v11.25A2.25 2.25 0 006 16.5h2.25M3.75 3h-1.5m1.5 0h16.5m0 0h1.5m-1.5 0v11.25A2.25 2.25 0 0118 16.5h-2.25m-7.5 0h7.5m-7.5 0l-1 3m8.5-3l1 3m0 0l.5 1.5m-.5-1.5h-9.5m0 0l-.5 1.5M9 11.25v1.5M12 9v3.75m3-6v6" />
      </svg>
    ),
  },
  {
    stage: 'prospect',
    label: 'Prospect Intel',
    sub: 'Stage 2 · Deep Enrichment',
    href: '/prospect',
    match: (p) => p === '/prospect' || p.startsWith('/results/prospect'),
    colors: {
      active: 'bg-violet-500/10 border-violet-500/30',
      icon: 'text-violet-400',
      text: 'text-white',
      sub: 'text-violet-400',
      dot: 'bg-violet-400',
    },
    icon: (
      <svg className="w-4.5 h-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z" />
      </svg>
    ),
  },
  {
    stage: 'opportunity',
    label: 'Opportunity Map',
    sub: 'Stage 3 · Market Intelligence',
    href: 'opportunity',          // resolved dynamically below
    match: (p) => p.startsWith('/opportunity'),
    colors: {
      active: 'bg-emerald-500/10 border-emerald-500/30',
      icon: 'text-emerald-400',
      text: 'text-white',
      sub: 'text-emerald-400',
      dot: 'bg-emerald-400',
    },
    icon: (
      <svg className="w-4.5 h-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
      </svg>
    ),
  },
]

export default function Sidebar() {
  const location = useLocation()
  const navigate = useNavigate()
  const lastOppId = localStorage.getItem('lastOpportunityId')

  return (
    <aside className="w-56 bg-slate-950 flex flex-col flex-shrink-0 border-r border-slate-800/60">
      {/* Brand */}
      <div className="h-14 flex items-center px-4 border-b border-slate-800/60">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-indigo-500 via-violet-500 to-emerald-500 flex items-center justify-center shadow-lg">
            <svg className="w-3.5 h-3.5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 13.5l10.5-11.25L12 10.5h8.25L9.75 21.75 12 13.5H3.75z" />
            </svg>
          </div>
          <div>
            <p className="text-white text-sm font-semibold leading-tight">Sales Intel</p>
            <p className="text-slate-500 text-xs">Engine v1.0</p>
          </div>
        </div>
      </div>

      {/* Section label */}
      <div className="px-4 pt-5 pb-2">
        <p className="text-xs font-semibold text-slate-600 uppercase tracking-widest">Pipeline</p>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-2.5 space-y-0.5">
        {NAV.map((item) => {
          const active = item.match(location.pathname)
          const c = item.colors
          const inner = (
            <>
              <span className={`flex-shrink-0 ${active ? c.icon : 'text-slate-600 group-hover:text-slate-400'}`}>
                {item.icon}
              </span>
              <div className="flex-1 min-w-0">
                <p className={`text-sm font-medium leading-tight ${active ? c.text : 'text-slate-500 group-hover:text-slate-300'}`}>
                  {item.label}
                </p>
                <p className={`text-xs mt-0.5 truncate ${active ? c.sub : 'text-slate-700 group-hover:text-slate-500'}`}>
                  {item.sub}
                </p>
              </div>
              {active && <div className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${c.dot}`} />}
            </>
          )

          const cls = `w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg border transition-all group ${
            active ? `${c.active} border` : 'border-transparent hover:bg-slate-800/40'
          }`

          // Opportunity: go to last viewed report or prospect form
          const href =
            item.stage === 'opportunity'
              ? lastOppId ? `/opportunity/${lastOppId}` : '/prospect'
              : item.href

          const oppLocked = item.stage === 'opportunity' && !lastOppId && !active

          return (
            <Link
              key={item.stage}
              to={href}
              title={oppLocked ? 'Complete a Prospect analysis first' : undefined}
              className={`${cls} ${oppLocked ? 'opacity-40' : ''}`}
            >
              {inner}
            </Link>
          )
        })}
      </nav>

      {/* Dashboard link */}
      <div className="px-2.5 pb-2">
        <Link
          to="/leads"
          className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg border transition-all group ${
            location.pathname === '/leads'
              ? 'bg-slate-500/10 border-slate-500/30'
              : 'border-transparent hover:bg-slate-800/40'
          }`}
        >
          <span className={`flex-shrink-0 ${location.pathname === '/leads' ? 'text-slate-300' : 'text-slate-600 group-hover:text-slate-400'}`}>
            <svg className="w-4.5 h-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M3.375 19.5h17.25m-17.25 0a1.125 1.125 0 01-1.125-1.125M3.375 19.5h7.5c.621 0 1.125-.504 1.125-1.125m-9.75 0V5.625m0 12.75v-1.5c0-.621.504-1.125 1.125-1.125m18.375 2.625V5.625m0 12.75c0 .621-.504 1.125-1.125 1.125m1.125-1.125v-1.5c0-.621-.504-1.125-1.125-1.125m0 3.75h-7.5A1.125 1.125 0 0112 18.375m9.75-12.75c0-.621-.504-1.125-1.125-1.125H3.375c-.621 0-1.125.504-1.125 1.125m19.5 0v1.5c0 .621-.504 1.125-1.125 1.125M2.25 5.625v1.5c0 .621.504 1.125 1.125 1.125m0 0h17.25m-17.25 0h7.5c.621 0 1.125.504 1.125 1.125M3.375 8.25c-.621 0-1.125.504-1.125 1.125v1.5c0 .621.504 1.125 1.125 1.125m17.25-3.75h-7.5c-.621 0-1.125.504-1.125 1.125m8.625-1.125c.621 0 1.125.504 1.125 1.125v1.5c0 .621-.504 1.125-1.125 1.125" />
            </svg>
          </span>
          <div className="flex-1 min-w-0">
            <p className={`text-sm font-medium leading-tight ${location.pathname === '/leads' ? 'text-white' : 'text-slate-500 group-hover:text-slate-300'}`}>
              Leads Dashboard
            </p>
            <p className={`text-xs mt-0.5 ${location.pathname === '/leads' ? 'text-slate-400' : 'text-slate-700 group-hover:text-slate-500'}`}>
              All analyzed leads
            </p>
          </div>
          {location.pathname === '/leads' && <div className="w-1.5 h-1.5 rounded-full flex-shrink-0 bg-slate-400" />}
        </Link>
      </div>

      {/* Pipeline flow */}
      <div className="px-3 pb-4">
        <div className="rounded-xl bg-slate-900 border border-slate-800 p-3.5">
          <p className="text-xs font-semibold text-slate-500 mb-3">Analysis Flow</p>
          <div className="flex flex-col gap-1.5">
            {[
              { label: 'Lead', color: 'bg-indigo-500' },
              { label: 'Prospect', color: 'bg-violet-500' },
              { label: 'Opportunity', color: 'bg-emerald-500' },
            ].map((step, i) => (
              <div key={step.label}>
                <div className="flex items-center gap-2">
                  <div className={`w-2 h-2 rounded-full flex-shrink-0 ${step.color}`} />
                  <span className="text-xs text-slate-400">{step.label}</span>
                </div>
                {i < 2 && (
                  <div className="ml-[3px] mt-0.5 mb-0.5 w-px h-2.5 bg-slate-700" />
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </aside>
  )
}
