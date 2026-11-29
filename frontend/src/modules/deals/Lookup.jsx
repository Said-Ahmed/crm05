import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Controller } from 'react-hook-form'
import { Box, Button, MenuItem, Stack, TextField } from '@mui/material'
import { useSessionError } from '../auth/useSessionError.js'
import { RequestState } from '../clients/RequestState.jsx'

export function Lookup({ control, name, label, load, scope = '', selectedLabel, disabled = false, onChange, emptyLabel }) {
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['deal-lookup', name, scope, search, page],
    queryFn: ({ signal }) => load({ q: search, page, page_size: 20 }, signal), retry: false, enabled: !disabled })
  useSessionError(query.error)
  const items = query.isError ? [] : query.data?.items || []
  const labelOf = (row) => row.display_name || row.full_name || row.title || [row.first_name, row.last_name].filter(Boolean).join(' ')
  return <Box>
    <TextField fullWidth size="small" label={`Поиск: ${label.toLowerCase()}`} disabled={disabled} value={search}
      onChange={(event) => { setSearch(event.target.value); setPage(1) }} sx={{ mb: 1 }} />
    {!disabled && <RequestState query={query} label={`Загрузка: ${label.toLowerCase()}`} />}
    <Controller control={control} name={name} render={({ field: { ref, ...field }, fieldState }) =>
      <TextField {...field} inputRef={ref} fullWidth select label={label} disabled={disabled} slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}
        error={!!fieldState.error} helperText={fieldState.error?.message}
        onChange={(event) => { field.onChange(event); onChange?.(event.target.value) }}>
        <MenuItem value="">{emptyLabel || (name === 'client_id' ? 'Выберите клиента' : 'Не выбран')}</MenuItem>
        {field.value && !items.some((row) => row.id === field.value) && <MenuItem value={field.value}>{selectedLabel || (name === 'client_id' ? 'Выбранный клиент' : name === 'contact_id' ? 'Выбранный контакт' : name === 'deal_id' ? 'Выбранная сделка' : 'Выбранный сотрудник')}</MenuItem>}
        {items.map((row) => <MenuItem key={row.id} value={row.id} disabled={!!row.archived_at}>{labelOf(row)}{row.archived_at ? ' (архив)' : ''}</MenuItem>)}
      </TextField>} />
    {!disabled && query.data && <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
      <Button size="small" aria-label={`Предыдущие: ${label.toLowerCase()}`} disabled={page === 1 || query.isFetching} onClick={() => setPage(page - 1)}>Назад</Button>
      <Button size="small" aria-label={`Следующие: ${label.toLowerCase()}`} disabled={page * 20 >= query.data.total || query.isFetching} onClick={() => setPage(page + 1)}>Далее</Button>
    </Stack>}
  </Box>
}
