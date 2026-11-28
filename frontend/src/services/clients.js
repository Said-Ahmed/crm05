import { mutateWithCsrf, request } from './api.js'
import { serializeListParams } from '../modules/clients/listParams.js'

export const listClients = (params, signal) => request(`/clients?${serializeListParams(params)}`, { signal })

export const getClient = (id, signal) => request(`/clients/${encodeURIComponent(id)}`, { signal })
export const createClient = (body) => mutateWithCsrf('/clients', body)
export const updateClient = (id, body) => mutateWithCsrf(`/clients/${encodeURIComponent(id)}`, body, 'PATCH')
export const listClientContacts = (id, page, signal) => request(`/clients/${encodeURIComponent(id)}/contacts?page=${page}&page_size=20`, { signal })
export const createContact = (body) => mutateWithCsrf('/contacts', body)
export const updateContact = (id, body) => mutateWithCsrf(`/contacts/${encodeURIComponent(id)}`, body, 'PATCH')
