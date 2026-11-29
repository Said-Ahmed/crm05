import { useState } from 'react'
import { useLocation, useNavigate, useParams, useSearchParams, Link as RouterLink } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm, useWatch } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Alert, Box, Button, Container, MenuItem, Paper, Stack } from '@mui/material'
import { createDeal, getDeal, updateDeal, getDealOptions, clientOptions, ownerOptions, contactOptions } from '../../services/deals.js'
import { getClient } from '../../services/clients.js'
import { FormField } from '../clients/FormField.jsx'
import { RequestState } from '../clients/RequestState.jsx'
import { applyFieldErrors } from '../clients/forms.js'
import { useSessionError } from '../auth/useSessionError.js'
import { PageHeading } from '../../components/PageHeading.jsx'
import { canEdit, privileged, publishDeal, returnUrl, useActor, useCatalogs } from './shared.js'
import { defaults, dealSchema, payload } from './forms.js'
import { Lookup } from './Lookup.jsx'

function DealForm({ original, clientId, backUrl, options, currencies }) {
  const navigate = useNavigate()
  const cache = useQueryClient()
  const actor = useActor()
  const [initial] = useState(original)
  const [actorId] = useState(actor?.id)
  const assign = privileged(actor)
  const form = useForm({ defaultValues: defaults(original, clientId), resolver: zodResolver(dealSchema) })
  const selectedClient = useWatch({ control: form.control, name: 'client_id' })
  const selectedQuery = useQuery({ queryKey: ['client', selectedClient], queryFn: ({ signal }) => getClient(selectedClient, signal), enabled: !!selectedClient, retry: false })
  useSessionError(selectedQuery.error)
  const mutation = useMutation({ mutationFn: (body) => original ? updateDeal(original.id, body) : createDeal(body),
    onError: (error) => applyFieldErrors(error, form.setError, Object.keys(defaults())),
    onSuccess: async (record) => {
      if (await publishDeal(cache, record, actorId)) navigate(`/deals/${record.id}`, { replace: true, state: { dealReturnUrl: backUrl, success: original ? 'Изменения сделки сохранены.' : 'Сделка создана.' } })
    },
  })
  useSessionError(mutation.error)
  const terminalError = [403,404].includes(mutation.error?.status)
  return <Paper variant="outlined" sx={{ p: { xs: 2, md: 3 } }}>
    {mutation.isError && <Alert severity="error" sx={{ mb: 2 }}>{mutation.error.message}</Alert>}
    {mutation.isPending && <Box role="status">Сохранение сделки…</Box>}
    <Box component="form" noValidate onSubmit={form.handleSubmit((values) => mutation.mutate(payload(values, initial, assign)))}>
      <Box component="fieldset" disabled={mutation.isPending || terminalError} aria-busy={mutation.isPending} sx={{ border: 0, p: 0, m: 0, minWidth: 0 }}>
        <Stack spacing={2}>
          <FormField control={form.control} name="title" label="Название сделки" required disabled={mutation.isPending} />
          <Lookup control={form.control} name="client_id" label="Клиент" load={clientOptions} disabled={mutation.isPending} selectedLabel={selectedQuery.data?.display_name}
            onChange={(id) => { if (id !== selectedClient) form.setValue('contact_id', '', { shouldDirty: true }) }} />
          <Lookup key={selectedClient} control={form.control} name="contact_id" label="Контактное лицо" scope={selectedClient} selectedLabel={[original?.contact_first_name, original?.contact_last_name].filter(Boolean).join(' ')}
            disabled={!selectedClient || mutation.isPending} load={(params, signal) => contactOptions({ ...params, client_id: selectedClient }, signal)} />
          {assign && <Lookup control={form.control} name="owner_user_id" label="Ответственный" emptyLabel={original ? 'Оставить прежнего ответственного' : 'Текущий пользователь'} load={ownerOptions} disabled={mutation.isPending} selectedLabel={original?.owner_name} />}
          <FormField control={form.control} name="amount" label="Сумма" required disabled={mutation.isPending} slotProps={{ htmlInput: { inputMode: 'decimal' } }} />
          <FormField control={form.control} name="currency" label="Валюта сделки" select disabled={mutation.isPending} slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}>
            {!original && <MenuItem value="">Валюта компании ({options.default_currency})</MenuItem>}
            {currencies.map((c) => <MenuItem key={c.code} value={c.code}>{c.code} — {c.name} {c.symbol}</MenuItem>)}
          </FormField>
          <FormField control={form.control} name="expected_close_date" label="Плановая дата закрытия" disabled={mutation.isPending} type="date" slotProps={{ inputLabel: { shrink: true } }} />
          <FormField control={form.control} name="description" label="Описание" disabled={mutation.isPending} multiline minRows={3} />
          <Stack direction="row" spacing={1}><Button type="submit" variant="contained" disabled={mutation.isPending || terminalError}>Сохранить сделку</Button>
            <Button component={RouterLink} to={original ? `/deals/${original.id}` : backUrl} state={{ dealReturnUrl: backUrl }} disabled={mutation.isPending}>Отмена</Button></Stack>
        </Stack>
      </Box>
    </Box>
  </Paper>
}
export function DealFormPage() {
  const { dealId } = useParams()
  const [search] = useSearchParams()
  const location = useLocation()
  const actor = useActor()
  const backUrl = returnUrl(location.state)
  const catalog = useCatalogs()
  const options = useQuery({ queryKey: ['deal-options'], queryFn: ({ signal }) => getDealOptions(signal), retry: false })
  const query = useQuery({ queryKey: ['deal', dealId], queryFn: ({ signal }) => getDeal(dealId, signal), enabled: !!dealId, retry: false })
  useSessionError(query.error)
  useSessionError(options.error)
  const queries = [...catalog.queries, options, ...(dealId ? [query] : [])]
  const ready = queries.every((q) => q.data !== undefined && ![401,403,404].includes(q.error?.status))
  const forbidden = dealId && query.data && !canEdit(actor, query.data)
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="md" sx={{ py: 4 }}>
    <Button component={RouterLink} to={backUrl}>← К сделкам</Button><PageHeading sx={{ my: 2 }}>{dealId ? 'Редактирование сделки' : 'Новая сделка'}</PageHeading>
    {queries.map((q,i) => <RequestState key={i} query={q} label="Загрузка данных сделки" />)}
    {forbidden && <Alert severity="info">Сделка доступна только для чтения.</Alert>}
    {ready && !forbidden && <DealForm key={dealId || 'new'} original={query.data} clientId={search.get('client_id') || ''} backUrl={backUrl} options={options.data} currencies={catalog.currencies} />}
  </Container>
}
