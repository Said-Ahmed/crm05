import { useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Box, Button, Link, Paper, Stack, Typography } from '@mui/material'
import { listDeals } from '../../services/deals.js'
import { RequestState } from '../clients/RequestState.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { canEdit, canMove, money, useActor } from './shared.js'
import { Pager } from './DealTable.jsx'

function Column({ stage, filters, returnUrl, actor, dragged, onDrag, onMove }) {
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['deals', 'kanban', filters, stage.id, page],
    queryFn: ({ signal }) => listDeals({ ...filters, stage_id: stage.id, page, page_size: 20 }, signal), retry: false })
  useSessionError(query.error)
  const allowed = dragged && canMove(actor, dragged, stage) && dragged.stage_id !== stage.id
  return <Paper variant="outlined" role="region" aria-label={`Этап: ${stage.name}`} sx={{ p: 2, width: 300, flexShrink: 0, bgcolor: allowed ? 'action.hover' : 'background.paper' }}
    onDragOver={(event) => { if (allowed) { event.preventDefault(); event.dataTransfer.dropEffect = 'move' } }}
    onDrop={(event) => { event.preventDefault(); if (allowed) onMove(dragged, stage); onDrag(null) }}>
    <Typography component="h2" variant="h6">{stage.name}</Typography>
    <RequestState query={query} label={`Загрузка этапа ${stage.name}`} />
    {!query.isError && query.data && <>
      {!query.data.items.length && <Typography color="text.secondary" sx={{ my: 2 }}>На этой странице сделок нет.</Typography>}
      <Stack spacing={2} sx={{ my: 2 }}>{query.data.items.map((row) => <Paper component="article" variant="outlined" key={row.id} sx={{ p: 2, overflowWrap: 'anywhere' }}
        draggable={canEdit(actor, row)} onDragStart={(event) => { onDrag(row); event.dataTransfer.effectAllowed = 'move'; event.dataTransfer.setData('text/plain', row.id) }} onDragEnd={() => onDrag(null)}>
        <Link component={RouterLink} to={`/deals/${row.id}`} state={{ dealReturnUrl: returnUrl }}>{row.title}</Link>
        <Typography sx={{ mt: 1 }}>{money(row.amount, row.currency)}</Typography>
        <Typography variant="body2">{row.expected_close_date || 'Без плановой даты'}{row.archived_at ? ' · Архив' : ''}</Typography>
        {canEdit(actor, row) && <Button size="small" onClick={() => onMove(row)} aria-label={`Изменить этап: ${row.title}`}>Изменить этап</Button>}
      </Paper>)}</Stack>
      <Pager page={page} total={query.data.total} onChange={setPage} busy={query.isFetching} label={`на этапе ${stage.name}`} />
    </>}
  </Paper>
}
export function Kanban({ stages, filters, returnUrl, onMove }) {
  const [dragged, setDragged] = useState(null)
  const actor = useActor()
  return <Box role="region" aria-label="Воронка сделок" tabIndex={0} sx={{ display: 'flex', gap: 2, overflowX: 'auto', pb: 2, alignItems: 'flex-start' }}>
    {[...stages].filter((s) => !filters.stage_id || s.id === filters.stage_id).sort((a, b) => a.position - b.position).map((stage) =>
      <Column key={JSON.stringify([stage.id, filters])} stage={stage} filters={filters} returnUrl={returnUrl} actor={actor} dragged={dragged} onDrag={setDragged} onMove={onMove} />)}
    {!stages.length && <Typography>Активные этапы не настроены.</Typography>}
  </Box>
}
