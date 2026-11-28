import { ApiError, postWithCsrf, request } from './api.js'

export async function getCurrentUser({ signal } = {}) {
  try {
    return await request('/auth/me', { signal })
  } catch (error) {
    if (error.status === 401) return null
    throw error
  }
}

export async function login(credentials) {
  await postWithCsrf('/auth/login', credentials)
  const user = await getCurrentUser()
  if (!user) throw new ApiError(401, 'Сессия завершилась. Войдите снова.')
  return user
}

export async function logout() {
  try {
    await postWithCsrf('/auth/logout')
  } catch (error) {
    if (error.status !== 401) throw error
  }
}
