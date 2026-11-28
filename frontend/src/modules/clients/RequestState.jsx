import { Alert, Box, Button, CircularProgress } from '@mui/material'

export function RequestState({ query, label }) {
  if (query.isPending) return <Box sx={{ p: 4, textAlign: 'center' }}><CircularProgress aria-label={label} /></Box>
  if (query.isError && query.error.status !== 401) {
    const message = query.error.status === 404 ? 'Запись не найдена или недоступна.' : query.error.status === 403 ? 'Нет доступа к записи.' : query.error.message
    return <Alert severity="error" action={<Button onClick={() => query.refetch()}>Повторить</Button>}>{message}</Alert>
  }
  return null
}
