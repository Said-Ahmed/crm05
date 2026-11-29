import { Link as RouterLink, useLocation, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useEffect } from 'react'
import { Alert, Button, Container, MenuItem, Stack, TextField } from '@mui/material'
import { PageHeading } from '../../components/PageHeading.jsx'
import { listDocuments } from '../../services/documents.js'
import { RequestState } from '../clients/RequestState.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { Pager } from '../deals/DealTable.jsx'
import { parsePage } from '../deals/shared.js'
import { DocumentTable } from './DocumentTable.jsx'
import { documentTypes, dateField } from './shared.js'
const schema = z.object({ q: z.string().max(320, 'Не более 320 символов'), created_from: dateField, created_to: dateField })
  .refine((v) => !v.created_from || !v.created_to || v.created_from <= v.created_to, { path: ['created_to'], message: 'Конец периода раньше начала' })
export function DocumentsPage() {
  const [search, setSearch] = useSearchParams(); const location = useLocation()
  const page = parsePage(search.get('page')); const type = Object.hasOwn(documentTypes, search.get('document_type')) ? search.get('document_type') : ''
  const { register, handleSubmit, reset, formState: { errors } } = useForm({ resolver: zodResolver(schema), defaultValues: { q: '', created_from: '', created_to: '' } })
  const q = (search.get('q') || '').slice(0,320)
  const from = /^\d{4}-\d{2}-\d{2}$/.test(search.get('created_from')) ? search.get('created_from') : ''
  const to = /^\d{4}-\d{2}-\d{2}$/.test(search.get('created_to')) ? search.get('created_to') : ''
  useEffect(() => reset({ q, created_from: from, created_to: to }), [q,from,to,reset])
  const query = useQuery({ queryKey: ['documents','list',q,type,from,to,page], queryFn: ({ signal }) => listDocuments({ q, document_type: type, created_from: from, created_to: to, page, page_size: 20 },signal), retry: false })
  useSessionError(query.error)
  const change = (values) => { const next = new URLSearchParams(search); for (const [key,value] of Object.entries(values)) { if (value) next.set(key,value); else next.delete(key) }; next.set('page','1'); setSearch(next) }
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="lg" sx={{ py: 4 }}>
    <PageHeading>Документы</PageHeading><Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1, my: 2 }}>
      <Button component={RouterLink} to="/documents/new/contract" variant="contained">Загрузить договор</Button>
      <Button component={RouterLink} to="/documents/new/commercial_offer" variant="outlined">Загрузить коммерческое предложение</Button>
    </Stack><Stack component="form" onSubmit={handleSubmit(change)} noValidate spacing={2} sx={{ mb: 3 }}>
      <TextField label="Поиск документов" {...register('q')} error={!!errors.q} helperText={errors.q?.message} />
      <TextField select label="Тип документа" value={type} onChange={(e) => change({ document_type: e.target.value })}><MenuItem value="">Все типы</MenuItem>{Object.entries(documentTypes).map(([value,label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}</TextField>
      <Stack direction={{ xs:'column',sm:'row' }} spacing={2}>{[['created_from','Загружен с (UTC)'],['created_to','Загружен по (UTC)']].map(([key,label]) => <TextField key={key} type="date" label={label} slotProps={{ inputLabel: { shrink:true } }} {...register(key)} error={!!errors[key]} helperText={errors[key]?.message} />)}</Stack>
      <Stack direction="row" spacing={1}><Button type="submit" variant="outlined">Найти</Button><Button onClick={() => setSearch({})}>Сбросить фильтры</Button></Stack>
    </Stack><RequestState query={query} label="Загрузка документов" />
    {!query.isError && query.data && <>{query.data.items.length ? <DocumentTable rows={query.data.items} returnUrl={location.pathname+location.search} /> : <Alert severity="info">Доступных документов на этой странице нет.</Alert>}
      <Pager page={page} total={query.data.total} busy={query.isFetching} onChange={(value) => { const next=new URLSearchParams(search);next.set('page',value);setSearch(next) }} label="документов" /></>}
  </Container>
}
