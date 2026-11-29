import { Alert, Box, Button, CircularProgress, Typography } from '@mui/material'

export function RequestState({ query, label, forbiddenMessage = 'Нет доступа к записи.' }) {
  if (query.isPending) return <Box role="status" sx={{ p: 4, textAlign: 'center' }}>
    <CircularProgress aria-label={label} />
    <Typography sx={{ mt: 1 }}>{label}…</Typography>
  </Box>
  if (query.isError && query.error.status !== 401) {
    const message = query.error.status === 404 ? 'Запись не найдена или недоступна.' : query.error.status === 403 ? forbiddenMessage : query.error.message
    return <Alert severity="error" action={<Button onClick={() => query.refetch()}>Повторить</Button>}>{message}</Alert>
  }
  if (query.isFetching && !query.isError) return <Typography role="status" sx={{ my: 1 }}>Обновление данных…</Typography>
  return null
}
