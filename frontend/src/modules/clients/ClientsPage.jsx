import { useEffect } from 'react'
import { Link as RouterLink, useLocation, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Box, Button, Chip, Container, Link, MenuItem, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TableSortLabel, TextField, Typography } from '@mui/material'
import { useSessionError } from '../auth/useSessionError.js'
import { PageHeading } from '../../components/PageHeading.jsx'
import { RequestState } from './RequestState.jsx'
import { listClients } from '../../services/clients.js'
import { clientStatuses, clientTypes, readListParams, serializeListParams, sortFields } from './listParams.js'

const searchSchema = z.object({ q: z.string().trim().max(320, 'Не более 320 символов') })
const columns = [['display_name', 'Клиент'], ['client_type', 'Тип'], ['status', 'Статус'], ['phone', 'Телефон'], ['email', 'Email'], ['tax_id', 'Налоговый номер'], ['city', 'Город']]

function SearchForm({ value, revision, onSearch }) {
  const { register, handleSubmit, reset, formState: { errors } } = useForm({ defaultValues: { q: value }, resolver: zodResolver(searchSchema) })
  useEffect(() => { reset({ q: value }) }, [value, revision, reset])
  return <Stack component="form" direction={{ xs: 'column', sm: 'row' }} spacing={1} onSubmit={handleSubmit(({ q }) => onSearch(q))} noValidate>
    <TextField label="Поиск клиентов" placeholder="Название, имя, телефон, email или налоговый номер" fullWidth size="small" sx={{ minWidth: 0 }}
      {...register('q')} error={!!errors.q} helperText={errors.q?.message} />
    <Button type="submit" variant="contained">Найти</Button>
  </Stack>
}

export function ClientsPage() {
  const [search, setSearch] = useSearchParams()
  const location = useLocation()
  const params = readListParams(search)
  const query = useQuery({ queryKey: ['clients', params], queryFn: ({ signal }) => listClients(params, signal), retry: false })
  useSessionError(query.error)
  const update = (changes) => setSearch(serializeListParams({ ...params, page: 1, ...changes }))
  const sort = (field) => update({ sort_by: field, sort_order: params.sort_by === field && params.sort_order === 'asc' ? 'desc' : 'asc' })
  const data = query.data
  const pageCount = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1
  return <Container maxWidth="xl" component="main" id="main-content" tabIndex={-1} sx={{ py: { xs: 3, md: 5 } }}>
    <Typography variant="overline" color="text.secondary">Клиентская база</Typography>
    <PageHeading sx={{ mb: 1, fontWeight: 700 }}>Клиенты</PageHeading>
    <Typography color="text.secondary" sx={{ mb: 3 }}>Компании и физические лица · Общий справочник отдела продаж</Typography>
    <Stack direction="row" sx={{ gap: 1, mb: 2, flexWrap: 'wrap' }}>
      <Button component={RouterLink} to="/clients/new/company" state={{ listUrl: location.pathname + location.search }} variant="contained">Добавить компанию</Button>
      <Button component={RouterLink} to="/clients/new/individual" state={{ listUrl: location.pathname + location.search }} variant="outlined">Добавить физическое лицо</Button>
    </Stack>
    <Paper variant="outlined" sx={{ p: 2, mb: 2 }}>
      <SearchForm revision={location.key} value={params.q} onSearch={(q) => update({ q })} />
      <Stack direction="row" sx={{ mt: 2, flexWrap: 'wrap', gap: 2 }}>
        <TextField select size="small" label="Тип клиента" value={params.client_type} onChange={(e) => update({ client_type: e.target.value })} sx={{ minWidth: 180 }}>
          <MenuItem value="">Все типы</MenuItem>
          {Object.entries(clientTypes).map(([key, label]) => <MenuItem key={key} value={key}>{label}</MenuItem>)}
        </TextField>
        <TextField select size="small" label="Статус" value={params.status} onChange={(e) => update({ status: e.target.value })} sx={{ minWidth: 180 }}>
          <MenuItem value="">Все статусы</MenuItem>
          {Object.entries(clientStatuses).map(([key, label]) => <MenuItem key={key} value={key}>{label}</MenuItem>)}
        </TextField>
        <TextField select size="small" label="Сортировать по" value={params.sort_by} onChange={(e) => update({ sort_by: e.target.value })} sx={{ minWidth: 190 }}>
          {Object.entries(sortFields).map(([key, label]) => <MenuItem key={key} value={key}>{label}</MenuItem>)}
        </TextField>
        <Button onClick={() => update({ sort_order: params.sort_order === 'asc' ? 'desc' : 'asc' })}>
          {params.sort_order === 'asc' ? 'По возрастанию ↑' : 'По убыванию ↓'}
        </Button>
        <TextField select size="small" label="Строк на странице" value={params.page_size} onChange={(e) => update({ page_size: Number(e.target.value) })} sx={{ minWidth: 170 }}>
          {[...new Set([10, 20, 50, 100, params.page_size])].sort((a, b) => a - b).map((size) => <MenuItem key={size} value={size}>{size}</MenuItem>)}
        </TextField>
        <Button onClick={() => setSearch({})}>Сбросить</Button>
      </Stack>
    </Paper>
    <RequestState query={query} label="Загрузка клиентов" forbiddenMessage="Нет доступа к списку клиентов." />
    {!query.isError && data && <Paper variant="outlined">
      <Box sx={{ p: 2 }} role="status"><Typography sx={{ fontWeight: 600 }}>Найдено: {data.total}</Typography></Box>
      <TableContainer tabIndex={0} role="region" aria-label="Прокрутка списка клиентов">
        <Table aria-label="Список клиентов" sx={{ minWidth: 900 }}>
          <TableHead><TableRow>{columns.map(([field, label]) => <TableCell key={field} scope="col" sortDirection={params.sort_by === field ? params.sort_order : false}>
            <TableSortLabel active={params.sort_by === field} direction={params.sort_by === field ? params.sort_order : 'asc'}
              onClick={() => sort(field)}>{label}</TableSortLabel>
          </TableCell>)}</TableRow></TableHead>
          <TableBody>{data.items.map((record) => <TableRow key={record.id} hover>
            <TableCell component="th" scope="row" sx={{ fontWeight: 600, overflowWrap: 'anywhere', maxWidth: 280 }}><Link component={RouterLink} to={`/clients/${record.id}`} state={{ listUrl: location.pathname + location.search }}>{record.display_name}</Link></TableCell>
            <TableCell>{clientTypes[record.client_type]}</TableCell>
            <TableCell><Chip size="small" label={clientStatuses[record.status]} variant="outlined" color={record.status === 'active' || record.status === 'regular' ? 'success' : 'default'} /></TableCell>
            {['phone', 'email', 'tax_id', 'city'].map((field) => <TableCell key={field} sx={{ overflowWrap: 'anywhere', maxWidth: 240 }}>{record[field] || '—'}</TableCell>)}
          </TableRow>)}</TableBody>
        </Table>
      </TableContainer>
      {data.items.length === 0 && <Box sx={{ p: 4, textAlign: 'center' }}>
        <Typography>{data.total ? 'На этой странице клиентов нет.' : 'Клиенты не найдены.'}</Typography>
        {data.total > 0 && <Button onClick={() => update({ page: 1 })}>На первую страницу</Button>}
      </Box>}
      <Stack component="nav" aria-label="Страницы клиентов" direction="row" sx={{ flexWrap: 'wrap', alignItems: 'center', gap: 2, p: 2, borderTop: '1px solid', borderColor: 'divider' }}>
        <Typography variant="body2" sx={{ flexGrow: 1 }}>Страница {params.page} из {pageCount}</Typography>
        <Button disabled={params.page <= 1 || query.isFetching} onClick={() => update({ page: params.page - 1 })}>Предыдущая</Button>
        <Button disabled={params.page >= pageCount || query.isFetching} onClick={() => update({ page: params.page + 1 })}>Следующая</Button>
      </Stack>
    </Paper>}
  </Container>
}
