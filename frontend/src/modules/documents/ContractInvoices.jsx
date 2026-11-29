import {Link as RouterLink} from 'react-router-dom'
import { useState,useRef,useEffect } from 'react'
import { useMutation,useQuery,useQueryClient } from '@tanstack/react-query'
import { useForm,Controller } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Alert,Box,Button,Dialog,DialogActions,DialogContent,DialogTitle,MenuItem,Stack,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,TextField,Typography } from '@mui/material'
import { contractInvoices,invoiceOptions,getInvoice,linkInvoice,unlinkInvoice } from '../../services/documents.js'
import { RequestState } from '../clients/RequestState.jsx'
import { Pager } from '../deals/DealTable.jsx'
import { useActor } from '../deals/shared.js'
import { useSessionError } from '../auth/useSessionError.js'
import { invoiceStatuses,refreshDocuments } from './shared.js'
const label=(row)=>row.invoice_number||'Черновик счёта'
function InvoiceDialog({id,onClose}){
  const query=useQuery({queryKey:['linked-invoice',id],queryFn:({signal})=>getInvoice(id,signal),retry:false})
  useSessionError(query.error)
  return <Dialog open onClose={onClose} fullWidth maxWidth="md" aria-labelledby="invoice-title"><DialogTitle id="invoice-title">Счёт</DialogTitle><DialogContent>
    <RequestState query={query} label="Загрузка счёта"/>{!query.isError&&query.data&&<Stack spacing={2} sx={{overflowWrap:'anywhere'}}>
      <Typography component="h3" variant="h6">{label(query.data)}</Typography><Button component={RouterLink} to={`/invoices/${id}`}>Открыть карточку счёта</Button><Typography>{invoiceStatuses[query.data.status]} · {query.data.total} {query.data.currency}</Typography>
      <Typography>Срок оплаты: {query.data.due_date||'Не указан'}</Typography><Typography sx={{whiteSpace:'pre-wrap'}}>{query.data.notes}</Typography>
      <TableContainer role="region" aria-label="Позиции счёта" tabIndex={0}><Table sx={{minWidth:460}}><TableHead><TableRow>{['Описание','Количество','Цена','Сумма'].map(x=><TableCell scope="col" key={x}>{x}</TableCell>)}</TableRow></TableHead><TableBody>{query.data.items.map(item=><TableRow key={item.id}><TableCell sx={{overflowWrap:'anywhere',maxWidth:250}}>{item.description}</TableCell><TableCell>{item.quantity}</TableCell><TableCell>{item.unit_price} {query.data.currency}</TableCell><TableCell>{item.line_total} {query.data.currency}</TableCell></TableRow>)}</TableBody></Table></TableContainer>
    </Stack>}
  </DialogContent><DialogActions><Button onClick={onClose}>Закрыть счёт</Button></DialogActions></Dialog>
}
function LinkDialog({contract,onClose,onSuccess}){
  const [page,setPage]=useState(1);const client=useQueryClient();const actor=useActor()
  const {control,handleSubmit}=useForm({defaultValues:{invoice_id:''},resolver:zodResolver(z.object({invoice_id:z.string().min(1,'Выберите счёт')}))})
  const query=useQuery({queryKey:['invoice-options',contract.client_id,page],queryFn:({signal})=>invoiceOptions(contract.client_id,page,signal),retry:false})
  const mutation=useMutation({mutationFn:({invoice_id})=>linkInvoice(contract.id,invoice_id),onSuccess:async()=>{if(await refreshDocuments(client,actor.id))onSuccess('Счёт связан с договором.')}})
  useSessionError(query.error);useSessionError(mutation.error)
  return <Dialog open onClose={mutation.isPending?undefined:onClose} fullWidth aria-labelledby="link-title"><DialogTitle id="link-title">Привязать счёт</DialogTitle>
    <Box component="form" noValidate onSubmit={handleSubmit(values=>mutation.mutate(values))}><DialogContent>
      <RequestState query={query} label="Загрузка доступных счетов"/>{mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}
      {mutation.isPending&&<Typography role="status">Привязка счёта…</Typography>}
      {!query.isError&&query.data&&<>{!query.data.items.length&&<Alert severity="info">Доступных счетов клиента на этой странице нет.</Alert>}
        <Controller control={control} name="invoice_id" render={({field:{ref,...field},fieldState})=><TextField {...field} inputRef={ref} select fullWidth label="Счёт клиента" error={!!fieldState.error} helperText={fieldState.error?.message} disabled={mutation.isPending} sx={{mt:2}}>
          <MenuItem value="">Выберите счёт</MenuItem>{field.value&&!query.data.items.some(row=>row.id===field.value)&&<MenuItem value={field.value}>Выбранный счёт</MenuItem>}
          {query.data.items.map(row=><MenuItem key={row.id} value={row.id} sx={{whiteSpace:'normal'}}>{label(row)} · {row.total} {row.currency}{row.due_date?` · до ${row.due_date}`:''}</MenuItem>)}
        </TextField>}/><Pager page={page} total={query.data.total} busy={query.isFetching||mutation.isPending} onChange={setPage} label="доступных счетов"/></>}
    </DialogContent><DialogActions><Button onClick={onClose} disabled={mutation.isPending}>Отмена</Button><Button type="submit" disabled={mutation.isPending||query.isError||query.isPending}>Привязать</Button></DialogActions></Box>
  </Dialog>
}
export function ContractInvoices({contract,editable}){
  const [page,setPage]=useState(1);const [linking,setLinking]=useState(false);const [removing,setRemoving]=useState(null);const [viewing,setViewing]=useState(null);const [success,setSuccess]=useState('')
  const heading=useRef(null)
  useEffect(()=>{if(success&&!removing&&!linking)heading.current?.focus()},[success,removing,linking])
  const client=useQueryClient();const actor=useActor()
  const query=useQuery({queryKey:['contract-invoices',contract.id,page],queryFn:({signal})=>contractInvoices(contract.id,page,signal),retry:false})
  const mutation=useMutation({mutationFn:(id)=>unlinkInvoice(contract.id,id),onSuccess:async()=>{if(await refreshDocuments(client,actor.id)){setRemoving(null);setSuccess('Связь удалена. Счёт и договор сохранены.')}}})
  useSessionError(query.error);useSessionError(mutation.error)
  return <Box><Stack direction="row" sx={{gap:1,flexWrap:'wrap',mb:2}}><Typography component="h2" tabIndex={-1} ref={heading} variant="h5" sx={{flexGrow:1}}>Связанные счета</Typography>{editable&&<Button onClick={()=>setLinking(true)} variant="outlined">Привязать счёт</Button>}</Stack>
    {success&&<Alert severity="success" role="status" closeText="Закрыть сообщение" onClose={()=>setSuccess('')}>{success}</Alert>}
    <RequestState query={query} label="Загрузка связанных счетов"/>
    {!query.isError&&query.data&&<>{query.data.items.length?<TableContainer role="region" aria-label="Связанные счета" tabIndex={0}><Table sx={{minWidth:550}}><TableHead><TableRow>{['Счёт','Статус','Сумма','Действия'].map(x=><TableCell key={x} scope="col">{x}</TableCell>)}</TableRow></TableHead><TableBody>{query.data.items.map(row=><TableRow key={row.id}><TableCell><Button onClick={()=>setViewing(row.id)} aria-label={`Открыть счёт: ${label(row)} · ${row.total} ${row.currency}`}>{label(row)}</Button></TableCell><TableCell>{invoiceStatuses[row.status]}</TableCell><TableCell>{row.total} {row.currency}</TableCell><TableCell><Button onClick={()=>{mutation.reset();setRemoving(row)}}>Удалить связь</Button></TableCell></TableRow>)}</TableBody></Table></TableContainer>:<Alert severity="info">Связанных доступных счетов на этой странице нет.</Alert>}
      <Pager page={page} total={query.data.total} busy={query.isFetching} onChange={setPage} label="связанных счетов"/></>}
    {linking&&<LinkDialog contract={contract} onClose={()=>setLinking(false)} onSuccess={(message)=>{setLinking(false);setSuccess(message)}}/>}
    {viewing&&<InvoiceDialog id={viewing} onClose={()=>setViewing(null)}/>}
    {removing&&<Dialog open onClose={mutation.isPending?undefined:()=>setRemoving(null)} aria-labelledby="unlink-title"><DialogTitle id="unlink-title">Удалить связь со счётом?</DialogTitle><DialogContent><Typography>Счёт, договор и файл останутся в CRM.</Typography>{mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}{mutation.isPending&&<Typography role="status">Удаление связи…</Typography>}</DialogContent><DialogActions><Button disabled={mutation.isPending} onClick={()=>setRemoving(null)}>Отмена</Button><Button disabled={mutation.isPending} onClick={()=>mutation.mutate(removing.id)}>Подтвердить удаление связи</Button></DialogActions></Dialog>}
  </Box>
}
