export const clientTypes = { company: 'Компания', individual: 'Физическое лицо' }
export const clientStatuses = { potential: 'Потенциальный', active: 'Активный', regular: 'Постоянный', inactive: 'Неактивный', archived: 'Архивный' }
export const sortFields = {
  created_at: 'Дата создания', updated_at: 'Дата изменения', display_name: 'Название',
  client_type: 'Тип', status: 'Статус', company_name: 'Название компании', first_name: 'Имя',
  last_name: 'Фамилия', email: 'Email', phone: 'Телефон', tax_id: 'Налоговый номер', city: 'Город',
}

export function readListParams(search) {
  const positiveInt = (key, fallback, max = Number.MAX_SAFE_INTEGER) => {
    const raw = search.get(key)
    const value = Number(raw)
    return /^\d+$/.test(raw || '') && Number.isSafeInteger(value) && value > 0 && value <= max ? value : fallback
  }
  const member = (key, choices, fallback = '') => Object.hasOwn(choices, search.get(key)) ? search.get(key) : fallback
  return {
    q: (search.get('q') || '').trim().slice(0, 320),
    client_type: member('client_type', clientTypes), status: member('status', clientStatuses),
    page: positiveInt('page', 1), page_size: positiveInt('page_size', 20, 100),
    sort_by: member('sort_by', sortFields, 'created_at'),
    sort_order: search.get('sort_order') === 'desc' ? 'desc' : 'asc',
  }
}

export function serializeListParams(params) {
  return new URLSearchParams(Object.entries(params).filter(([, value]) => value !== '').map(([key, value]) => [key, String(value)]))
}
