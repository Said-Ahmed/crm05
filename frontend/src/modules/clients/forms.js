import { z } from 'zod'

const optionalText = (max) => (max ? z.string().trim().max(max, `Не более ${max} символов`) : z.string().trim())
const email = optionalText(320).refine((value) => !value || /^[^\s@]+@[^\s@]+\.[^\s@]+$/u.test(value), 'Введите корректный email')
export const clientFields = [
  ['display_name', 'Отображаемое название', 250], ['company_name', 'Название компании', 250],
  ['first_name', 'Имя', 120], ['last_name', 'Фамилия', 120], ['legal_name', 'Юридическое название', 250],
  ['tax_id', 'Налоговый номер', 100], ['phone', 'Телефон', 50], ['email', 'Email', 320],
  ['city', 'Город', 120], ['address', 'Адрес'], ['notes', 'Комментарий'],
]
export const contactFields = [
  ['first_name', 'Имя', 120], ['last_name', 'Фамилия', 120], ['position', 'Должность', 150],
  ['phone', 'Телефон', 50], ['email', 'Email', 320],
]
const required = (max) => z.string().trim().min(1, 'Обязательное поле').max(max, `Не более ${max} символов`)
export const clientSchema = z.object({
  ...Object.fromEntries(clientFields.map(([name, , max]) => [name, optionalText(max)])),
  display_name: required(250), email,
  client_type: z.enum(['company', 'individual']), status: z.enum(['potential', 'active', 'regular', 'inactive']),
})
export const contactSchema = z.object({
  ...Object.fromEntries(contactFields.map(([name, , max]) => [name, optionalText(max)])),
  first_name: required(120), email, is_primary: z.boolean(),
})

export function clientDefaults(record = {}, type = 'company') {
  return { ...Object.fromEntries(clientFields.map(([name]) => [name, record[name] ?? ''])),
    client_type: record.client_type || type, status: record.status || 'potential' }
}
export function contactDefaults(record = {}) {
  return { ...Object.fromEntries(contactFields.map(([name]) => [name, record[name] ?? ''])), is_primary: record.is_primary || false }
}

// Explicit editable fields only; empty optional inputs clear nullable values.
export function clientPayload(values, original) {
  const payload = { ...values }
  for (const [name] of clientFields) if (name !== 'display_name' && payload[name] === '') payload[name] = null
  return original ? changedFields(payload, original) : payload
}
export function contactPayload(values, clientId, original) {
  const payload = { ...values }
  for (const [name] of contactFields) if (name !== 'first_name' && payload[name] === '') payload[name] = null
  return original ? changedFields(payload, original) : { ...payload, client_id: clientId }
}
function changedFields(payload, original) {
  return Object.fromEntries(Object.entries(payload).filter(([key, value]) => value !== (original[key] ?? null)))
}
export function applyFieldErrors(error, setError, fields) {
  for (const detail of error.details || []) {
    const name = detail.field?.replace(/^body\./, '')
    if (fields.includes(name)) setError(name, { type: 'server', message: detail.message })
  }
}
export function listReturnUrl(state) {
  const url = state?.listUrl
  return typeof url === 'string' && (url === '/clients' || url.startsWith('/clients?')) ? url : '/clients'
}
