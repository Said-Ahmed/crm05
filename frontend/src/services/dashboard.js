import {request} from './api.js'
import {queryString} from './deals.js'

// Only supported filters cross the API boundary; scope always comes from the server.
export function getDashboard(section, {date_from, date_to, currency} = {}, signal) {
  return request(`/dashboard/${section}?${queryString({date_from,date_to,currency})}`, {signal})
}
