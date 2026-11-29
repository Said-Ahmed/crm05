import { useState } from 'react'
import { useLocation, useNavigate, useParams, Link as RouterLink } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm, useWatch } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Alert, Box, Button, Container, MenuItem, Paper, Stack } from '@mui/material'
import { createClient, getClient, updateClient } from '../../services/clients.js'
import { useSessionError } from '../auth/useSessionError.js'
import { PageHeading } from '../../components/PageHeading.jsx'
import { FormField } from './FormField.jsx'
import { RequestState } from './RequestState.jsx'
import { applyFieldErrors, clientDefaults, clientFields, clientPayload, clientSchema, listReturnUrl } from './forms.js'
import { clientStatuses, clientTypes } from './listParams.js'

function ClientForm({ original, type, listUrl }) {
  const navigate = useNavigate()
  const client = useQueryClient()
  const [initial] = useState(original)
  const actorId = client.getQueryData(['session'])?.id
  const { control, handleSubmit, setError } = useForm({ defaultValues: clientDefaults(original, type), resolver: zodResolver(clientSchema) })
  const currentType = useWatch({ control, name: 'client_type' })
  const mutation = useMutation({ mutationFn: (body) => original ? updateClient(original.id, body) : createClient(body) })
  useSessionError(mutation.error)
  const submit = (values) => mutation.mutate(clientPayload(values, initial), {
    onError: (error) => applyFieldErrors(error, setError, [...clientFields.map(([name]) => name), 'status', 'client_type']),
    onSuccess: (record) => {
      void client.invalidateQueries({ queryKey: ['clients'] })
      // Cancel older detail reads before publishing the mutation result.
      void client.cancelQueries({ queryKey: ['client', record.id] }).then(() => {
        if (client.getQueryData(['session'])?.id !== actorId) return
        client.setQueryData(['client', record.id], record)
        navigate(`/clients/${record.id}`, { replace: true, state: { listUrl, success: original ? 'Изменения клиента сохранены.' : 'Клиент создан.', duplicateWarning: record.duplicate_warning } })
      })
    },
  })
  const cancelUrl = original ? `/clients/${original.id}` : listUrl
  return <Paper variant="outlined" sx={{ p: { xs: 2, md: 3 } }}>
    <Box component="form" noValidate onSubmit={handleSubmit(submit)}>
      {mutation.isPending && <Box role="status" sx={{ mb: 2 }}>Сохранение клиента…</Box>}
      {mutation.isError && <Alert severity="error" sx={{ mb: 2 }}>{mutation.error.message}</Alert>}
      <Box component="fieldset" aria-busy={mutation.isPending} disabled={mutation.isPending} sx={{ border: 0, p: 0, m: 0, minWidth: 0 }}>
        <Stack spacing={2}>
          {original && <FormField control={control} name="client_type" label="Тип клиента" select>
            {Object.entries(clientTypes).map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
          </FormField>}
          {clientFields.filter(([name]) => currentType === 'company' ? !['first_name', 'last_name'].includes(name) : !['company_name', 'legal_name'].includes(name)).map(([name, label]) =>
            <FormField key={name} control={control} name={name} label={label} required={name === 'display_name'}
              multiline={['address', 'notes'].includes(name)} minRows={name === 'notes' ? 3 : undefined} />
          )}
          <FormField control={control} name="status" label="Статус клиента" select>
            {Object.entries(clientStatuses).filter(([value]) => value !== 'archived').map(([value, label]) => <MenuItem key={value} value={value}>{label}</MenuItem>)}
          </FormField>
          <Stack direction="row" spacing={1}>
            <Button type="submit" variant="contained" disabled={mutation.isPending}>{mutation.isPending ? 'Сохраняем…' : 'Сохранить'}</Button>
            <Button component={RouterLink} to={cancelUrl} state={{ listUrl }} disabled={mutation.isPending}>Отмена</Button>
          </Stack>
        </Stack>
      </Box>
    </Box>
  </Paper>
}

export function ClientFormPage() {
  const { clientId, type } = useParams()
  const location = useLocation()
  const listUrl = listReturnUrl(location.state)
  const query = useQuery({ queryKey: ['client', clientId], queryFn: ({ signal }) => getClient(clientId, signal), enabled: !!clientId, retry: false })
  useSessionError(query.error)
  const canKeepDraft = !query.isError || query.error.status === 0 || query.error.status >= 500
  if (!clientId && !Object.hasOwn(clientTypes, type)) return <Container component="main" id="main-content" tabIndex={-1} sx={{ py: 4 }}><PageHeading>Новый клиент</PageHeading><Alert severity="error">Неизвестный тип клиента.</Alert><Button component={RouterLink} to={listUrl}>К списку клиентов</Button></Container>
  const title = clientId ? 'Редактирование клиента' : type === 'company' ? 'Новая компания' : 'Новое физическое лицо'
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="md" sx={{ py: 4 }}>
    <Button component={RouterLink} to={clientId ? `/clients/${clientId}` : listUrl} state={{ listUrl }}>← Назад</Button>
    <PageHeading sx={{ my: 2 }}>{title}</PageHeading>
    {clientId && <RequestState query={query} label="Загрузка клиента" />}
    {clientId && !query.isError && query.data?.archived_at && <Alert severity="info">Архивный клиент доступен только для чтения.</Alert>}
    {(!clientId || (canKeepDraft && query.data && !query.data.archived_at)) &&
      <ClientForm key={clientId || type} original={query.data} type={type} listUrl={listUrl} />}
  </Container>
}
