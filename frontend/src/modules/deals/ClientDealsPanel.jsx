import { Link as RouterLink, useLocation, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert, Box, Button } from '@mui/material'
import { listClientDeals } from '../../services/deals.js'
import { RequestState } from '../clients/RequestState.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { parsePage, useCatalogs } from './shared.js'
import { DealTable, Pager } from './DealTable.jsx'

export function ClientDealsPanel({ record }) {
  const [search, setSearch] = useSearchParams()
  const location = useLocation()
  const page = parsePage(search.get('deals_page'))
  const returnUrl = `${location.pathname}?${search}`
  const { stages, queries } = useCatalogs()
  const query = useQuery({ queryKey: ['client-deals', record.id, page], queryFn: ({ signal }) => listClientDeals(record.id, page, signal), retry: false })
  useSessionError(query.error)
  return <Box>
    {!record.archived_at && <Button component={RouterLink} to={`/deals/new?client_id=${record.id}`} state={{ dealReturnUrl: returnUrl }} sx={{ mb: 2 }}>Новая сделка клиента</Button>}
    <RequestState query={query} label="Загрузка сделок клиента" />
    {queries.map((q,i) => <RequestState key={i} query={q} label="Загрузка справочников сделок" />)}
    {!query.isError && query.data && <>
      {query.data.items.length ? <DealTable rows={query.data.items} stages={stages} returnUrl={returnUrl} /> : <Alert severity="info">Доступных сделок на этой странице нет.</Alert>}
      <Pager page={page} total={query.data.total} busy={query.isFetching} onChange={(value) => { const next = new URLSearchParams(search); next.set('deals_page', value); setSearch(next, { state: location.state }) }} />
    </>}
  </Box>
}
