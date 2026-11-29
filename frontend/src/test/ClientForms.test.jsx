import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from '../App.jsx'

const actor = { id: 'actor', full_name: 'Менеджер', role: 'sales' }
const initialClient = { id: 'client-1', client_type: 'company', display_name: 'Компания Альфа', company_name: 'Альфа', status: 'active', email: 'mail@example.com', archived_at: null }
const initialContact = { id: 'contact-1', client_id: 'client-1', first_name: 'Анна', last_name: 'Иванова', position: 'Директор', phone: '+7 999', email: 'anna@example.com', is_primary: true, archived_at: null }
let record, contacts, calls, handler, client
const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
const error = (status, code = 'ERROR', message = 'Ошибка запроса', details = []) => json({ error: { code, message, details } }, status)
const isMutation = (method) => ['POST', 'PATCH'].includes(method)
function LocationProbe() { const location = useLocation(); return <output aria-label="URL">{location.pathname}{location.search}</output> }
function mount(path = '/clients/client-1', state) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } } })
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[{ pathname: path.split('?')[0], search: path.includes('?') ? '?' + path.split('?')[1] : '', state }]}><App /><LocationProbe /></MemoryRouter></QueryClientProvider>)
}
const mutations = () => calls.filter(({ url, options }) => isMutation(options.method) && !url.pathname.includes('/auth/'))
function defaultHandler(url, options) {
  if (url.pathname.endsWith('/auth/me')) return json(actor)
  if (url.pathname.endsWith('/auth/csrf')) return json({ csrf_token: 'bound-token' })
  if (url.pathname.endsWith('/clients/client-1/contacts')) return json({ items: contacts, total: contacts.length, page: 1, page_size: 20 })
  if (url.pathname.endsWith('/contacts') && options.method === 'POST') { const body = JSON.parse(options.body); contacts = contacts.map((c) => body.is_primary ? { ...c, is_primary: false } : c); contacts.push({ ...body, id: 'contact-new', archived_at: null }); return json(contacts.at(-1), 201) }
  if (url.pathname.endsWith('/contacts/contact-1') && options.method === 'PATCH') { contacts[0] = { ...contacts[0], ...JSON.parse(options.body) }; return json(contacts[0]) }
  if (url.pathname.endsWith('/clients') && options.method === 'POST') { record = { ...record, ...JSON.parse(options.body), duplicate_warning: null }; return json(record, 201) }
  if (url.pathname.endsWith('/clients/client-1') && options.method === 'PATCH') { record = { ...record, ...JSON.parse(options.body), duplicate_warning: null }; return json(record) }
  if (url.pathname.endsWith('/clients/client-1')) return json(record)
  if (url.pathname.endsWith('/clients')) return json({ items: [record], total: 1, page: 1, page_size: 20 })
  return error(404)
}
beforeEach(() => {
  record = { ...initialClient }
  contacts = [{ ...initialContact }]
  calls = []
  handler = defaultHandler
  vi.stubGlobal('fetch', vi.fn(async (input, options) => { const url = new URL(input); calls.push({ url, options }); return handler(url, options) }))
})
afterEach(() => client?.clear())

async function saveClient() { await userEvent.click(screen.getByRole('button', { name: 'Сохранить', exact: true })) }
async function choose(label, value) {
  await userEvent.click(screen.getByRole('combobox', { name: label }))
  await userEvent.click(await screen.findByRole('option', { name: value, exact: true }))
}

test.each(['company', 'individual'])('create %s with only display name, nullable fields and CSRF', async (type) => {
  mount(`/clients/new/${type}`)
  await screen.findByRole('heading', { name: type === 'company' ? 'Новая компания' : 'Новое физическое лицо' })
  if (type === 'company') { expect(screen.getByLabelText('Название компании')).toBeVisible(); expect(screen.queryByLabelText('Фамилия')).not.toBeInTheDocument() }
  else { expect(screen.getByLabelText('Имя')).toBeVisible(); expect(screen.queryByLabelText('Название компании')).not.toBeInTheDocument() }
  await userEvent.type(screen.getByLabelText(/Отображаемое название/), '  Новый клиент  ')
  await saveClient()
  await screen.findByText('Клиент создан.')
  expect(screen.getByRole('heading', { name: 'Новый клиент' })).toBeVisible()
  const saved = mutations()[0]
  expect(JSON.parse(saved.options.body)).toMatchObject({ client_type: type, display_name: 'Новый клиент', email: null, status: 'potential' })
  expect(saved.options.headers['X-CSRF-Token']).toBe('bound-token')
  expect(saved.options.credentials).toBe('include')
  expect(JSON.parse(saved.options.body)).not.toHaveProperty('created_by')
})

test('required, email and length validation prevent invalid client writes', async () => {
  mount('/clients/new/company')
  await screen.findByRole('heading', { name: 'Новая компания' })
  await saveClient()
  await screen.findByText('Обязательное поле')
  await userEvent.type(screen.getByLabelText(/Отображаемое название/), 'Клиент')
  await userEvent.type(screen.getByLabelText('Email'), 'invalid')
  await saveClient()
  await screen.findByText('Введите корректный email')
  expect(mutations()).toHaveLength(0)
})

test('PATCH clears nullable email and excludes unchanged and server fields', async () => {
  mount('/clients/client-1/edit')
  const name = await screen.findByLabelText(/Отображаемое название/)
  expect(name).toHaveValue('Компания Альфа')
  await userEvent.clear(screen.getByLabelText('Email'))
  await saveClient()
  await screen.findByText('Изменения клиента сохранены.')
  expect(JSON.parse(mutations()[0].options.body)).toEqual({ email: null })
  expect(mutations()[0].options.method).toBe('PATCH')
})

test('server field errors retain draft and do not navigate away', async () => {
  handler = (url, options) => url.pathname.endsWith('/clients') && options.method === 'POST' ? error(422, 'VALIDATION_ERROR', 'Проверьте переданные данные', [{ field: 'body.tax_id', message: 'Некорректное значение' }]) : defaultHandler(url, options)
  mount('/clients/new/company')
  await screen.findByRole('heading', { name: 'Новая компания' })
  await userEvent.type(screen.getByLabelText(/Отображаемое название/), 'Мой черновик')
  await saveClient()
  await screen.findByText('Некорректное значение')
  expect(screen.getByLabelText(/Отображаемое название/)).toHaveValue('Мой черновик')
  expect(screen.getByLabelText('URL')).toHaveTextContent('/clients/new/company')
})

test('duplicate warning is shown after successful save with links to candidates', async () => {
  handler = (url, options) => {
    const response = defaultHandler(url, options)
    if (url.pathname.endsWith('/clients') && options.method === 'POST') return json({ ...record, duplicate_warning: { total: 1, items: [{ id: 'candidate', display_name: 'Похожий клиент', matched_fields: ['email'] }] } }, 201)
    return response
  }
  mount('/clients/new/company')
  await screen.findByRole('heading', { name: 'Новая компания' })
  await userEvent.type(screen.getByLabelText(/Отображаемое название/), 'Новый')
  await saveClient()
  await screen.findByText(/Найдены вероятные дубликаты: 1/)
  expect(screen.getByRole('link', { name: 'Похожий клиент' })).toHaveAttribute('href', '/clients/candidate')
})

test('list opens card and return restores list filters and page', async () => {
  mount('/clients?status=active&page=3')
  await userEvent.click(await screen.findByRole('link', { name: 'Компания Альфа' }))
  await screen.findByRole('heading', { name: 'Компания Альфа' })
  expect(screen.getByRole('tab', { name: 'Общая информация' })).toHaveAttribute('aria-selected', 'true')
  await userEvent.click(screen.getByRole('link', { name: /К списку клиентов/ }))
  await waitFor(() => expect(screen.getByLabelText('URL')).toHaveTextContent('/clients?status=active&page=3'))
})

test.each([403, 404])('detail status %s displays access/not-found state', async (status) => {
  handler = (url, options) => url.pathname.endsWith('/clients/client-1') ? error(status) : defaultHandler(url, options)
  mount()
  await screen.findByText(status === 403 ? 'Нет доступа к записи.' : 'Запись не найдена или недоступна.')
  expect(screen.queryByRole('link', { name: 'Редактировать клиента' })).not.toBeInTheDocument()
})

test('401 on client save returns to login and clears private queries', async () => {
  handler = (url, options) => url.pathname.endsWith('/clients') && options.method === 'POST' ? error(401) : defaultHandler(url, options)
  mount('/clients/new/company')
  await screen.findByRole('heading', { name: 'Новая компания' })
  await userEvent.type(screen.getByLabelText(/Отображаемое название/), 'Новый')
  await saveClient()
  await screen.findByRole('heading', { name: 'Вход в CRM' })
  expect(client.getQueriesData({ queryKey: ['client'] })).toHaveLength(0)
})

test('archived client is read only, including direct edit URL', async () => {
  record = { ...record, status: 'archived', archived_at: '2026-11-28T10:00:00Z' }
  mount('/clients/client-1/edit')
  await screen.findByText('Архивный клиент доступен только для чтения.')
  expect(screen.queryByRole('button', { name: 'Сохранить', exact: true })).not.toBeInTheDocument()
})

test('contact tab loads real API and opens create dialog; primary change refetches full list', async () => {
  mount('/clients/client-1?tab=contacts')
  await screen.findByText('Анна Иванова')
  await userEvent.click(screen.getByRole('button', { name: 'Добавить контакт' }))
  const dialog = await screen.findByRole('dialog', { name: 'Новый контакт' })
  await userEvent.type(within(dialog).getByLabelText(/Имя/), 'Борис')
  await userEvent.click(within(dialog).getByRole('checkbox', { name: 'Основной контакт' }))
  await userEvent.click(within(dialog).getByRole('button', { name: 'Сохранить контакт' }))
  await screen.findByText('Контакт сохранён.')
  await screen.findByText('Борис')
  expect(JSON.parse(mutations()[0].options.body)).toMatchObject({ first_name: 'Борис', client_id: 'client-1', is_primary: true, email: null })
  expect(screen.getAllByText('Основной')).toHaveLength(1)
  const boris = screen.getByText('Борис').closest('tr')
  expect(within(boris).getByText('Основной')).toBeVisible()
  expect(calls.filter(({ url }) => url.pathname.endsWith('/contacts') && url.pathname.includes('/clients/'))).toHaveLength(2)
})

test('contact edit clears nullable fields and sends only changes', async () => {
  mount('/clients/client-1?tab=contacts')
  await userEvent.click(await screen.findByRole('button', { name: 'Редактировать контакт Анна' }))
  const dialog = await screen.findByRole('dialog', { name: 'Редактирование контакта' })
  await userEvent.clear(within(dialog).getByLabelText('Телефон'))
  await userEvent.click(within(dialog).getByRole('checkbox', { name: 'Основной контакт' }))
  await userEvent.click(within(dialog).getByRole('button', { name: 'Сохранить контакт' }))
  await screen.findByText('Контакт сохранён.')
  expect(JSON.parse(mutations()[0].options.body)).toEqual({ phone: null, is_primary: false })
})

test('archived contacts remain visible but cannot be edited', async () => {
  contacts[0].archived_at = '2026-11-28T10:00:00Z'
  contacts[0].is_primary = false
  mount('/clients/client-1?tab=contacts')
  await screen.findByText('Архивный')
  expect(screen.queryByRole('button', { name: 'Редактировать контакт Анна' })).not.toBeInTheDocument()
})

test('archived parent allows contact reading but hides create/edit actions', async () => {
  record = { ...record, status: 'archived', archived_at: '2026-11-28T10:00:00Z' }
  mount('/clients/client-1?tab=contacts')
  await screen.findByText('Анна Иванова')
  expect(screen.queryByRole('button', { name: 'Добавить контакт' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Редактировать контакт Анна' })).not.toBeInTheDocument()
})

test('contact validation prevents empty name and invalid email; cancel writes nothing', async () => {
  contacts = []
  mount('/clients/client-1?tab=contacts')
  await screen.findByText('Контактов пока нет.')
  await userEvent.click(screen.getByRole('button', { name: 'Добавить контакт' }))
  const dialog = await screen.findByRole('dialog')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Сохранить контакт' }))
  await screen.findByText('Обязательное поле')
  await userEvent.type(within(dialog).getByLabelText(/Имя/), 'Анна')
  await userEvent.type(within(dialog).getByLabelText('Email'), 'bad-email')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Сохранить контакт' }))
  await screen.findByText('Введите корректный email')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Отмена' }))
  expect(mutations()).toHaveLength(0)
})

test('pagination and contact tab preserve return URL and do not call unavailable modules', async () => {
  handler = (url, options) => url.pathname.endsWith('/clients/client-1/contacts') ? json({ items: url.searchParams.get('page') === '2' ? [] : contacts, total: 21, page: Number(url.searchParams.get('page')), page_size: 20 }) : defaultHandler(url, options)
  mount('/clients/client-1?tab=contacts', { listUrl: '/clients?status=active&page=2' })
  await screen.findByText('Анна Иванова')
  await userEvent.click(screen.getByRole('button', { name: 'Следующая' }))
  await screen.findByText('На этой странице контактов нет.')
  expect(screen.getByRole('link', { name: /К списку клиентов/ })).toHaveAttribute('href', '/clients?status=active&page=2')
  expect(calls.some(({ url }) => /deals|documents|invoices/.test(url.pathname))).toBe(false)
  expect(screen.getAllByRole('tab')).toHaveLength(5)
})

test('client type and status can be edited without erasing fields hidden by type', async () => {
  mount('/clients/client-1/edit')
  await screen.findByLabelText(/Отображаемое название/)
  await choose('Тип клиента', 'Физическое лицо')
  await userEvent.type(screen.getByLabelText('Имя'), 'Иван')
  await choose('Статус клиента', 'Постоянный')
  await saveClient()
  await screen.findByText('Изменения клиента сохранены.')
  expect(JSON.parse(mutations()[0].options.body)).toEqual({ client_type: 'individual', first_name: 'Иван', status: 'regular' })
  expect(record.company_name).toBe('Альфа')
})

test('refetch while editing does not overwrite unrelated server fields on submit', async () => {
  mount('/clients/client-1/edit')
  const input = await screen.findByLabelText(/Отображаемое название/)
  await userEvent.clear(input)
  await userEvent.type(input, 'Новое название')
  record = { ...record, email: 'changed-elsewhere@example.com' }
  await client.invalidateQueries({ queryKey: ['client', 'client-1'] })
  await saveClient()
  await screen.findByText('Изменения клиента сохранены.')
  expect(JSON.parse(mutations()[0].options.body)).toEqual({ display_name: 'Новое название' })
  expect(record.email).toBe('changed-elsewhere@example.com')
})

test('client cancel returns to filtered list without saving draft', async () => {
  mount('/clients/new/company', { listUrl: '/clients?status=active&page=2' })
  await screen.findByLabelText(/Отображаемое название/)
  await userEvent.type(screen.getByLabelText(/Отображаемое название/), 'Не сохранять')
  await userEvent.click(screen.getByRole('link', { name: 'Отмена' }))
  await waitFor(() => expect(screen.getByLabelText('URL')).toHaveTextContent('/clients?status=active&page=2'))
  expect(mutations()).toHaveLength(0)
})

test('contact server conflict keeps dialog values and does not report success', async () => {
  handler = (url, options) => url.pathname.endsWith('/contacts') && options.method === 'POST' ? error(409, 'CLIENT_ARCHIVED', 'Архивный клиент недоступен для редактирования') : defaultHandler(url, options)
  mount('/clients/client-1?tab=contacts')
  await userEvent.click(await screen.findByRole('button', { name: 'Добавить контакт' }))
  const dialog = await screen.findByRole('dialog')
  await userEvent.type(within(dialog).getByLabelText(/Имя/), 'Черновик')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Сохранить контакт' }))
  await screen.findByText('Архивный клиент недоступен для редактирования')
  expect(within(dialog).getByLabelText(/Имя/)).toHaveValue('Черновик')
  expect(screen.queryByText('Контакт сохранён.')).not.toBeInTheDocument()
})

test('client save disables repeat submission while write is pending', async () => {
  let finish
  handler = (url, options) => url.pathname.endsWith('/clients') && options.method === 'POST' ? new Promise((resolve) => { finish = () => resolve(json({ ...record, display_name: 'Новый' }, 201)) }) : defaultHandler(url, options)
  mount('/clients/new/company')
  await screen.findByLabelText(/Отображаемое название/)
  await userEvent.type(screen.getByLabelText(/Отображаемое название/), 'Новый')
  await saveClient()
  expect(await screen.findByRole('button', { name: 'Сохраняем…' })).toBeDisabled()
  expect(screen.getByLabelText(/Отображаемое название/)).toBeDisabled()
  expect(mutations()).toHaveLength(1)
  finish()
  await screen.findByText('Клиент создан.')
})
