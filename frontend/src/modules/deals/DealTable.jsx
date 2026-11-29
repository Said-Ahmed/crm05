import { Link as RouterLink } from 'react-router-dom'
import { Box, Button, Chip, Link, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from '@mui/material'
import { money, stageName } from './shared.js'

export function Pager({ page, total, pageSize = 20, onChange, busy = false, label = 'сделок' }) {
  return <Stack direction="row" sx={{ gap: 1, alignItems: 'center', flexWrap: 'wrap', mt: 2 }}>
    <Typography variant="body2">Всего {label}: {total} · Страница {page}</Typography>
    <Button aria-label={`Предыдущая страница ${label}`} disabled={page <= 1 || busy} onClick={() => onChange(page - 1)}>Назад</Button>
    <Button aria-label={`Следующая страница ${label}`} disabled={page * pageSize >= total || busy} onClick={() => onChange(page + 1)}>Далее</Button>
  </Stack>
}
export function DealTable({ rows, stages, returnUrl }) {
  return <Box role="region" aria-label="Таблица сделок" tabIndex={0} sx={{ overflowX: 'auto' }}><Table size="small">
    <TableHead><TableRow>{['Сделка', 'Этап', 'Сумма', 'Плановая дата', 'Статус'].map((label) => <TableCell key={label} scope="col">{label}</TableCell>)}</TableRow></TableHead>
    <TableBody>{rows.map((row) => <TableRow key={row.id}>
      <TableCell sx={{ minWidth: 200, overflowWrap: 'anywhere' }}><Link component={RouterLink} to={`/deals/${row.id}`} state={{ dealReturnUrl: returnUrl }}>{row.title}</Link></TableCell>
      <TableCell>{(row.stage_name || stageName(stages, row.stage_id))}</TableCell><TableCell sx={{ whiteSpace: 'nowrap' }}>{money(row.amount, row.currency)}</TableCell>
      <TableCell>{row.expected_close_date || '—'}</TableCell><TableCell>{row.archived_at ? <Chip label="Архив" size="small" /> : row.closed_at ? 'Закрыта' : 'Открыта'}</TableCell>
    </TableRow>)}</TableBody>
  </Table></Box>
}
