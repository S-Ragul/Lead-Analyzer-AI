import { useState } from 'react'

function safeUrl(url) {
  if (!url || typeof url !== 'string') return '#'
  try {
    const p = new URL(url)
    return p.protocol === 'http:' || p.protocol === 'https:' ? url : '#'
  } catch { return '#' }
}

function getHostname(url) {
  try { return new URL(url).hostname } catch { return url }
}

function CitationBadge({ fieldKey, urls }) {
  const [open, setOpen] = useState(false)

  if (!urls || urls.length === 0) return null

  return (
    <span className="relative inline-block align-baseline ml-1">
      <button
        type="button"
        onClick={(e) => { e.stopPropagation(); setOpen((v) => !v) }}
        aria-expanded={open}
        aria-label={`${urls.length} source${urls.length === 1 ? '' : 's'} for this field`}
        className="text-xs text-indigo-400 cursor-pointer hover:text-indigo-300 leading-none"
      >
        [{urls.length}]
      </button>
      {open && (
        <div
          className="absolute z-10 left-0 top-full mt-1 w-64 bg-white border border-gray-200 rounded-lg shadow-lg py-1.5"
          role="tooltip"
        >
          <ul className="space-y-0.5 px-1.5">
            {urls.map((url, i) => {
              const safe = safeUrl(url)
              const host = getHostname(url)
              return (
                <li key={i}>
                  <a
                    href={safe}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1.5 px-1.5 py-1 rounded hover:bg-gray-50 transition-colors group"
                  >
                    <span className="text-xs text-gray-600 truncate flex-1 min-w-0">{host}</span>
                    <span className="text-gray-300 group-hover:text-indigo-400 transition-colors flex-shrink-0 text-xs">
                      ↗
                    </span>
                  </a>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </span>
  )
}

const CATEGORY_CONFIG = {
  company_info:        { label: 'Company Info',         color: 'indigo'  },
  prospect_profile:    { label: 'Prospect Profile',     color: 'violet'  },
  recent_activity:     { label: 'Recent Activity',      color: 'cyan'    },
  buying_signals:      { label: 'Buying Signals',       color: 'green'   },
  decision_hierarchy:  { label: 'Decision Hierarchy',   color: 'amber'   },
  competitive_context: { label: 'Competitive Context',  color: 'rose'    },
  engagement_history:  { label: 'Engagement History',   color: 'orange'  },
  personal_interests:  { label: 'Personal Interests',   color: 'pink'    },
  jd_analysis:         { label: 'JD Analysis',          color: 'teal'    },
}

const COLOR_MAP = {
  indigo:  { bar: 'bg-indigo-500',  pill: 'bg-indigo-50 text-indigo-700 border-indigo-100' },
  violet:  { bar: 'bg-violet-500',  pill: 'bg-violet-50 text-violet-700 border-violet-100' },
  cyan:    { bar: 'bg-cyan-500',    pill: 'bg-cyan-50 text-cyan-700 border-cyan-100'       },
  green:   { bar: 'bg-green-500',   pill: 'bg-green-50 text-green-700 border-green-100'   },
  amber:   { bar: 'bg-amber-500',   pill: 'bg-amber-50 text-amber-700 border-amber-100'   },
  rose:    { bar: 'bg-rose-500',    pill: 'bg-rose-50 text-rose-700 border-rose-100'       },
  orange:  { bar: 'bg-orange-500',  pill: 'bg-orange-50 text-orange-700 border-orange-100'},
  pink:    { bar: 'bg-pink-500',    pill: 'bg-pink-50 text-pink-700 border-pink-100'       },
  teal:    { bar: 'bg-teal-500',    pill: 'bg-teal-50 text-teal-700 border-teal-100'       },
  slate:   { bar: 'bg-slate-400',   pill: 'bg-slate-100 text-slate-600 border-slate-200'  },
}

function renderValue(value) {
  if (value == null || value === '') return <span className="text-gray-300 italic">—</span>
  if (typeof value === 'boolean') {
    return (
      <span className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full ${
        value ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-500'
      }`}>
        {value ? '✓ Yes' : '✗ No'}
      </span>
    )
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-gray-300 italic text-xs">None</span>
    return (
      <ul className="space-y-1">
        {value.map((item, i) => (
          <li key={i} className="flex items-start gap-1.5 text-xs text-gray-700">
            <span className="text-gray-300 mt-0.5 flex-shrink-0">›</span>
            <span>{typeof item === 'object' && item !== null ? JSON.stringify(item) : String(item)}</span>
          </li>
        ))}
      </ul>
    )
  }
  if (typeof value === 'object') {
    return (
      <dl className="space-y-1.5 pl-3 border-l-2 border-gray-100">
        {Object.entries(value).map(([k, v]) => (
          <div key={k} className="flex flex-col gap-0.5">
            <dt className="text-xs text-gray-400 font-medium">{k.replace(/_/g, ' ')}</dt>
            <dd className="text-xs text-gray-700 pl-1">{renderValue(v)}</dd>
          </div>
        ))}
      </dl>
    )
  }
  return <span className="text-xs text-gray-800">{String(value)}</span>
}

export default function IntelligenceCard({ category, title, data, confidence, defaultOpen = false, field_sources = {} }) {
  const [open, setOpen] = useState(defaultOpen)
  const config = CATEGORY_CONFIG[category] || { label: title || category?.replace(/_/g, ' ') || 'Data', color: 'slate' }
  const colors = COLOR_MAP[config.color] || COLOR_MAP.slate
  const EXCLUDED_KEYS = new Set(['confidence', 'field_sources'])
  const fields = data && typeof data === 'object' ? Object.entries(data).filter(([k]) => !EXCLUDED_KEYS.has(k)) : []
  const hasData = fields.length > 0

  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-hidden">
      <div className={`h-0.5 ${colors.bar}`} />
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-4 py-3.5 hover:bg-gray-50/80 transition-colors"
      >
        <div className="flex items-center gap-2.5">
          <span className={`text-xs font-semibold px-2.5 py-1 rounded-md border ${colors.pill}`}>
            {config.label}
          </span>
          {confidence != null && (
            <span className="text-xs text-gray-400">{Math.round(confidence * 100)}% conf.</span>
          )}
          {!hasData && <span className="text-xs text-gray-300 italic">No data</span>}
        </div>
        <svg
          className={`w-4 h-4 text-gray-300 transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
          fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {open && (
        <div className="px-4 pb-4 pt-0.5 border-t border-gray-50">
          {!hasData ? (
            <p className="text-sm text-gray-400 italic py-3">No data available for this category.</p>
          ) : (
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-4 pt-3">
              {fields.map(([key, val]) => {
                const citationUrls = Array.isArray(field_sources[key]) ? field_sources[key] : []
                return (
                  <div key={key} className="min-w-0">
                    <dt className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1.5">
                      {key.replace(/_/g, ' ')}
                    </dt>
                    <dd className="flex items-start gap-0 flex-wrap">
                      {renderValue(val)}
                      {citationUrls.length > 0 && (
                        <CitationBadge fieldKey={key} urls={citationUrls} />
                      )}
                    </dd>
                  </div>
                )
              })}
            </dl>
          )}
        </div>
      )}
    </div>
  )
}
