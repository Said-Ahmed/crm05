import { expect, test } from 'vitest'
import { clientDefaults, clientPayload, clientSchema, contactDefaults, contactPayload, contactSchema, listReturnUrl } from '../modules/clients/forms.js'

test('payloads trim, clear optional values and exclude server fields', () => {
  const values = clientSchema.parse({ ...clientDefaults(), display_name: ' Клиент ', id: 'untrusted', created_by: 'untrusted' })
  const body = clientPayload(values)
  expect(body.display_name).toBe('Клиент')
  expect(body.email).toBeNull()
  expect(body).not.toHaveProperty('id')
  expect(body).not.toHaveProperty('created_by')
  expect(contactPayload(contactSchema.parse({ ...contactDefaults(), first_name: ' Имя ' }), 'client-1')).toMatchObject({ first_name: 'Имя', client_id: 'client-1', email: null })
})

test.each([['display_name', 251], ['company_name', 251], ['first_name', 121], ['last_name', 121], ['tax_id', 101], ['phone', 51], ['city', 121], ['email', 321]])('client rejects oversized %s', (field, length) => {
  expect(clientSchema.safeParse({ ...clientDefaults(), display_name: 'Клиент', [field]: 'a'.repeat(length) }).success).toBe(false)
})

test('optional names stay optional, archived status cannot be submitted as a normal edit', () => {
  expect(clientSchema.safeParse({ ...clientDefaults({}, 'individual'), display_name: 'Физлицо' }).success).toBe(true)
  expect(clientSchema.safeParse({ ...clientDefaults(), display_name: 'Клиент', status: 'archived' }).success).toBe(false)
  expect(contactSchema.safeParse({ ...contactDefaults(), first_name: ' ' }).success).toBe(false)
  expect(contactSchema.safeParse({ ...contactDefaults(), first_name: 'Имя', position: 'a'.repeat(151) }).success).toBe(false)
})

test('return navigation accepts only the client list route', () => {
  for (const listUrl of ['https://example.com', '//example.com', '/clients/elsewhere', '/clients-malicious']) expect(listReturnUrl({ listUrl })).toBe('/clients')
  expect(listReturnUrl({ listUrl: '/clients?q=Иван&page=2' })).toBe('/clients?q=Иван&page=2')
})
