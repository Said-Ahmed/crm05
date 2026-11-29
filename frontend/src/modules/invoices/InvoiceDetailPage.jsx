import {InvoiceHistory} from './InvoiceHistory.jsx'
import {useEffect,useRef,useState} from 'react'
import {Link as RouterLink,useLocation,useParams} from 'react-router-dom'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {useForm} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {z} from 'zod'
import {Alert,Box,Button,Container,Dialog,DialogActions,DialogContent,DialogTitle,Paper,Stack,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,TextField,Typography} from '@mui/material'
import {PageHeading} from '../../components/PageHeading.jsx'
import {RequestState} from '../clients/RequestState.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {useActor,privileged} from '../deals/shared.js'
import {getClient} from '../../services/clients.js'
import {getDeal} from '../../services/deals.js'
import {getInvoice,issueInvoice,markPaid,cancelInvoice,downloadPdf} from '../../services/invoices.js'
import {invoiceTitle,statuses,refreshInvoices,businessTime} from './shared.js'
import {InvoiceContracts} from './InvoiceContracts.jsx'
function PdfButtons({record}){
  const cache=useQueryClient();const actor=useActor();const controller=useRef(null);const view=useRef(false);const [preview,setPreview]=useState(null)
  useEffect(()=>()=>controller.current?.abort(),[])
  useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview)},[preview])
  const mutation=useMutation({mutationFn:()=>{controller.current=new AbortController();return downloadPdf(record.id,controller.current.signal)},onSuccess:blob=>{
    if(controller.current.signal.aborted||cache.getQueryData(['session'])?.id!==actor.id)return
    const url=URL.createObjectURL(blob)
    if(view.current)setPreview(url)
    else{const a=document.createElement('a');a.href=url;a.download=`${record.invoice_number}.pdf`;a.click();setTimeout(()=>URL.revokeObjectURL(url),0)}
  }})
  useSessionError(mutation.error)
  return <Box><Stack direction="row" sx={{gap:1,flexWrap:'wrap'}}><Button onClick={()=>{view.current=true;mutation.mutate()}} disabled={mutation.isPending}>Просмотреть PDF</Button><Button onClick={()=>{view.current=false;mutation.mutate()}} disabled={mutation.isPending}>Скачать PDF</Button></Stack>
    {mutation.isPending&&<Typography role="status">Загрузка PDF…</Typography>}{mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}
    {preview&&<Dialog open fullWidth maxWidth="lg" onClose={()=>setPreview(null)} aria-labelledby="pdf-preview-title"><DialogTitle id="pdf-preview-title">PDF выставленного счёта</DialogTitle><DialogContent sx={{p:0}}><Typography sx={{px:3,py:1}}>Если браузер не отображает PDF, скачайте файл и откройте его в программе просмотра.</Typography><Box component="iframe" title="PDF счёта" src={preview} sx={{border:0,width:'100%',height:'70vh'}}/></DialogContent><DialogActions><Button component="a" href={preview} download={`${record.invoice_number}.pdf`}>Скачать открытый PDF</Button><Button onClick={()=>setPreview(null)}>Закрыть PDF</Button></DialogActions></Dialog>}
  </Box>
}
function ActionDialog({record,action,onClose,onSuccess}){
  const cache=useQueryClient();const actor=useActor()
  const {register,handleSubmit,formState:{errors}}=useForm({defaultValues:{reason:''},resolver:zodResolver(z.object({reason:action==='cancel'?z.string().trim().min(1,'Укажите причину отмены').max(4000,'Не более 4000 символов'):z.string()}))})
  const mutation=useMutation({mutationFn:values=>action==='issue'?issueInvoice(record.id):action==='paid'?markPaid(record.id):cancelInvoice(record.id,values.reason),onSuccess:async()=>{if(await refreshInvoices(cache,actor.id))onSuccess(action==='issue'?'Счёт выставлен.':action==='paid'?'Счёт отмечен оплаченным.':'Счёт отменён.')}})
  useSessionError(mutation.error)
  const title=action==='issue'?'Выставить счёт?':action==='paid'?'Отметить счёт оплаченным?':'Отменить выставленный счёт?'
  return <Dialog open fullWidth onClose={mutation.isPending?undefined:onClose} aria-labelledby="invoice-action-title"><DialogTitle id="invoice-action-title">{title}</DialogTitle><Box component="form" noValidate onSubmit={handleSubmit(values=>mutation.mutate(values))}><DialogContent>
    <Typography sx={{mb:2}}>{action==='issue'?'Будут зафиксированы номер, реквизиты и PDF. После выставления редактирование недоступно.':action==='paid'?'Дата и время оплаты будут установлены сервером.':'Счёт и PDF сохранятся в истории.'}</Typography>
    {action==='cancel'&&<TextField fullWidth multiline minRows={2} label="Причина отмены" {...register('reason')} disabled={mutation.isPending} error={!!errors.reason} helperText={errors.reason?.message}/>}
    {mutation.isPending&&<Typography role="status">Выполнение действия…</Typography>}{mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}
  </DialogContent><DialogActions><Button onClick={onClose} disabled={mutation.isPending}>Назад</Button><Button type="submit" disabled={mutation.isPending}>Подтвердить действие</Button></DialogActions></Box></Dialog>
}
export function InvoiceDetailPage(){
  const {invoiceId}=useParams();const actor=useActor();const location=useLocation();const [action,setAction]=useState(null);const [success,setSuccess]=useState('')
  const query=useQuery({queryKey:['invoice',invoiceId],queryFn:({signal})=>getInvoice(invoiceId,signal),retry:false});useSessionError(query.error)
  const row=query.isError?null:query.data
  const customer=useQuery({queryKey:['client',row?.client_id],queryFn:({signal})=>getClient(row.client_id,signal),enabled:!!row,retry:false})
  const deal=useQuery({queryKey:['deal',row?.deal_id],queryFn:({signal})=>getDeal(row.deal_id,signal),enabled:!!row?.deal_id,retry:false})
  useSessionError(customer.error);useSessionError(deal.error)
  const accessible=row&&!customer.isError&&!deal.isError
  const editable=accessible&&!customer.data?.archived_at&&!deal.data?.archived_at&&row.status==='draft'
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="lg" sx={{py:4}}><Button component={RouterLink} to="/invoices">← К счетам</Button><PageHeading sx={{my:2,overflowWrap:'anywhere'}}>{row?invoiceTitle(row):'Карточка счёта'}</PageHeading>
    <RequestState query={query} label="Загрузка счёта"/>{accessible&&<>
      {(success||location.state?.success)&&<Alert severity="success" role="status">{success||location.state.success}</Alert>}
      <Typography sx={{my:2}}>{row.overdue?'Просрочен':statuses[row.status]} · {row.total} {row.currency}</Typography>
      <Stack direction="row" sx={{gap:1,flexWrap:'wrap',mb:2}}>
        {editable&&<Button component={RouterLink} to={`/invoices/${invoiceId}/edit`} variant="outlined">Редактировать черновик</Button>}
        {editable&&privileged(actor)&&<Button onClick={()=>setAction('issue')} variant="contained">Выставить счёт</Button>}
        {row.status==='issued'&&privileged(actor)&&<><Button onClick={()=>setAction('paid')}>Отметить оплаченным</Button><Button onClick={()=>setAction('cancel')}>Отменить счёт</Button></>}
      </Stack>
      <Paper variant="outlined" sx={{p:2,overflowWrap:'anywhere'}}><Stack spacing={1}>
        <RequestState query={customer} label="Загрузка клиента счёта"/>{customer.data&&<Button component={RouterLink} to={`/clients/${row.client_id}?tab=invoices`}>{customer.data.display_name}</Button>}
        {row.deal_id&&<><RequestState query={deal} label="Загрузка сделки счёта"/>{deal.data&&<Button component={RouterLink} to={`/deals/${row.deal_id}`}>{deal.data.title}</Button>}</>}
        <Typography>Дата выставления: {row.issue_date||'—'}</Typography><Typography>Оплатить до: {row.due_date||'—'}</Typography>
        {row.paid_at&&<Typography>Оплата: {businessTime(row.paid_at,row.business_timezone)}</Typography>}
        {row.cancel_reason&&<Typography>Причина отмены: {row.cancel_reason}</Typography>}
        <Typography sx={{whiteSpace:'pre-wrap'}}>{row.notes}</Typography>
        {row.status!=='draft'&&<PdfButtons key={row.id} record={row}/>}
      </Stack></Paper>
      <TableContainer role="region" aria-label="Позиции счёта" tabIndex={0} sx={{my:3}}><Table sx={{minWidth:550}}><TableHead><TableRow>{['Описание','Количество','Цена','Сумма'].map(label=><TableCell key={label} scope="col">{label}</TableCell>)}</TableRow></TableHead><TableBody>{row.items.map(item=><TableRow key={item.id}><TableCell sx={{overflowWrap:'anywhere',maxWidth:400}}>{item.description}</TableCell><TableCell>{item.quantity}</TableCell><TableCell>{item.unit_price} {row.currency}</TableCell><TableCell>{item.line_total} {row.currency}</TableCell></TableRow>)}</TableBody></Table></TableContainer>
      {row.company_snapshot&&<Box sx={{my:2,overflowWrap:'anywhere'}}><Typography component="h2" variant="h6">Зафиксированные реквизиты</Typography><Typography>Поставщик: {row.company_snapshot.legal_name||row.company_snapshot.company_name}</Typography><Typography>Покупатель: {row.billing_snapshot?.legal_name||row.billing_snapshot?.display_name}</Typography></Box>}
      <InvoiceContracts record={row}/><InvoiceHistory key={row.id} record={row}/>
      {action&&<ActionDialog record={row} action={action} onClose={()=>setAction(null)} onSuccess={message=>{setAction(null);setSuccess(message)}}/>}
    </>}
  </Container>
}
