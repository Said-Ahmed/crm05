import { expect, test } from 'vitest'
import { readListParams, serializeListParams } from '../modules/clients/listParams.js'

test('invalid URL values never become unsupported API parameters', () => {
  expect(readListParams(new URLSearchParams('page=-1&page_size=101&sort_by=__proto__&sort_order=oops&status=unknown&client_type=unknown'))).toEqual({
    q: '', page: 1, page_size: 20, sort_by: 'created_at', sort_order: 'asc', status: '', client_type: '',
  })
  for (const page of ['1.5', 'Infinity', '9007199254740992', '0', '1e3']) {
    expect(readListParams(new URLSearchParams({ page })).page).toBe(1)
  }
})

test('literal search survives URL round trip and respects API length', () => {
  const params = readListParams(new URLSearchParams({ q: ' %_\\ & + Иван ', page_size: '7' }))
  expect(readListParams(serializeListParams(params))).toEqual(params)
  expect(params.q).toBe('%_\\ & + Иван')
  expect(params.page_size).toBe(7)
  expect(readListParams(new URLSearchParams({ q: 'a'.repeat(321) })).q).toHaveLength(320)
})
