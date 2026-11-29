import { request, mutateWithCsrf } from './api.js'
import { queryString } from './deals.js'
const enc = encodeURIComponent
export const listDocuments = (params, signal) => request(`/documents?${queryString(params)}`, { signal })
export const getDocument = (id, signal) => request(`/documents/${enc(id)}`, { signal })
export const clientDocuments = (id, page, signal) => request(`/clients/${enc(id)}/documents?page=${page}&page_size=20`, { signal })
export const uploadDocument = (body) => mutateWithCsrf('/documents/upload', body)
export const downloadDocument = (id, signal) => request(`/documents/${enc(id)}/download`, { signal, responseType: 'blob' })
export const listContracts = (params, signal) => request(`/contracts?${queryString(params)}`, { signal })
export const getContract = (id, signal) => request(`/contracts/${enc(id)}`, { signal })
export const createContract = (body) => mutateWithCsrf('/contracts', body)
export const updateContract = (id, body) => mutateWithCsrf(`/contracts/${enc(id)}`, body, 'PATCH')
export const contractInvoices = (id, page, signal) => request(`/contracts/${enc(id)}/invoices?page=${page}&page_size=20`, { signal })
export const invoiceOptions = (clientId, page, signal) => request(`/invoices?${queryString({ client_id: clientId, page, page_size: 20 })}`, { signal })
export const getInvoice = (id, signal) => request(`/invoices/${enc(id)}`, { signal })
export const linkInvoice = (contract, invoice) => mutateWithCsrf(`/contracts/${enc(contract)}/invoices/${enc(invoice)}`)
export const unlinkInvoice = (contract, invoice) => mutateWithCsrf(`/contracts/${enc(contract)}/invoices/${enc(invoice)}`, undefined, 'DELETE')
