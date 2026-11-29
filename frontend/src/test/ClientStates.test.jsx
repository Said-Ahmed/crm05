import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from '../App.jsx'

let handler, client, writes
const actor = { id: 'actor', full_name: 'Длинное имя менеджера', role: 'sales' }
const record = { id: 'c', display_name: 'Компания', client_type: 'company', status: 'active', archived_at: null }
const contact = { id: 'contact', first_name: 'Анна', client_id: 'c', is_primary: false, archived_at: null }
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const failure = (status = 503) => json({ error: { message: 'Сервис временно недоступен', code: 'ERROR', details: [] } }, status)
function baseline(url, options) {
  if (url.pathname.endsWith('/auth/me')) return json(actor)
  if (url.pathname.endsWith('/auth/csrf')) return json({ csrf_token: 'token' })
  if (options.method !== 'GET') { writes++; return json(url.pathname.endsWith('/contacts') ? contact : record, 201) }
  if (url.pathname.endsWith('/clients/c/contacts')) return json({ items: [contact], total: 1, page: 1, page_size: 20 })
  if (url.pathname.endsWith('/clients/c')) return json(record)
  return json({ items: [record], total: 1, page: 1, page_size: 20 })
}
function mount(path = '/clients', state, cachedSession) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } } })
  if (cachedSession) { client.setQueryData(['session'], actor); client.setQueryData(['client', 'private'], { display_name: 'Private' }) }
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[{ pathname: path.split('?')[0], search: path.includes('?') ? '?' + path.split('?')[1] : '', state }]}><App /></MemoryRouter></QueryClientProvider>)
}
beforeEach(() => {
  writes = 0; handler = baseline
  vi.stubGlobal('fetch', vi.fn(async (input, options) => handler(new URL(input), options)))
})
afterEach(() => client?.clear())

test.each([
  ['/clients', 'Клиенты'], ['/clients/new/company', 'Новая компания'],
  ['/clients/new/individual', 'Новое физическое лицо'], ['/clients/c/edit', 'Редактирование клиента'],
  ['/clients/c', 'Компания'], ['/clients/c?tab=contacts', 'Компания'],
  ['/clients/new/unknown', 'Новый клиент'], ['/not-found', 'Страница не найдена'],
])('route %s has one main landmark, heading, skip target and page title', async (path, heading) => {
  mount(path)
  const h1 = await screen.findByRole('heading', { level: 1, name: heading })
  await waitFor(() => expect(h1).toHaveFocus())
  expect(screen.getAllByRole('main')).toHaveLength(1)
  expect(screen.getByRole('main')).toHaveAttribute('id', 'main-content')
  expect(screen.getByRole('link', { name: 'К основному содержимому' })).toHaveAttribute('href', '#main-content')
  expect(document.title).toBe(`${heading} — CRM`)
})

test('search keeps keyboard focus when Enter updates parameters', async () => {
  mount()
  await screen.findByRole('table')
  const input = screen.getByLabelText('Поиск клиентов')
  await userEvent.type(input, 'Иван{Enter}')
  await waitFor(() => expect(fetch.mock.calls.some(([url]) => new URL(url).searchParams.get('q') === 'Иван')).toBe(true))
  expect(screen.getByLabelText('Поиск клиентов')).toHaveFocus()
})

test('table scrolling region is focusable and columns expose sort state', async () => {
  mount()
  await screen.findByRole('table')
  const region = screen.getByRole('region', { name: 'Прокрутка списка клиентов' })
  expect(region).toHaveAttribute('tabindex', '0')
  const sort = within(region).getByRole('button', { name: 'Клиент', exact: true })
  sort.focus()
  await userEvent.keyboard('{Enter}')
  await waitFor(() => expect(screen.getByRole('columnheader', { name: 'Клиент' })).toHaveAttribute('aria-sort', 'ascending'))
  expect(screen.getByRole('navigation', { name: 'Страницы клиентов' })).toBeVisible()
})

test('tabs switch with keyboard and the selected panel is focusable', async () => {
  mount('/clients/c')
  await screen.findByRole('heading', { name: 'Компания' })
  screen.getByRole('tab', { name: 'Общая информация' }).focus()
  await userEvent.keyboard('{ArrowRight}{Enter}')
  await screen.findByText('Анна')
  expect(screen.getByRole('tab', { name: 'Контактные лица' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('tabpanel')).toHaveAttribute('tabindex', '0')
  expect(screen.getByRole('region', { name: 'Прокрутка контактов клиента' })).toHaveAttribute('tabindex', '0')
})

test('invalid form focuses required field and associates its error', async () => {
  mount('/clients/new/company')
  await screen.findByRole('heading', { name: 'Новая компания' })
  await userEvent.click(screen.getByRole('button', { name: 'Сохранить', exact: true }))
  await screen.findByText('Обязательное поле')
  const name = screen.getByLabelText(/Отображаемое название/)
  expect(name).toHaveFocus()
  expect(name).toHaveAttribute('aria-invalid', 'true')
  expect(name).toHaveAccessibleDescription('Обязательное поле')
  expect(writes).toBe(0)
})

test('contact dialog keyboard escape restores opener focus', async () => {
  mount('/clients/c?tab=contacts')
  await screen.findByText('Анна')
  const opener = screen.getByRole('button', { name: 'Добавить контакт' })
  await userEvent.click(opener)
  await screen.findByRole('dialog', { name: 'Новый контакт' })
  await userEvent.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(opener).toHaveFocus()
})

test('saving status is announced; contact success is polite and dismissible', async () => {
  let finish
  handler = (url, options) => url.pathname.endsWith('/contacts') && options.method === 'POST' ? new Promise((resolve) => { finish = () => resolve(json(contact, 201)) }) : baseline(url, options)
  mount('/clients/c?tab=contacts')
  await screen.findByText('Анна')
  await userEvent.click(screen.getByRole('button', { name: 'Добавить контакт' }))
  await userEvent.type(screen.getByLabelText(/^Имя/), 'Борис')
  await userEvent.click(screen.getByRole('button', { name: 'Сохранить контакт' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Сохранение контакта…')
  finish()
  const success = (await screen.findByText('Контакт сохранён.')).closest('[role="status"]')
  expect(success).toHaveAttribute('role', 'status')
  await userEvent.click(within(success).getByRole('button', { name: 'Закрыть сообщение' }))
  expect(screen.queryByText('Контакт сохранён.')).not.toBeInTheDocument()
})

test('dismissed client success does not reappear when changing tabs', async () => {
  mount('/clients/c', { success: 'Клиент создан.' })
  const success = (await screen.findByText('Клиент создан.')).closest('[role="status"]')
  expect(success).toHaveAttribute('role', 'status')
  await userEvent.click(within(success).getByRole('button', { name: 'Закрыть сообщение' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Контактные лица' }))
  await screen.findByText('Анна')
  expect(screen.queryByText('Клиент создан.')).not.toBeInTheDocument()
})

test('session loss from /auth/me clears private data and shows login main landmark', async () => {
  handler = (url, options) => url.pathname.endsWith('/auth/me') ? failure(401) : baseline(url, options)
  mount('/clients/c', undefined, true)
  await screen.findByRole('heading', { name: 'Вход в CRM' })
  await waitFor(() => expect(client.getQueriesData({ queryKey: ['client'] })).toHaveLength(0))
  expect(screen.getAllByRole('main')).toHaveLength(1)
})

test('failed contact read can retry and empty results are announced', async () => {
  let failed = true
  handler = (url, options) => url.pathname.endsWith('/clients/c/contacts') ? failed ? failure() : json({ items: [], total: 0, page: 1, page_size: 20 }) : baseline(url, options)
  mount('/clients/c?tab=contacts')
  await screen.findByRole('alert')
  failed = false
  await userEvent.click(screen.getByRole('button', { name: 'Повторить' }))
  await screen.findByText('Контактов пока нет.')
  expect(screen.getByText('Контактов пока нет.')).toHaveAttribute('role', 'status')
})

test('background refresh announces loading and errors without showing stale records', async () => {
  mount()
  await screen.findByRole('link', { name: 'Компания', exact: true })
  let finish
  handler = (url, options) => url.pathname.endsWith('/clients') ? new Promise((resolve) => { finish = () => resolve(failure()) }) : baseline(url, options)
  let refresh
  await act(async () => { refresh = client.invalidateQueries({ queryKey: ['clients'] }) })
  expect(await screen.findByText('Обновление данных…')).toHaveAttribute('role', 'status')
  await act(async () => { finish(); await refresh })
  await screen.findByRole('alert')
  expect(screen.queryByRole('link', { name: 'Компания', exact: true })).not.toBeInTheDocument()
})

test('temporary background read failure preserves an unsaved edit form', async () => {
  mount('/clients/c/edit')
  const input = await screen.findByLabelText(/Отображаемое название/)
  await userEvent.clear(input)
  await userEvent.type(input, 'Несохранённый черновик')
  handler = (url, options) => url.pathname.endsWith('/clients/c') && options.method === 'GET' ? failure() : baseline(url, options)
  await act(async () => { await client.invalidateQueries({ queryKey: ['client', 'c'] }) })
  await screen.findByRole('alert')
  expect(screen.getByLabelText(/Отображаемое название/)).toHaveValue('Несохранённый черновик')
  expect(screen.getByRole('button', { name: 'Сохранить', exact: true })).toBeEnabled()
  expect(writes).toBe(0)
})
