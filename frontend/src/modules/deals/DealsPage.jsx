import { useState } from 'react'
import { Link as RouterLink, useLocation, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Container, MenuItem, Paper, Stack } from '@mui/material'
import { listDeals, clientOptions, ownerOptions } from '../../services/deals.js'
import { PageHeading } from '../../components/PageHeading.jsx'
import { FormField } from '../clients/FormField.jsx'
import { RequestState } from '../clients/RequestState.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { parsePage, useActor, useCatalogs, privileged } from './shared.js'
import { Lookup } from './Lookup.jsx'
import { DealTable, Pager } from './DealTable.jsx'
import { Kanban } from './Kanban.jsx'
import { StageDialog } from './StageDialog.jsx'

const fields = ['q', 'client_id', 'owner_user_id', 'stage_id', 'currency', 'date_from', 'date_to', 'amount_min', 'amount_max']
export function DealsPage() {
  const [search, setSearch] = useSearchParams()
  const params = Object.fromEntries(fields.map((key) => [key, search.get(key) || '']))
  const page = parsePage(search.get('page'))
  const view = search.get('view') === 'table' ? 'table' : 'kanban'
  const sortBy = ['created_at', 'title', 'amount', 'expected_close_date', 'updated_at', 'currency'].includes(search.get('sort_by')) ? search.get('sort_by') : 'created_at'
  const sortOrder = search.get('sort_order') === 'asc' ? 'asc' : 'desc'
  const location = useLocation()
  const returnUrl = location.pathname + location.search
  const actor = useActor()
  const { stages, currencies, queries } = useCatalogs()
  const [moving, setMoving] = useState(null)
  const [success, setSuccess] = useState(false)
  const form = useForm({ values: { ...params, sort_by: sortBy, sort_order: sortOrder } })
  const filters = { ...params, sort_by: sortBy, sort_order: sortOrder }
  const query = useQuery({ queryKey: ['deals', 'table', filters, page], queryFn: ({ signal }) => listDeals({ ...filters, page, page_size: 20 }, signal), retry: false, enabled: view === 'table' })
  useSessionError(query.error)
  const updateSearch = (patch) => { const next = new URLSearchParams(search); Object.entries(patch).forEach(([k,v]) => v ? next.set(k,v) : next.delete(k)); setSearch(next) }
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="xl" sx={{ py: 4 }}>
    <Stack direction="row" sx={{ gap: 2, flexWrap: 'wrap', alignItems: 'center', mb: 3 }}><PageHeading sx={{ flexGrow: 1 }}>Сделки</PageHeading>
      <Button component={RouterLink} to="/deals/new" state={{ dealReturnUrl: returnUrl }} variant="contained">Новая сделка</Button></Stack>
    {success && <Alert severity="success" role="status" onClose={() => setSuccess(false)} sx={{ mb: 2 }}>Этап сделки изменён.</Alert>}
    <Accordion disableGutters sx={{ mb: 3 }}><AccordionSummary>Фильтры и поиск</AccordionSummary><AccordionDetails>
    <Paper component="form" noValidate variant="outlined" onSubmit={form.handleSubmit((values) => updateSearch({ ...values, page: '' }))} sx={{ p: 2, mb: 3 }}>
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: 'repeat(3, minmax(0, 1fr))' }, gap: 2 }}>
        <FormField control={form.control} name="q" label="Поиск по названию" />
        <Lookup control={form.control} name="client_id" label="Клиент" load={clientOptions} />
        {privileged(actor) && <Lookup control={form.control} name="owner_user_id" label="Ответственный" load={ownerOptions} />}
        <FormField control={form.control} name="stage_id" label="Этап" select><MenuItem value="">Все этапы</MenuItem>{stages.map((s) => <MenuItem key={s.id} value={s.id}>{s.name}</MenuItem>)}</FormField>
        <FormField control={form.control} name="currency" label="Валюта" select><MenuItem value="">Все валюты</MenuItem>{currencies.map((c) => <MenuItem key={c.code} value={c.code}>{c.code} {c.symbol}</MenuItem>)}</FormField>
        <FormField control={form.control} name="date_from" label="Создана с (UTC)" type="date" slotProps={{ inputLabel: { shrink: true } }} />
        <FormField control={form.control} name="date_to" label="Создана по (UTC)" type="date" slotProps={{ inputLabel: { shrink: true } }} />
        <FormField control={form.control} name="amount_min" label="Сумма от" slotProps={{ htmlInput: { inputMode: 'decimal' } }} />
        <FormField control={form.control} name="amount_max" label="Сумма до" slotProps={{ htmlInput: { inputMode: 'decimal' } }} />
        <FormField control={form.control} name="sort_by" label="Сортировка" select>{Object.entries({ created_at: 'Дата создания', title: 'Название', amount: 'Сумма', expected_close_date: 'Плановая дата', updated_at: 'Дата изменения', currency: 'Валюта' }).map(([v,l]) => <MenuItem key={v} value={v}>{l}</MenuItem>)}</FormField>
        <FormField control={form.control} name="sort_order" label="Порядок" select><MenuItem value="desc">По убыванию</MenuItem><MenuItem value="asc">По возрастанию</MenuItem></FormField>
      </Box><Stack direction="row" spacing={1} sx={{ mt: 2 }}><Button type="submit" variant="outlined">Найти</Button><Button onClick={() => setSearch({ view })}>Сбросить фильтры</Button></Stack>
    </Paper></AccordionDetails></Accordion>
    <Stack direction="row" spacing={1} sx={{ mb: 2 }}><Button aria-pressed={view === 'kanban'} onClick={() => updateSearch({ view: 'kanban', page: '' })}>Воронка</Button><Button aria-pressed={view === 'table'} onClick={() => updateSearch({ view: 'table', page: '' })}>Таблица</Button></Stack>
    {queries.map((q,i) => <RequestState key={i} query={q} label={i ? 'Загрузка валют' : 'Загрузка этапов'} />)}
    {!queries.some((q) => q.isPending || q.isError) && (view === 'kanban' ? <Kanban stages={stages} filters={filters} returnUrl={returnUrl} onMove={(deal,target) => setMoving({ deal,target })} /> : <>
      <RequestState query={query} label="Загрузка сделок" />
      {!query.isError && query.data && <>{query.data.items.length ? <DealTable rows={query.data.items} stages={stages} returnUrl={returnUrl} /> : <Alert severity="info">Сделок не найдено.</Alert>}
        <Pager page={page} total={query.data.total} onChange={(page) => updateSearch({ page })} busy={query.isFetching} /></>}
    </>)}
    {moving && <StageDialog {...moving} stages={stages} onClose={() => setMoving(null)} onSuccess={() => setSuccess(true)} />}
  </Container>
}
