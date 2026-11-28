import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from '../App.jsx'

const actor = { id: 'user-1', full_name: 'Иван Петров', role: 'sales' }
const company = { id: 'client-1', display_name: 'ООО Пример', client_type: 'company', status: 'active', email: 'info@example.com', phone: '+7 999 000-00-00', tax_id: '1234567890', city: 'Москва' }
let handler, calls, queryClient
const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
const denied = (status = 401) => json({ error: { message: 'Требуется авторизация', code: 'UNAUTHORIZED' } }, status)
function list(url, items = [company], total = 41) {
  return json({ items, total, page: Number(url.searchParams.get('page')), page_size: Number(url.searchParams.get('page_size')) })
}
function LocationProbe() {
  const location = useLocation()
  const navigate = useNavigate()
  return <><output aria-label="URL">{location.pathname}{location.search}</output><button onClick={() => navigate(-1)}>Назад в истории</button></>
}
function mount(path = '/clients') {
  queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={queryClient}><MemoryRouter initialEntries={[path]}><App /><LocationProbe /></MemoryRouter></QueryClientProvider>)
}
const clientCalls = () => calls.filter(({ url }) => url.pathname.endsWith('/clients'))
const lastParams = () => clientCalls().at(-1).url.searchParams
async function choose(label, option) {
  await userEvent.click(screen.getByRole('combobox', { name: label }))
  await userEvent.click(await screen.findByRole('option', { name: option, exact: true }))
}

beforeEach(() => {
  calls = []
  handler = (url) => url.pathname.endsWith('/auth/me') ? json(actor) : list(url)
  vi.stubGlobal('fetch', vi.fn(async (input, options) => {
    const url = new URL(input)
    calls.push({ url, options })
    return handler(url, options)
  }))
})
afterEach(() => queryClient?.clear())

test.each(['admin', 'manager', 'sales'])('root redirects; shared catalog renders company and individual for %s with null fields', async (role) => {
  handler = (url) => url.pathname.endsWith('/auth/me') ? json({ ...actor, role }) : list(url, [company, { id: 'client-2', display_name: 'Анна', client_type: 'individual', status: 'archived' }], 2)
  mount('/')
  const table = await screen.findByRole('table', { name: 'Список клиентов' })
  expect(within(table).getByText('ООО Пример')).toBeVisible()
  expect(within(table).getByText('Анна')).toBeVisible()
  expect(within(table).getByText('Архивный')).toBeVisible()
  expect(within(table).getAllByText('—')).toHaveLength(4)
  expect(screen.getByLabelText('URL')).toHaveTextContent('/clients')
  expect(screen.getByRole('button', { name: 'Предыдущая' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Следующая' })).toBeDisabled()
  expect(calls.every(({ options }) => options.credentials === 'include')).toBe(true)
})

test('deep link restores parameters and sends server query without local filtering', async () => {
  mount('/clients?q=Иван&client_type=individual&status=archived&page=3&page_size=10&sort_by=email&sort_order=desc')
  await screen.findByText('ООО Пример')
  expect(screen.getByLabelText('Поиск клиентов')).toHaveValue('Иван')
  expect(Object.fromEntries(lastParams())).toEqual({ q: 'Иван', client_type: 'individual', status: 'archived', page: '3', page_size: '10', sort_by: 'email', sort_order: 'desc' })
})

test('search submits literal text, resets page, preserves filters; history restores search', async () => {
  mount('/clients?page=2&status=active')
  await screen.findByText('ООО Пример')
  await userEvent.type(screen.getByLabelText('Поиск клиентов'), '  100%_\\ & Co  ')
  await userEvent.click(screen.getByRole('button', { name: 'Найти' }))
  await waitFor(() => expect(lastParams().get('q')).toBe('100%_\\ & Co'))
  expect(lastParams().get('page')).toBe('1')
  expect(lastParams().get('status')).toBe('active')
  await userEvent.click(screen.getByRole('button', { name: 'Назад в истории' }))
  await waitFor(() => expect(screen.getByLabelText('Поиск клиентов')).toHaveValue(''))
  expect(screen.getByLabelText('URL')).toHaveTextContent('page=2')
})

test('type/status filters combine, reset page, and reset button clears both', async () => {
  mount('/clients?page=2')
  await screen.findByText('ООО Пример')
  await choose('Тип клиента', 'Физическое лицо')
  await waitFor(() => expect(lastParams().get('client_type')).toBe('individual'))
  await choose('Статус', 'Архивный')
  await waitFor(() => expect(lastParams().get('status')).toBe('archived'))
  expect(lastParams().get('client_type')).toBe('individual')
  expect(lastParams().get('page')).toBe('1')
  await userEvent.click(screen.getByRole('button', { name: 'Сбросить' }))
  await waitFor(() => expect(lastParams().has('status')).toBe(false))
  expect(lastParams().has('client_type')).toBe(false)
})

test('sort header toggles direction and pagination/size are sent to server', async () => {
  mount('/clients?page=2&status=active')
  await screen.findByText('ООО Пример')
  await userEvent.click(screen.getByRole('button', { name: 'Клиент', exact: true }))
  await waitFor(() => expect(lastParams().get('sort_by')).toBe('display_name'))
  expect(lastParams().get('page')).toBe('1')
  await userEvent.click(screen.getByRole('button', { name: 'Клиент', exact: true }))
  await waitFor(() => expect(lastParams().get('sort_order')).toBe('desc'))
  await userEvent.click(screen.getByRole('button', { name: 'Следующая' }))
  await waitFor(() => expect(lastParams().get('page')).toBe('2'))
  await choose('Строк на странице', '50')
  await waitFor(() => expect(lastParams().get('page_size')).toBe('50'))
  expect(lastParams().get('page')).toBe('1')
  expect(lastParams().get('status')).toBe('active')
  await choose('Сортировать по', 'Дата изменения')
  await waitFor(() => expect(lastParams().get('sort_by')).toBe('updated_at'))
})

test('page beyond list offers return to first page', async () => {
  handler = (url) => url.pathname.endsWith('/auth/me') ? json(actor) : list(url, [], 2)
  mount('/clients?page=99')
  await screen.findByText('На этой странице клиентов нет.')
  await userEvent.click(screen.getByRole('button', { name: 'На первую страницу' }))
  await waitFor(() => expect(lastParams().get('page')).toBe('1'))
})

test('empty, forbidden and transient error with retry are distinct', async () => {
  let status = 403
  handler = (url) => url.pathname.endsWith('/auth/me') ? json(actor) : status ? denied(status) : list(url, [], 0)
  mount()
  await screen.findByText('Нет доступа к списку клиентов.')
  status = 0
  await userEvent.click(screen.getByRole('button', { name: 'Повторить' }))
  await screen.findByText('Клиенты не найдены.')
})

test('anonymous user logs in using CSRF before clients are fetched, then logs out and clears cache', async () => {
  let authenticated = false
  handler = (url) => {
    if (url.pathname.endsWith('/auth/me')) return authenticated ? json(actor) : denied()
    if (url.pathname.endsWith('/auth/csrf')) return json({ csrf_token: authenticated ? 'new-token' : 'prelogin-token' })
    if (url.pathname.endsWith('/auth/login')) { authenticated = true; return json({ expires_at: '2099-01-01' }) }
    if (url.pathname.endsWith('/auth/logout')) { authenticated = false; return new Response(null, { status: 204 }) }
    return list(url)
  }
  mount('/clients?status=active')
  await screen.findByRole('heading', { name: 'Вход в CRM' })
  expect(clientCalls()).toHaveLength(0)
  await userEvent.type(screen.getByLabelText('Email'), 'sales@example.com')
  await userEvent.type(screen.getByLabelText('Пароль'), 'example-password')
  await userEvent.click(screen.getByRole('button', { name: 'Войти' }))
  await screen.findByText('ООО Пример')
  expect(calls.find(({ url }) => url.pathname.endsWith('/auth/login')).options.headers['X-CSRF-Token']).toBe('prelogin-token')
  expect(lastParams().get('status')).toBe('active')
  await userEvent.click(screen.getByRole('button', { name: 'Выйти' }))
  await screen.findByRole('heading', { name: 'Вход в CRM' })
  expect(screen.queryByText('ООО Пример')).not.toBeInTheDocument()
  expect(queryClient.getQueriesData({ queryKey: ['clients'] })).toHaveLength(0)
  expect(calls.find(({ url }) => url.pathname.endsWith('/auth/logout')).options.headers['X-CSRF-Token']).toBe('new-token')
})

test('401 during client read drops private cache and shows login without retrying', async () => {
  handler = (url) => url.pathname.endsWith('/auth/me') ? json(actor) : denied()
  mount()
  await screen.findByRole('heading', { name: 'Вход в CRM' })
  expect(clientCalls()).toHaveLength(1)
  expect(queryClient.getQueriesData({ queryKey: ['clients'] })).toHaveLength(0)
})

test('invalid credentials show safe error and do not fetch clients', async () => {
  handler = (url) => url.pathname.endsWith('/auth/csrf') ? json({ csrf_token: 'token' }) : denied()
  mount()
  await screen.findByRole('heading', { name: 'Вход в CRM' })
  await userEvent.type(screen.getByLabelText('Email'), 'user@example.com')
  await userEvent.type(screen.getByLabelText('Пароль'), 'bad-password')
  await userEvent.click(screen.getByRole('button', { name: 'Войти' }))
  await screen.findByRole('alert')
  expect(screen.getByLabelText('Пароль')).toHaveValue('')
  expect(clientCalls()).toHaveLength(0)
})

test('pending requests show loading and network failure can be retried', async () => {
  let resolve
  handler = (url) => url.pathname.endsWith('/auth/me') ? json(actor) : new Promise((done) => { resolve = done })
  mount()
  await screen.findByLabelText('Загрузка клиентов')
  resolve(list(new URL('http://test/clients?page=1&page_size=20')))
  await screen.findByText('ООО Пример')
  handler = () => { throw new TypeError('network failure') }
  await userEvent.click(screen.getByRole('button', { name: 'Следующая' }))
  await screen.findByText('Не удалось связаться с сервером. Проверьте подключение.')
})

test('unknown route shows 404 without API requests', async () => {
  mount('/unknown')
  expect(screen.getByRole('heading', { name: 'Страница не найдена' })).toBeVisible()
  expect(calls).toHaveLength(0)
})


test('reset also clears an unsubmitted search draft', async () => {
  mount()
  await screen.findByText('ООО Пример')
  await userEvent.type(screen.getByLabelText('Поиск клиентов'), 'Не отправленный поиск')
  await userEvent.click(screen.getByRole('button', { name: 'Сбросить' }))
  await waitFor(() => expect(screen.getByLabelText('Поиск клиентов')).toHaveValue(''))
  expect(lastParams().has('q')).toBe(false)
})

test('a new filter cancels the outdated request and never renders its late response', async () => {
  let staleSignal, finishStale
  handler = (url, options) => {
    if (url.pathname.endsWith('/auth/me')) return json(actor)
    if (!url.searchParams.get('status')) {
      staleSignal = options.signal
      return new Promise((resolve) => { finishStale = () => resolve(list(url, [{ ...company, display_name: 'Устаревшая запись' }])) })
    }
    return list(url)
  }
  mount()
  await screen.findByLabelText('Загрузка клиентов')
  await choose('Статус', 'Активный')
  await screen.findByText('ООО Пример')
  expect(staleSignal.aborted).toBe(true)
  finishStale()
  await waitFor(() => expect(screen.queryByText('Устаревшая запись')).not.toBeInTheDocument())
})
