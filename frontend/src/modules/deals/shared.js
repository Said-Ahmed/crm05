import { useQueries, useQueryClient } from '@tanstack/react-query'
import { getCurrencies, getStages } from '../../services/deals.js'
import { useSessionError } from '../auth/useSessionError.js'

export function useCatalogs() {
  const queries = useQueries({ queries: [
    { queryKey: ['deal-stages'], queryFn: ({ signal }) => getStages(signal), retry: false },
    { queryKey: ['currencies'], queryFn: ({ signal }) => getCurrencies(signal), retry: false },
  ] })
  useSessionError((queries.find((q) => q.error?.status === 401) || queries.find((q) => q.error))?.error)
  return { stages: queries[0].data || [], currencies: queries[1].data || [], queries }
}
export function useActor() { return useQueryClient().getQueryData(['session']) }
export const privileged = (actor) => ['admin', 'manager'].includes(actor?.role)
export const canEdit = (actor, deal) => !deal.archived_at && (privileged(actor) || deal.owner_user_id === actor?.id)
export const canMove = (actor, deal, target) => Boolean(canEdit(actor, deal) && target.is_active && (privileged(actor) || !deal.closed_at || target.is_won || target.is_lost))
export const stageName = (stages, id) => stages.find((s) => s.id === id)?.name || 'Этап недоступен'
export const money = (value, currency) => `${String(value)} ${currency}`
export const utcTime = (value) => value ? `${value.replace(/\.\d+(?=Z$|\+00:00$)/, '').replace('T', ' ').replace(/(?:Z|\+00:00)$/, '')} UTC` : '—'
export function returnUrl(state) {
  const value = state?.dealReturnUrl
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//') || value.includes('\\')) return '/deals'
  const url = new URL(value, 'https://crm.invalid')
  if (url.origin !== 'https://crm.invalid') return '/deals'
  if (url.pathname === '/deals' || (/^\/clients\/[^/]+$/.test(url.pathname) && url.searchParams.get('tab') === 'deals')) return url.pathname + url.search
  return '/deals'
}

export async function publishDeal(client, record, actorId) {
  await client.cancelQueries({ queryKey: ['deal', record.id] })
  if (client.getQueryData(['session'])?.id !== actorId) return false
  client.setQueryData(['deal', record.id], record)
  await Promise.all([
    client.invalidateQueries({ queryKey: ['deals'] }),
    client.invalidateQueries({ queryKey: ['client-deals'] }),
    client.invalidateQueries({ queryKey: ['deal-history', record.id] }),
  ])
  return client.getQueryData(['session'])?.id === actorId
}

export const parsePage = (value) => Number.isSafeInteger(Number(value)) && Number(value) > 0 ? Number(value) : 1
