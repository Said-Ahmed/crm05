import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Alert, AppBar, Box, Button, CircularProgress, Container, Paper, Stack, TextField, Toolbar, Typography } from '@mui/material'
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
  return <Container maxWidth="xs" sx={{ py: 10 }}>
    <Paper variant="outlined" sx={{ p: 4 }}>
      <Typography variant="overline" color="primary">CRM · Отдел продаж</Typography>
      <Typography variant="h5" component="h1" sx={{ mb: 3 }}>Вход в CRM</Typography>
      <Stack component="form" spacing={2} noValidate onSubmit={handleSubmit((values) => mutation.mutate(values))}>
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
    onSuccess: async () => {
      await client.cancelQueries()
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== 'session' })
      client.setQueryData(['session'], null)
    },
  })
  if (session.isPending) return <Box sx={{ p: 6, textAlign: 'center' }}><CircularProgress aria-label="Проверка сессии" /></Box>
  if (session.isError) return <Container sx={{ py: 4 }}><Alert severity="error" action={<Button onClick={() => session.refetch()}>Повторить</Button>}>{session.error.message}</Alert></Container>
  if (!session.data) return <LoginForm />
  return <>
    <AppBar position="static" color="inherit" elevation={0} sx={{ borderBottom: '1px solid', borderColor: 'divider' }}>
      <Toolbar sx={{ gap: 2 }}>
        <Typography color="primary" sx={{ flexGrow: 1, fontWeight: 800 }}>CRM / Клиенты</Typography>
        <Typography variant="body2">{session.data.full_name}</Typography>
        <Button onClick={() => exit.mutate()} disabled={exit.isPending}>Выйти</Button>
      </Toolbar>
    </AppBar>
    {exit.isError && <Alert severity="error">{exit.error.message}</Alert>}
    {children}
  </>
}
