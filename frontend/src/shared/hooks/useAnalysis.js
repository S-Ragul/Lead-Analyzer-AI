import { useMutation, useQuery } from '@tanstack/react-query'
import { api } from '../api.js'

export function useAnalyzeLead() {
  return useMutation({
    mutationFn: (payload) => api.analyzeLead(payload),
  })
}

export function useAnalyzeProspect() {
  return useMutation({
    mutationFn: (payload) => api.analyzeProspect(payload),
  })
}

export function useAnalyzeOpportunity() {
  return useMutation({
    mutationFn: (payload) => api.analyzeOpportunity(payload),
  })
}

export function useGetLead(leadId, options = {}) {
  return useQuery({
    queryKey: ['lead', leadId],
    queryFn: () => api.getLead(leadId),
    enabled: !!leadId,
    ...options,
  })
}

export function useGetProspect(prospectId, options = {}) {
  return useQuery({
    queryKey: ['prospect', prospectId],
    queryFn: () => api.getProspect(prospectId),
    enabled: !!prospectId,
    ...options,
  })
}

export function useGetOpportunity(opportunityId, options = {}) {
  return useQuery({
    queryKey: ['opportunity', opportunityId],
    queryFn: () => api.getOpportunity(opportunityId),
    enabled: !!opportunityId,
    ...options,
  })
}
