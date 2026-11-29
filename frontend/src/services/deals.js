import { mutateWithCsrf, request } from './api.js'

export const queryString = (params = {}) => new URLSearchParams(Object.entries(params).filter(([, value]) => value !== '' && value !== undefined && value !== null)).toString()
const idPath = (id) => `/deals/${encodeURIComponent(id)}`
export const listDeals = (params, signal) => request(`/deals?${queryString(params)}`, { signal })
export const getDeal = (id, signal) => request(idPath(id), { signal })
export const createDeal = (body) => mutateWithCsrf('/deals', body)
export const updateDeal = (id, body) => mutateWithCsrf(idPath(id), body, 'PATCH')
export const changeDealStage = (id, body) => mutateWithCsrf(`${idPath(id)}/stage`, body, 'PATCH')
export const getHistory = (id, page, signal) => request(`${idPath(id)}/stage-history?page=${page}&page_size=20`, { signal })
export const listClientDeals = (id, page, signal) => request(`/clients/${encodeURIComponent(id)}/deals?page=${page}&page_size=20`, { signal })
export const getDealOptions = (signal) => request('/deals/options', { signal })
export const ownerOptions = (params, signal) => request(`/deals/options/owners?${queryString(params)}`, { signal })
export const clientOptions = (params, signal) => request(`/clients?${queryString(params)}`, { signal })
export const contactOptions = (params, signal) => request(`/contacts?${queryString(params)}`, { signal })
async function catalog(path, signal) {
  const result = []
  for (let page = 1; ; page++) {
    const data = await request(`${path}?page=${page}&page_size=20`, { signal })
    result.push(...data.items)
    if (result.length >= data.total || !data.items.length) return result
  }
}
export const getStages = (signal) => catalog('/deal-stages', signal)
export const getCurrencies = (signal) => catalog('/currencies', signal)
