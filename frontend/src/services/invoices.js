import {request,mutateWithCsrf} from './api.js'
import {queryString} from './deals.js'
const path=id=>`/invoices/${encodeURIComponent(id)}`
export const listInvoices=(params,signal)=>request(`/invoices?${queryString(params)}`,{signal})
export const getInvoice=(id,signal)=>request(path(id),{signal})
export const createInvoice=body=>mutateWithCsrf('/invoices',body)
export const createFromDeal=(id,body)=>mutateWithCsrf(`/invoices/from-deal/${encodeURIComponent(id)}`,body)
export const updateInvoice=(id,body)=>mutateWithCsrf(path(id),body,'PATCH')
export const issueInvoice=id=>mutateWithCsrf(`${path(id)}/issue`)
export const markPaid=id=>mutateWithCsrf(`${path(id)}/mark-paid`)
export const cancelInvoice=(id,reason)=>mutateWithCsrf(`${path(id)}/cancel`,{reason})
export const downloadPdf=(id,signal)=>request(`${path(id)}/pdf`,{signal,responseType:'blob'})
export const invoiceContracts=(id,page,signal)=>request(`${path(id)}/contracts?page=${page}&page_size=20`,{signal})
export const clientInvoices=(id,page,signal)=>request(`/clients/${encodeURIComponent(id)}/invoices?page=${page}&page_size=20`,{signal})
export const getCompany=signal=>request('/settings/company',{signal})
export const updateCompany=body=>mutateWithCsrf('/settings/company',body,'PATCH')
export const previewInvoice=items=>mutateWithCsrf('/invoices/preview',{items})
export const invoiceHistory=(id,page,signal)=>request(`/invoices/${encodeURIComponent(id)}/history?page=${page}&page_size=20`,{signal})
