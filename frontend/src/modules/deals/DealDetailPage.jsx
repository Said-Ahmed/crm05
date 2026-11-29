import { DealDocumentsPanel } from '../documents/ContextDocuments.jsx'
import { useState } from 'react'
import { Link as RouterLink, useLocation, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert, Box, Button, Container, Paper, Stack, Typography } from '@mui/material'
import { getDeal, getHistory } from '../../services/deals.js'
import { getClient } from '../../services/clients.js'
import { RequestState } from '../clients/RequestState.jsx'
import { PageHeading } from '../../components/PageHeading.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { canEdit, canMove, money, stageName, returnUrl, useActor, useCatalogs, utcTime } from './shared.js'
import { StageDialog } from './StageDialog.jsx'
import { Pager } from './DealTable.jsx'

function History({ id, stages }) {
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['deal-history', id, page], queryFn: ({ signal }) => getHistory(id, page, signal), retry: false })
  useSessionError(query.error)
  return <Box sx={{ mt: 3 }}><Typography variant="h5" component="h2">История этапов</Typography><RequestState query={query} label="Загрузка истории" />
    {!query.isError && query.data && <>
      {!query.data.items.length && <Typography>История этапов пуста.</Typography>}
      <Stack component="ol" spacing={2} sx={{ pl: 3 }}>{query.data.items.map((row) => <Box component="li" key={row.id} sx={{ overflowWrap: 'anywhere' }}>
        <Typography>{row.previous_stage_id ? (row.previous_stage_name || stageName(stages, row.previous_stage_id)) : 'Создание'} → {(row.new_stage_name || stageName(stages, row.new_stage_id))}</Typography>
        <Typography variant="body2">{utcTime(row.changed_at)} · Пользователь: {row.changed_by_name || 'Сотрудник'}</Typography>
        {row.reason && <Typography sx={{ whiteSpace: 'pre-wrap' }}>Причина: {row.reason}</Typography>}
      </Box>)}</Stack>
      <Pager page={page} total={query.data.total} onChange={setPage} busy={query.isFetching} label="записей истории" />
    </>}
  </Box>
}
export function DealDetailPage() {
  const { dealId } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const actor = useActor()
  const backUrl = returnUrl(location.state)
  const { stages, queries } = useCatalogs()
  const [moving, setMoving] = useState(null)
  const [success, setSuccess] = useState('')
  const query = useQuery({ queryKey: ['deal', dealId], queryFn: ({ signal }) => getDeal(dealId, signal), retry: false })
  useSessionError(query.error)
  const row = query.data
  const parent = useQuery({ queryKey: ['client', row?.client_id], queryFn: ({ signal }) => getClient(row.client_id, signal), enabled: !!row && !query.isError, retry: false })
  useSessionError(parent.error)
  const dismiss = () => { setSuccess(''); const { success: _success, ...state } = location.state || {}; navigate(location.pathname + location.search, { replace: true, state }) }
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="lg" sx={{ py: 4 }}>
    <Button component={RouterLink} to={backUrl}>← К сделкам</Button>
    <PageHeading sx={{ my: 2 }}>{!query.isError && row ? row.title : 'Карточка сделки'}</PageHeading>
    <RequestState query={query} label="Загрузка сделки" />
    {queries.map((q,i) => <RequestState key={i} query={q} label="Загрузка справочников" />)}
    {!query.isError && row && <>
      {(success || location.state?.success) && <Alert severity="success" role="status" onClose={dismiss} sx={{ mb: 2 }}>{success || location.state.success}</Alert>}
      {row.archived_at && <Alert severity="info" sx={{ mb: 2 }}>Сделка в архиве. Доступно только чтение.</Alert>}
      <Stack direction="row" sx={{ gap: 1, flexWrap: 'wrap', mb: 2 }}>
        {canEdit(actor, row) && <Button component={RouterLink} to={`/deals/${dealId}/edit`} state={{ dealReturnUrl: backUrl }} variant="outlined">Редактировать сделку</Button>}
        {canEdit(actor, row) && !queries.some((q) => q.isPending || q.isError) && <>
          <Button onClick={() => setMoving({})}>Изменить этап</Button>
          {stages.filter((s) => (s.is_won || s.is_lost) && s.id !== row.stage_id && canMove(actor, row, s)).map((s) => <Button key={s.id} onClick={() => setMoving({ target: s })}>{s.is_won ? 'Закрыть успешно' : 'Закрыть с проигрышем'}</Button>)}
        </>}
      </Stack>
      <Paper variant="outlined" sx={{ p: 3 }}><Stack spacing={1} sx={{ overflowWrap: 'anywhere' }}>
        <Typography>Этап: {(row.stage_name || stageName(stages, row.stage_id))}</Typography><Typography>Сумма: {money(row.amount, row.currency)}</Typography>
        <Typography>Клиент: <Button component={RouterLink} to={`/clients/${row.client_id}?tab=deals`}>{row.client_name || parent.data?.display_name || 'Клиент'}</Button></Typography>
        <RequestState query={parent} label="Загрузка клиента" />
        <Typography>Контакт: {[row.contact_first_name, row.contact_last_name].filter(Boolean).join(' ') || '—'}</Typography><Typography>Ответственный: {row.owner_name || 'Сотрудник'}</Typography>
        <Typography>Плановая дата: {row.expected_close_date || '—'}</Typography><Typography>Закрыта: {utcTime(row.closed_at)}</Typography>
        {row.lost_reason && <Typography>Причина проигрыша: {row.lost_reason}</Typography>}
        <Typography sx={{ whiteSpace: 'pre-wrap' }}>{row.description || 'Описание не заполнено.'}</Typography>
      </Stack></Paper>
      {canEdit(actor,row)&&<Button component={RouterLink} to={`/invoices/new?deal_id=${dealId}`} sx={{mt:2}}>Создать счёт из сделки</Button>}
      <DealDocumentsPanel key={`documents-${dealId}`} record={row} />
      <Button component={RouterLink} to={`/assistant?deal_id=${dealId}&action=analysis`} variant="outlined" sx={{my:2}}>Проанализировать сделку</Button>
      <History key={dealId} id={dealId} stages={stages} />
      {moving && <StageDialog deal={row} stages={stages} {...moving} onClose={() => setMoving(null)} onSuccess={() => setSuccess('Этап сделки изменён.')} />}
    </>}
  </Container>
}
