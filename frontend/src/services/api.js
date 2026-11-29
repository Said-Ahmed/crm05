const baseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(status, message, code, details = []) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

export async function request(path, { signal, method = 'GET', body, headers = {}, responseType = 'json' } = {}) {
  const multipart = body instanceof FormData
  let response
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method, signal, credentials: 'include', cache: 'no-store',
      headers: { ...(body && !multipart ? { 'Content-Type': 'application/json' } : {}), ...headers },
      ...(body ? { body: multipart ? body : JSON.stringify(body) } : {}),
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(0, 'Не удалось связаться с сервером. Проверьте подключение.')
  }
  if (response.status === 204) return null
  if (response.ok && responseType === 'blob') {
    if (!['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'].includes(response.headers.get('content-type')?.split(';')[0])) {
      throw new ApiError(response.status, 'Сервер вернул неожиданный формат файла.')
    }
    return response.blob()
  }
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new ApiError(response.status, 'Сервер вернул неожиданный ответ.')
  }
  let data
  try {
    data = await response.json()
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(response.status, 'Сервер вернул некорректный JSON.')
  }
  if (!data || typeof data !== 'object') throw new ApiError(response.status, 'Сервер вернул неожиданный ответ.')
  if (!response.ok) throw new ApiError(response.status,
    typeof data.error?.message === 'string' ? data.error.message : 'Не удалось выполнить запрос.',
    data.error?.code, Array.isArray(data.error?.details) ? data.error.details : [])
  return data
}

// Obtain a token bound to the current cookie for each mutation, including after login.
export async function mutateWithCsrf(path, body, method = 'POST') {
  const { csrf_token: token } = await request('/auth/csrf', { method: 'POST' })
  return request(path, { method, body, headers: { 'X-CSRF-Token': token } })
}

export const postWithCsrf = (path, body) => mutateWithCsrf(path, body)
