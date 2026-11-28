import { request } from './api.js'
import { serializeListParams } from '../modules/clients/listParams.js'

export const listClients = (params, signal) => request(`/clients?${serializeListParams(params)}`, { signal })
