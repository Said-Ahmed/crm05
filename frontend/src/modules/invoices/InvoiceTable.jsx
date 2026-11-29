import {Link as RouterLink} from 'react-router-dom'
import {Alert,Chip,Link,Table,TableBody,TableCell,TableContainer,TableHead,TableRow} from '@mui/material'
import {invoiceTitle,statuses} from './shared.js'
export function InvoiceTable({rows}){
  if(!rows.length)return <Alert severity="info">Доступных счетов на этой странице нет.</Alert>
  return <TableContainer role="region" aria-label="Счета" tabIndex={0}><Table sx={{minWidth:650}}><TableHead><TableRow>{['Счёт','Статус','Сумма','Дата','Оплатить до'].map(label=><TableCell key={label} scope="col">{label}</TableCell>)}</TableRow></TableHead><TableBody>{rows.map(row=><TableRow key={row.id}>
    <TableCell sx={{overflowWrap:'anywhere',maxWidth:250}}><Link component={RouterLink} to={`/invoices/${row.id}`}>{invoiceTitle(row)}</Link></TableCell>
    <TableCell><Chip size="small" color={row.overdue?'warning':'default'} label={row.overdue?'Просрочен':statuses[row.status]}/></TableCell>
    <TableCell sx={{whiteSpace:'nowrap'}}>{row.total} {row.currency}</TableCell><TableCell>{row.issue_date||'—'}</TableCell><TableCell>{row.due_date||'—'}</TableCell>
  </TableRow>)}</TableBody></Table></TableContainer>
}
