import { z } from 'zod'
export const documentTypes = { contract: 'Договор', commercial_offer: 'Коммерческое предложение', invoice: 'Счёт' }
export const invoiceStatuses = { draft: 'Черновик', issued: 'Выставлен', paid: 'Оплачен', cancelled: 'Отменён' }
export const dateField = z.string().refine((value) => !value || (/^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value))), 'Введите дату')
export const contractSchema = z.object({ contract_number: z.string().trim().max(100, 'Не более 100 символов'), contract_date: dateField, valid_until: dateField })
  .refine((v) => !v.contract_date || !v.valid_until || v.valid_until >= v.contract_date, { path: ['valid_until'], message: 'Окончание раньше даты договора' })
export const contractValues = (row = {}) => ({ contract_number: row.contract_number || '', contract_date: row.contract_date || '', valid_until: row.valid_until || '' })
export const contractPayload = (values) => Object.fromEntries(Object.entries(values).map(([k,v]) => [k,v || null]))
export function documentReturnUrl(state) {
  const path = state?.documentReturnUrl
  if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//') || path.includes('\\')) return '/documents'
  const url = new URL(path, 'https://crm.invalid')
  return url.origin === 'https://crm.invalid' && (/^\/(documents|contracts|clients|deals|invoices)(\/[^/]+)?$/.test(url.pathname)) ? url.pathname + url.search : '/documents'
}
export async function refreshDocuments(client, actorId) {
  await client.cancelQueries({ predicate: (q) => ['documents','document','contracts','contract','contract-invoices','invoice-options'].includes(q.queryKey[0]) })
  if (client.getQueryData(['session'])?.id !== actorId) return false
  await Promise.all(['documents','document','contracts','contract','contract-invoices','invoice-options'].map((key) => client.invalidateQueries({ queryKey: [key] })))
  return client.getQueryData(['session'])?.id === actorId
}

export const readableData = (query) => query.isError && !(query.error.status === 0 || query.error.status >= 500) ? null : query.data
