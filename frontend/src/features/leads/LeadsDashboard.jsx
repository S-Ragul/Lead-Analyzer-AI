import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

const PAGE_SIZE = 20

async function fetchLeads(offset) {
  const res = await fetch(`/api/v1/lead?limit=${PAGE_SIZE}&offset=${offset}`)
  if (!res.ok) throw new Error('Failed to fetch leads')
  return res.json()
}

function ScoreBadge({ score }) {
  if (score == null) return <span className="text-slate-600 text-xs">—</span>
  const color =
    score >= 70 ? 'bg-emerald-500/15 text-emerald-400 ring-emerald-500/20'
    : score >= 40 ? 'bg-amber-500/15 text-amber-400 ring-amber-500/20'
    : 'bg-rose-500/15 text-rose-400 ring-rose-500/20'
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-semibold ring-1 ${color}`}>
      {score}
    </span>
  )
}

function StatusPill({ status }) {
  const color =
    status === 'completed' ? 'bg-emerald-500/10 text-emerald-400 ring-emerald-500/20'
    : status === 'partial' ? 'bg-amber-500/10 text-amber-400 ring-amber-500/20'
    : 'bg-slate-500/10 text-slate-400 ring-slate-500/20'
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium ring-1 ${color}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${status === 'completed' ? 'bg-emerald-400' : status === 'partial' ? 'bg-amber-400' : 'bg-slate-400'}`} />
      {status}
    </span>
  )
}

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

export default function LeadsDashboard() {
  const [page, setPage] = useState(0)
  const offset = page * PAGE_SIZE

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['leads', offset],
    queryFn: () => fetchLeads(offset),
    keepPreviousData: true,
  })

  const leads = data?.leads ?? []
  const total = data?.total ?? 0
  const totalPages = Math.ceil(total / PAGE_SIZE)

  return (
    <div className="min-h-full bg-gray-50">
      {/* Header */}
      <div className="bg-white border-b border-gray-200 px-8 py-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold text-gray-900">Leads Dashboard</h1>
            <p className="text-sm text-gray-500 mt-0.5">
              {total > 0 ? `${total} lead${total !== 1 ? 's' : ''} analyzed` : 'No leads yet'}
            </p>
          </div>
          <Link
            to="/"
            className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg transition-colors"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
            </svg>
            New Lead
          </Link>
        </div>
      </div>

      <div className="px-8 py-6">
        {isLoading && (
          <div className="flex items-center justify-center py-24">
            <div className="flex flex-col items-center gap-3">
              <div className="w-8 h-8 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
              <p className="text-sm text-gray-500">Loading leads...</p>
            </div>
          </div>
        )}

        {isError && (
          <div className="flex items-center justify-center py-24">
            <div className="text-center">
              <p className="text-gray-500 mb-3">Failed to load leads</p>
              <button onClick={refetch} className="text-sm text-indigo-600 hover:underline">Retry</button>
            </div>
          </div>
        )}

        {!isLoading && !isError && leads.length === 0 && (
          <div className="flex flex-col items-center justify-center py-24 text-center">
            <div className="w-14 h-14 rounded-2xl bg-indigo-50 flex items-center justify-center mb-4">
              <svg className="w-7 h-7 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 3v11.25A2.25 2.25 0 006 16.5h2.25M3.75 3h-1.5m1.5 0h16.5m0 0h1.5m-1.5 0v11.25A2.25 2.25 0 0118 16.5h-2.25m-7.5 0h7.5m-7.5 0l-1 3m8.5-3l1 3" />
              </svg>
            </div>
            <p className="text-gray-900 font-medium mb-1">No leads analyzed yet</p>
            <p className="text-sm text-gray-500 mb-4">Submit a lead to see it here</p>
            <Link to="/" className="text-sm text-indigo-600 hover:underline font-medium">Analyze your first lead →</Link>
          </div>
        )}

        {!isLoading && !isError && leads.length > 0 && (
          <>
            {/* Table */}
            <div className="bg-white rounded-xl border border-gray-200 overflow-hidden shadow-sm">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100 bg-gray-50">
                    <th className="text-left px-5 py-3.5 text-xs font-semibold text-gray-500 uppercase tracking-wide">Company</th>
                    <th className="text-left px-5 py-3.5 text-xs font-semibold text-gray-500 uppercase tracking-wide">Domain</th>
                    <th className="text-left px-5 py-3.5 text-xs font-semibold text-gray-500 uppercase tracking-wide">Industry</th>
                    <th className="text-left px-5 py-3.5 text-xs font-semibold text-gray-500 uppercase tracking-wide">Score</th>
                    <th className="text-left px-5 py-3.5 text-xs font-semibold text-gray-500 uppercase tracking-wide">Status</th>
                    <th className="text-left px-5 py-3.5 text-xs font-semibold text-gray-500 uppercase tracking-wide">Sources</th>
                    <th className="text-left px-5 py-3.5 text-xs font-semibold text-gray-500 uppercase tracking-wide">Analyzed</th>
                    <th className="px-5 py-3.5" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {leads.map((lead) => (
                    <tr key={lead.lead_id} className="hover:bg-gray-50/70 transition-colors group">
                      <td className="px-5 py-4">
                        <div>
                          <p className="font-medium text-gray-900">{lead.company_name || '—'}</p>
                          <p className="text-xs text-gray-400 mt-0.5 font-mono">{lead.lead_id}</p>
                        </div>
                      </td>
                      <td className="px-5 py-4 text-gray-600">{lead.domain}</td>
                      <td className="px-5 py-4 text-gray-600 max-w-[180px] truncate">{lead.industry || '—'}</td>
                      <td className="px-5 py-4"><ScoreBadge score={lead.opportunity_score} /></td>
                      <td className="px-5 py-4"><StatusPill status={lead.status} /></td>
                      <td className="px-5 py-4">
                        <div className="flex flex-wrap gap-1">
                          {(lead.sources_used || []).map((s) => (
                            <span key={s} className="px-1.5 py-0.5 bg-slate-100 text-slate-500 text-xs rounded font-mono">{s}</span>
                          ))}
                        </div>
                      </td>
                      <td className="px-5 py-4 text-gray-500 text-xs whitespace-nowrap">{formatDate(lead.analyzed_at)}</td>
                      <td className="px-5 py-4 text-right">
                        <Link
                          to={`/results/lead/${lead.lead_id}`}
                          className="opacity-0 group-hover:opacity-100 inline-flex items-center gap-1 text-xs text-indigo-600 hover:text-indigo-800 font-medium transition-opacity"
                        >
                          View report
                          <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3" />
                          </svg>
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between mt-4">
                <p className="text-sm text-gray-500">
                  Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
                </p>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setPage(p => Math.max(0, p - 1))}
                    disabled={page === 0}
                    className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg text-gray-600 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                  >
                    Previous
                  </button>
                  <span className="text-sm text-gray-500">Page {page + 1} of {totalPages}</span>
                  <button
                    onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))}
                    disabled={page >= totalPages - 1}
                    className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg text-gray-600 hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
