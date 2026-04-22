const BASE = '/api/v1'

async function request(method, path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `HTTP ${res.status}`)
  }
  return res.json()
}

export const api = {
  analyzeLead: (payload) => request('POST', '/lead/analyze', payload),
  getLead: (leadId) => request('GET', `/lead/${leadId}`),
  analyzeProspect: (payload) => request('POST', '/prospect/analyze', payload),
  getProspect: (prospectId) => request('GET', `/prospect/${prospectId}`),
  analyzeOpportunity: (payload) => request('POST', '/opportunity/analyze', payload),
  getOpportunity: (opportunityId) => request('GET', `/opportunity/${opportunityId}`),
}
