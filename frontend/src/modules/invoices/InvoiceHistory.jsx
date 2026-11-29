import {useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {Box,Typography} from '@mui/material'
import {invoiceHistory} from '../../services/invoices.js'
import {RequestState} from '../clients/RequestState.jsx'
import {Pager} from '../deals/DealTable.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {businessTime} from './shared.js'
const actions={'invoice.created':'Создание черновика','invoice.updated':'Изменение черновика','invoice.issued':'Выставление счёта','invoice.paid':'Оплата','invoice.cancelled':'Отмена'}
export function InvoiceHistory({record}){
  const [page,setPage]=useState(1)
  const query=useQuery({queryKey:['invoice-history',record.id,page],queryFn:({signal})=>invoiceHistory(record.id,page,signal),retry:false});useSessionError(query.error)
  return <Box sx={{my:3}}><Typography component="h2" variant="h5">История счёта</Typography><RequestState query={query} label="Загрузка истории счёта"/>
    {!query.isError&&query.data&&<><Box component="ol" sx={{pl:3}}>{query.data.items.map(row=><Box component="li" key={row.id} sx={{mb:2,overflowWrap:'anywhere'}}><Typography>{actions[row.action]||'Изменение счёта'}</Typography><Typography variant="body2">{businessTime(row.changed_at,record.business_timezone)} · {row.actor_name||'Сотрудник'}</Typography>{row.cancel_reason&&<Typography>{row.cancel_reason}</Typography>}</Box>)}</Box><Pager page={page} total={query.data.total} busy={query.isFetching} onChange={setPage} label="событий счёта"/></>}
  </Box>
}
