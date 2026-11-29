import { useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Controller, useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Alert, Box, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, Paper, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Typography } from '@mui/material'
import { createContact, listClientContacts, updateContact } from '../../services/clients.js'
import { useSessionError } from '../auth/useSessionError.js'
import { FormField } from './FormField.jsx'
import { RequestState } from './RequestState.jsx'
import { applyFieldErrors, contactDefaults, contactFields, contactPayload, contactSchema } from './forms.js'

function ContactForm({ record, clientId, onClose, onSaved }) {
  const { control, handleSubmit, setError } = useForm({ defaultValues: contactDefaults(record), resolver: zodResolver(contactSchema) })
  const mutation = useMutation({ mutationFn: (body) => record ? updateContact(record.id, body) : createContact(body) })
  useSessionError(mutation.error)
  const submit = (values) => mutation.mutate(contactPayload(values, clientId, record), {
    onError: (error) => applyFieldErrors(error, setError, [...contactFields.map(([name]) => name), 'is_primary']),
    onSuccess: onSaved,
  })
  return <Dialog open onClose={mutation.isPending ? undefined : onClose} fullWidth maxWidth="sm" aria-labelledby="contact-form-title">
    <Box component="form" noValidate onSubmit={handleSubmit(submit)}>
      <DialogTitle id="contact-form-title">{record ? 'Редактирование контакта' : 'Новый контакт'}</DialogTitle>
      <DialogContent>
        {mutation.isPending && <Box role="status" sx={{ mb: 2 }}>Сохранение контакта…</Box>}
        {mutation.isError && <Alert severity="error" sx={{ mb: 2 }}>{mutation.error.message}</Alert>}
        <Box component="fieldset" aria-busy={mutation.isPending} disabled={mutation.isPending} sx={{ border: 0, p: 0, m: 0, minWidth: 0 }}>
          <Stack spacing={2} sx={{ pt: 1 }}>
            {contactFields.map(([name, label]) => <FormField key={name} control={control} name={name} label={label} required={name === 'first_name'} />)}
            <Controller name="is_primary" control={control} render={({ field }) => <FormControlLabel
              control={<Checkbox checked={field.value} onChange={(event) => field.onChange(event.target.checked)} slotProps={{ input: { ref: field.ref } }} name={field.name} onBlur={field.onBlur} />}
              label="Основной контакт" />} />
          </Stack>
        </Box>
      </DialogContent>
      <DialogActions sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Button onClick={onClose} disabled={mutation.isPending}>Отмена</Button>
        <Button type="submit" variant="contained" disabled={mutation.isPending}>{mutation.isPending ? 'Сохраняем…' : 'Сохранить контакт'}</Button>
      </DialogActions>
    </Box>
  </Dialog>
}

export function ContactsPanel({ record }) {
  const client = useQueryClient()
  const [search, setSearch] = useSearchParams()
  const location = useLocation()
  const raw = search.get('contacts_page') || '1'
  const page = /^\d+$/.test(raw) && Number.isSafeInteger(Number(raw)) && Number(raw) > 0 ? Number(raw) : 1
  const [editor, setEditor] = useState(null)
  const [success, setSuccess] = useState(false)
  const query = useQuery({ queryKey: ['contacts', record.id, page], queryFn: ({ signal }) => listClientContacts(record.id, page, signal), retry: false })
  useSessionError(query.error)
  const changePage = (value) => { const next = new URLSearchParams(search); next.set('contacts_page', String(value)); setSearch(next, { state: location.state }) }
  const saved = () => {
    setEditor(null)
    setSuccess(true)
    void client.invalidateQueries({ queryKey: ['contacts', record.id] })
  }
  return <>
    <Stack direction="row" sx={{ alignItems: 'center', justifyContent: 'space-between', mb: 2, gap: 2, flexWrap: 'wrap' }}>
      <Typography variant="h6" component="h2">Контактные лица</Typography>
      {!record.archived_at && <Button variant="contained" onClick={() => { setSuccess(false); setEditor({ record: undefined }) }}>Добавить контакт</Button>}
    </Stack>
    {success && <Alert severity="success" role="status" closeText="Закрыть сообщение" onClose={() => setSuccess(false)} sx={{ mb: 2 }}>Контакт сохранён.</Alert>}
    <RequestState query={query} label="Загрузка контактов" />
    {!query.isError && query.data && <Paper variant="outlined">
      <TableContainer tabIndex={0} role="region" aria-label="Прокрутка контактов клиента"><Table aria-label="Контакты клиента" sx={{ minWidth: 650 }}>
        <TableHead><TableRow>{['Контакт', 'Должность', 'Телефон', 'Email', 'Действия'].map((label) => <TableCell key={label} scope="col">{label}</TableCell>)}</TableRow></TableHead>
        <TableBody>{query.data.items.map((contact) => <TableRow key={contact.id}>
          <TableCell component="th" scope="row" sx={{ overflowWrap: 'anywhere' }}>
            {[contact.first_name, contact.last_name].filter(Boolean).join(' ')}
            {contact.is_primary && <Chip size="small" label="Основной" sx={{ ml: 1 }} />}
            {contact.archived_at && <Chip size="small" label="Архивный" sx={{ ml: 1 }} />}
          </TableCell>
          {['position', 'phone', 'email'].map((field) => <TableCell key={field} sx={{ overflowWrap: 'anywhere', maxWidth: 240 }}>{contact[field] || '—'}</TableCell>)}
          <TableCell>{!record.archived_at && !contact.archived_at && <Button aria-label={`Редактировать контакт ${contact.first_name}`} onClick={() => { setSuccess(false); setEditor({ record: contact }) }}>Редактировать</Button>}</TableCell>
        </TableRow>)}</TableBody>
      </Table></TableContainer>
      {!query.data.items.length && <Typography role="status" sx={{ p: 3 }}>{query.data.total ? 'На этой странице контактов нет.' : 'Контактов пока нет.'}</Typography>}
      <Stack component="nav" aria-label="Страницы контактов" direction="row" sx={{ alignItems: 'center', gap: 1, p: 2, flexWrap: 'wrap' }}>
        <Typography variant="body2" sx={{ flexGrow: 1 }}>Всего: {query.data.total} · Страница {page}</Typography>
        {page > 1 && <Button onClick={() => changePage(1)}>На первую страницу</Button>}
        <Button disabled={page <= 1 || query.isFetching} onClick={() => changePage(page - 1)}>Предыдущая</Button>
        <Button disabled={page * query.data.page_size >= query.data.total || query.isFetching} onClick={() => changePage(page + 1)}>Следующая</Button>
      </Stack>
    </Paper>}
    {editor && !record.archived_at && <ContactForm record={editor.record} clientId={record.id} onClose={() => setEditor(null)} onSaved={saved} />}
  </>
}
