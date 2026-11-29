import { z } from 'zod'

export const amountSchema = z.string().trim().regex(/^\d{1,13}(?:\.\d{1,2})?$/, 'Введите неотрицательную сумму: до 13 цифр и 2 знаков после точки')
export const dealSchema = z.object({
  title: z.string().trim().min(1, 'Обязательное поле').max(250, 'Максимум 250 символов'),
  client_id: z.string().min(1, 'Выберите клиента'), contact_id: z.string(), owner_user_id: z.string(),
  amount: amountSchema, currency: z.string(), description: z.string(),
  expected_close_date: z.string().refine((v) => !v || /^\d{4}-\d{2}-\d{2}$/.test(v), 'Введите дату'),
})
export const defaults = (row, clientId = '') => ({
  title: row?.title || '', client_id: row?.client_id || clientId, contact_id: row?.contact_id || '',
  owner_user_id: row?.owner_user_id || '', amount: row?.amount || '0.00', currency: row?.currency || '',
  expected_close_date: row?.expected_close_date || '', description: row?.description || '',
})
export function payload(values, initial, canAssign) {
  const body = { ...values, contact_id: values.contact_id || null,
    expected_close_date: values.expected_close_date || null, description: values.description.trim() || null }
  if (!canAssign || !body.owner_user_id) delete body.owner_user_id
  if (!body.currency) delete body.currency
  if (!initial) return body
  return Object.fromEntries(Object.entries(body).filter(([key, value]) => value !== (initial[key] ?? null)))
}
