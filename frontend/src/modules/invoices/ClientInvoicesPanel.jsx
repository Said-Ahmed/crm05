import {Link as RouterLink,useSearchParams} from 'react-router-dom'
import {useQuery} from '@tanstack/react-query'
import {Box,Button} from '@mui/material'
import {clientInvoices} from '../../services/invoices.js'
import {RequestState} from '../clients/RequestState.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {parsePage} from '../deals/shared.js'
import {Pager} from '../deals/DealTable.jsx'
import {InvoiceTable} from './InvoiceTable.jsx'
export function ClientInvoicesPanel({record}){
  const [search,setSearch]=useSearchParams();const page=parsePage(search.get('invoices_page'))
  const query=useQuery({queryKey:['invoices','client',record.id,page],queryFn:({signal})=>clientInvoices(record.id,page,signal),retry:false});useSessionError(query.error)
  return <Box>{!record.archived_at&&<Button component={RouterLink} to={`/invoices/new?client_id=${record.id}`} sx={{mb:2}}>Новый счёт клиента</Button>}
    <RequestState query={query} label="Загрузка счетов клиента"/>{!query.isError&&query.data&&<><InvoiceTable rows={query.data.items}/><Pager page={page} total={query.data.total} busy={query.isFetching} label="счетов клиента" onChange={v=>{const next=new URLSearchParams(search);next.set('invoices_page',v);setSearch(next)}}/></>}
  </Box>
}
