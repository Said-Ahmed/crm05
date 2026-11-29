import { expect, test, vi } from 'vitest'
import { request } from '../services/api.js'
import { createClient, createContact, getClient, listClientContacts, listClients, updateClient, updateContact } from '../services/clients.js'

const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

test('all client reads use the common credentialed API, query encoding and AbortSignal', async () => {
  const controller = new AbortController()
  vi.stubGlobal('fetch', vi.fn().mockImplementation(async () => json({ items: [], total: 0 })))
  await listClients({ q: 'Иван & Co', status: 'active', page: 2, page_size: 20, sort_by: 'email', sort_order: 'desc' }, controller.signal)
  await getClient('client/id', controller.signal)
  await listClientContacts('client/id', 3, controller.signal)
  const calls = fetch.mock.calls
  expect(new URL(calls[0][0]).searchParams.get('q')).toBe('Иван & Co')
  expect(calls[1][0]).toBe('http://localhost:8000/api/v1/clients/client%2Fid')
  expect(calls[2][0]).toBe('http://localhost:8000/api/v1/clients/client%2Fid/contacts?page=3&page_size=20')
  for (const [, options] of calls) expect(options).toMatchObject({ credentials: 'include', cache: 'no-store', signal: controller.signal, method: 'GET' })
})

test('client and contact POST/PATCH obtain fresh CSRF and send exact payloads', async () => {
  let sequence = 0
  vi.stubGlobal('fetch', vi.fn().mockImplementation(async (url) => json(url.endsWith('/auth/csrf') ? { csrf_token: `token-${++sequence}` } : { id: 'saved' })))
  const payloads = [{ client_type: 'company', display_name: 'Компания' }, { email: null }, { client_id: 'c', first_name: 'Анна', is_primary: true }, { is_primary: false, position: null }]
  await createClient(payloads[0]); await updateClient('c', payloads[1]); await createContact(payloads[2]); await updateContact('contact', payloads[3])
  expect(fetch).toHaveBeenCalledTimes(8)
  const paths = ['/clients', '/clients/c', '/contacts', '/contacts/contact']
  paths.forEach((path, index) => {
    const [url, options] = fetch.mock.calls[index * 2 + 1]
    expect(url).toBe(`http://localhost:8000/api/v1${path}`)
    expect(options.method).toBe(index % 2 ? 'PATCH' : 'POST')
    expect(options.headers['X-CSRF-Token']).toBe(`token-${index + 1}`)
    expect(JSON.parse(options.body)).toEqual(payloads[index])
    expect(options.credentials).toBe('include')
  })
})

test('CSRF rejection stops the mutation and preserves server status/code/details', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json({ error: { code: 'CSRF_FAILED', message: 'Проверка CSRF не пройдена', details: [] } }, 403)))
  await expect(updateClient('id', { email: null })).rejects.toMatchObject({ status: 403, code: 'CSRF_FAILED', message: 'Проверка CSRF не пройдена', details: [] })
  expect(fetch).toHaveBeenCalledTimes(1)
})

test.each([null, 'unexpected', 23])('unexpected JSON payload %s produces a safe service error', async (body) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json(body, 502)))
  await expect(request('/clients')).rejects.toMatchObject({ status: 502, message: 'Сервер вернул неожиданный ответ.' })
})
