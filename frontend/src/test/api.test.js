import { expect, test, vi } from 'vitest'
import { request } from '../services/api.js'

test('request passes cancellation signal and preserves AbortError', async () => {
  const controller = new AbortController()
  const error = new DOMException('aborted', 'AbortError')
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(error))
  await expect(request('/clients', { signal: controller.signal })).rejects.toBe(error)
  expect(fetch.mock.calls[0][1].signal).toBe(controller.signal)
})

test('non-JSON response does not expose HTML or internal paths', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>internal server details</html>', { status: 502 })))
  await expect(request('/clients')).rejects.toMatchObject({ status: 502, message: 'Сервер вернул неожиданный ответ.' })
})
