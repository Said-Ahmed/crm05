import {useState} from 'react'
import {Link as RouterLink} from 'react-router-dom'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {useForm,Controller} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {z} from 'zod'
import {Alert,Box,Button,Dialog,DialogActions,DialogContent,DialogTitle,MenuItem,Stack,TextField,Typography} from '@mui/material'
import {listContracts,linkInvoice,unlinkInvoice} from '../../services/documents.js'
import {invoiceContracts} from '../../services/invoices.js'
import {RequestState} from '../clients/RequestState.jsx'
import {Pager} from '../deals/DealTable.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {useActor} from '../deals/shared.js'
import {refreshInvoices} from './shared.js'
export function InvoiceContracts({record}){
  const [page,setPage]=useState(1);const [adding,setAdding]=useState(false);const [removing,setRemoving]=useState(null);const [success,setSuccess]=useState('')
  const actor=useActor();const cache=useQueryClient()
  const query=useQuery({queryKey:['invoice-contracts',record.id,page],queryFn:({signal})=>invoiceContracts(record.id,page,signal),retry:false})
  const mutation=useMutation({mutationFn:id=>unlinkInvoice(id,record.id),onSuccess:async()=>{if(await refreshInvoices(cache,actor.id)){setRemoving(null);setSuccess('Связь удалена. Договор и счёт сохранены.')}}})
  useSessionError(query.error);useSessionError(mutation.error)
  return <Box sx={{my:3}}><Stack direction="row" sx={{gap:1,flexWrap:'wrap',mb:2}}><Typography component="h2" variant="h5" sx={{flexGrow:1}}>Связанные договоры</Typography><Button onClick={()=>setAdding(true)}>Привязать договор</Button></Stack>
    {success&&<Alert severity="success" role="status" closeText="Закрыть сообщение" onClose={()=>setSuccess('')}>{success}</Alert>}
    <RequestState query={query} label="Загрузка договоров счёта"/>{!query.isError&&query.data&&<>
      {!query.data.items.length&&<Alert severity="info">Доступных связанных договоров на этой странице нет.</Alert>}
      <Stack spacing={1}>{query.data.items.map(contract=><Stack key={contract.id} direction="row" sx={{flexWrap:'wrap',gap:1}}><Button component={RouterLink} to={`/contracts/${contract.id}`} state={{documentReturnUrl:`/invoices/${record.id}`}}>{contract.contract_number||'Договор без номера'}{contract.contract_date?` от ${contract.contract_date}`:''}</Button><Button onClick={()=>{mutation.reset();setRemoving(contract)}}>Удалить связь с договором</Button></Stack>)}</Stack>
      <Pager page={page} total={query.data.total} busy={query.isFetching} onChange={setPage} label="договоров"/>
    </>}
    {adding&&<ContractPicker record={record} onClose={()=>setAdding(false)} onSuccess={()=>{setAdding(false);setSuccess('Договор связан со счётом.')}}/>}
    {removing&&<Dialog open onClose={mutation.isPending?undefined:()=>setRemoving(null)} aria-labelledby="remove-contract-title"><DialogTitle id="remove-contract-title">Удалить только связь с договором?</DialogTitle><DialogContent><Typography>Договор, файл и счёт останутся в CRM.</Typography>{mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}</DialogContent><DialogActions><Button onClick={()=>setRemoving(null)} disabled={mutation.isPending}>Отмена</Button><Button disabled={mutation.isPending} onClick={()=>mutation.mutate(removing.id)}>Подтвердить удаление связи</Button></DialogActions></Dialog>}
  </Box>
}
function ContractPicker({record,onClose,onSuccess}){
  const [page,setPage]=useState(1);const cache=useQueryClient();const actor=useActor()
  const {control,handleSubmit}=useForm({defaultValues:{contract_id:''},resolver:zodResolver(z.object({contract_id:z.string().min(1,'Выберите договор')}))})
  const query=useQuery({queryKey:['contracts','invoice-picker',record.client_id,page],queryFn:({signal})=>listContracts({client_id:record.client_id,page,page_size:20},signal),retry:false})
  const mutation=useMutation({mutationFn:values=>linkInvoice(values.contract_id,record.id),onSuccess:async()=>{if(await refreshInvoices(cache,actor.id))onSuccess()}})
  useSessionError(query.error);useSessionError(mutation.error)
  return <Dialog open fullWidth onClose={mutation.isPending?undefined:onClose} aria-labelledby="contract-picker-title"><DialogTitle id="contract-picker-title">Привязать договор</DialogTitle><Box component="form" noValidate onSubmit={handleSubmit(values=>mutation.mutate(values))}><DialogContent>
    <RequestState query={query} label="Загрузка доступных договоров"/>{mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}
    {!query.isError&&query.data&&<>{!query.data.items.length&&<Alert severity="info">Доступных договоров клиента на этой странице нет.</Alert>}
      <Controller name="contract_id" control={control} render={({field:{ref,...field},fieldState})=><TextField {...field} inputRef={ref} select fullWidth label="Договор клиента" sx={{mt:2}} disabled={mutation.isPending} error={!!fieldState.error} helperText={fieldState.error?.message}><MenuItem value="">Выберите договор</MenuItem>
        {field.value&&!query.data.items.some(c=>c.id===field.value)&&<MenuItem value={field.value}>Выбранный договор</MenuItem>}
        {query.data.items.map(c=><MenuItem key={c.id} value={c.id} disabled={!!c.archived_at}>{c.contract_number||'Договор без номера'}{c.contract_date?` от ${c.contract_date}`:''}</MenuItem>)}</TextField>}/>
      <Pager page={page} total={query.data.total} busy={query.isFetching||mutation.isPending} onChange={setPage} label="доступных договоров"/></>}
  </DialogContent><DialogActions><Button onClick={onClose} disabled={mutation.isPending}>Отмена</Button><Button type="submit" disabled={mutation.isPending||query.isPending||query.isError}>Привязать договор к счёту</Button></DialogActions></Box></Dialog>
}
