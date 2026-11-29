import { NavLink } from 'react-router-dom'
import { useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Alert, AppBar, Box, Button, CircularProgress, Container, Paper, Stack, TextField, Toolbar, Typography } from '@mui/material'
import { PageHeading } from '../../components/PageHeading.jsx'
import { clearPrivateQueries, endSession } from './useSessionError.js'
import { getCurrentUser, login, logout } from '../../services/auth.js'

const schema = z.object({
  email: z.string().trim().email('Введите корректный email'),
  password: z.string().min(1, 'Введите пароль').max(1024, 'Слишком длинный пароль'),
})

function LoginForm() {
  const client = useQueryClient()
  const { register, handleSubmit, resetField, formState: { errors } } = useForm({ defaultValues: { email: '', password: '' }, resolver: zodResolver(schema) })
  const mutation = useMutation({
    mutationFn: login,
    onSuccess: async (user) => {
      await client.cancelQueries()
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== 'session' })
      client.setQueryData(['session'], user)
    },
    onError: () => resetField('password'),
  })
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="xs" sx={{ py: 10 }}>
    <Paper variant="outlined" sx={{ p: 4 }}>
      <Typography variant="overline" color="primary">CRM · Отдел продаж</Typography>
      <PageHeading variant="h5" sx={{ mb: 3 }}>Вход в CRM</PageHeading>
      <Stack component="form" spacing={2} noValidate onSubmit={handleSubmit((values) => mutation.mutate(values))}>
        {mutation.isPending && <Box role="status">Вход в CRM…</Box>}
        {mutation.isError && <Alert severity="error">{mutation.error.message}</Alert>}
        <TextField label="Email" autoComplete="username" type="email" {...register('email')}
          error={!!errors.email} helperText={errors.email?.message} />
        <TextField label="Пароль" autoComplete="current-password" type="password" {...register('password')}
          error={!!errors.password} helperText={errors.password?.message} />
        <Button type="submit" variant="contained" disabled={mutation.isPending}>
          {mutation.isPending ? 'Входим…' : 'Войти'}
        </Button>
      </Stack>
    </Paper>
  </Container>
}

export function SessionGate({ children }) {
  const client = useQueryClient()
  const session = useQuery({ queryKey: ['session'], queryFn: getCurrentUser, retry: false })
  const exit = useMutation({
    mutationFn: logout,
    onSuccess: () => endSession(client),
  })
  useEffect(() => {
    // /auth/me maps 401 to null; clear cached CRM data on that path as well.
    if (session.data === null) void clearPrivateQueries(client)
  }, [session.data, client])
  if (session.isPending) return <Box component="main" id="main-content" tabIndex={-1} role="status" sx={{ p: 6, textAlign: 'center' }}><CircularProgress aria-label="Проверка сессии" /><Typography>Проверка сессии…</Typography></Box>
  if (session.isError) return <Container component="main" id="main-content" tabIndex={-1} sx={{ py: 4 }}><PageHeading>Вход в CRM</PageHeading><Alert severity="error" action={<Button onClick={() => session.refetch()}>Повторить</Button>}>{session.error.message}</Alert></Container>
  if (!session.data) return <LoginForm />
  return <>
    <AppBar position="static" color="inherit" elevation={0} sx={{ borderBottom: '1px solid', borderColor: 'divider' }}>
      <Toolbar sx={{ gap: 1, py: 1, flexWrap: 'wrap' }}>
        <Typography color="primary" sx={{ flexGrow: 1, fontWeight: 800 }}>CRM</Typography>
        <Box component="nav" aria-label="Основная навигация" sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
          <Button component={NavLink} to="/assistant">AI-помощник</Button><Button component={NavLink} to="/dashboard">Dashboard</Button><Button component={NavLink} to="/clients">Клиенты</Button><Button component={NavLink} to="/deals">Сделки</Button><Button component={NavLink} to="/documents">Документы</Button><Button component={NavLink} to="/invoices">Счета</Button>{session.data.role==='admin'&&<Button component={NavLink} to="/settings/company">Компания</Button>}
        </Box>
        <Typography variant="body2" sx={{ minWidth: 0, maxWidth: '100%', overflowWrap: 'anywhere' }}>{session.data.full_name}</Typography>
        <Button sx={{ flexShrink: 0 }} onClick={() => exit.mutate()} disabled={exit.isPending}>{exit.isPending ? 'Выходим…' : 'Выйти'}</Button>
      </Toolbar>
    </AppBar>
    {exit.isPending && <Box role="status" sx={{ px: 3, py: 1 }}>Завершение сессии…</Box>}
    {exit.isError && <Alert severity="error">{exit.error.message}</Alert>}
    {children}
  </>
}
