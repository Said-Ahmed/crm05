import {useEffect,useState} from 'react'
import {Link as RouterLink,useNavigate,useParams,useSearchParams} from 'react-router-dom'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {useForm,useFieldArray,useWatch} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {Alert,Box,Button,Container,MenuItem,Paper,Stack,TextField,Typography} from '@mui/material'
import {PageHeading} from '../../components/PageHeading.jsx'
import {RequestState} from '../clients/RequestState.jsx'
import {Lookup} from '../deals/Lookup.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {useActor,privileged} from '../deals/shared.js'
import {readableData} from '../documents/shared.js'
import {clientOptions,listDeals,getDeal,getDealOptions,getCurrencies} from '../../services/deals.js'
import {createInvoice,createFromDeal,getInvoice,updateInvoice,previewInvoice} from '../../services/invoices.js'
import {draftSchema,draftValues,payload,refreshInvoices,itemSchema} from './shared.js'
import {z} from 'zod'
export function InvoiceFormPage(){
  const {invoiceId}=useParams();const [search]=useSearchParams();const seed=search.get('deal_id')||''
  const record=useQuery({queryKey:['invoice',invoiceId],queryFn:({signal})=>getInvoice(invoiceId,signal),enabled:!!invoiceId,retry:false})
  const deal=useQuery({queryKey:['deal',seed],queryFn:({signal})=>getDeal(seed,signal),enabled:!invoiceId&&!!seed,retry:false})
  useSessionError(record.error);useSessionError(deal.error)
  const row=readableData(record)
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="md" sx={{py:4}}><Button component={RouterLink} to={invoiceId?`/invoices/${invoiceId}`:'/invoices'}>← К счетам</Button>
    <PageHeading sx={{my:2}}>{invoiceId?'Редактирование черновика':'Новый счёт'}</PageHeading>
    {invoiceId&&<RequestState query={record} label="Загрузка черновика"/>}{!invoiceId&&seed&&<RequestState query={deal} label="Загрузка сделки"/>}
    {row&&row.status!=='draft'?<Alert severity="info">Этот счёт уже нельзя редактировать.</Alert>:
      (!invoiceId||!!row)&&(!seed||!!deal.data||!!invoiceId)&&!deal.isError&&<DraftForm key={`${invoiceId||'new'}:${seed}:${search.get('client_id')||''}`} record={row} seed={deal.data} clientId={search.get('client_id')||''}/>}
  </Container>
}
function DraftForm({record,seed,clientId}){
  const [initial]=useState(()=>draftValues(record,seed?.client_id||clientId,seed?.id||''));const actor=useActor();const cache=useQueryClient();const navigate=useNavigate()
  const schema=draftSchema.refine(v=>privileged(actor)||!!v.deal_id,{path:['deal_id'],message:'Выберите свою сделку'})
  const {register,control,handleSubmit,setValue,getValues,trigger,formState:{errors}}=useForm({defaultValues:initial,resolver:zodResolver(schema)})
  const {fields,append,remove}=useFieldArray({control,name:'items'});const selectedClient=useWatch({control,name:'client_id'});const selectedDeal=useWatch({control,name:'deal_id'});const currency=useWatch({control,name:'currency'});const watchedItems=useWatch({control,name:'items'})
  const options=useQuery({queryKey:['invoice-defaults'],queryFn:({signal})=>getDealOptions(signal),retry:false})
  const currencies=useQuery({queryKey:['currencies'],queryFn:({signal})=>getCurrencies(signal),retry:false})
  const deal=useQuery({queryKey:['deal',selectedDeal],queryFn:({signal})=>getDeal(selectedDeal,signal),enabled:!!selectedDeal,retry:false})
  const mutation=useMutation({mutationFn:values=>{
    const body=payload(values,record?initial:null)
    if(record)return updateInvoice(record.id,body)
    if(seed){delete body.client_id;delete body.deal_id;return createFromDeal(seed.id,body)}
    return createInvoice(body)
  },onSuccess:async(saved)=>{if(await refreshInvoices(cache,actor.id))navigate(`/invoices/${saved.id}`,{replace:true,state:{success:record?'Черновик сохранён.':'Черновик создан.'}})}})
  const preview=useMutation({mutationFn:previewInvoice});const resetPreview=preview.reset
  const signature=JSON.stringify(watchedItems)
  useEffect(()=>resetPreview(),[signature,currency,resetPreview])
  useSessionError(mutation.error);useSessionError(options.error);useSessionError(currencies.error);useSessionError(deal.error);useSessionError(preview.error)
  const currentCurrency=currency||deal.data?.currency||options.data?.default_currency
  return <Stack component="form" noValidate onSubmit={handleSubmit(v=>mutation.mutate(v))} spacing={2}>
    {mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}{mutation.isPending&&<Typography role="status">Сохранение счёта…</Typography>}
    <Lookup control={control} name="client_id" label="Клиент" load={clientOptions} disabled={mutation.isPending||!!seed} onChange={()=>setValue('deal_id','')}/>
    <Lookup key={selectedClient} control={control} name="deal_id" label="Сделка" scope={`invoice-draft-${selectedClient}`} disabled={mutation.isPending||!!seed||!selectedClient}
      load={(params,signal)=>listDeals({...params,client_id:selectedClient},signal)} emptyLabel={privileged(actor)?'Без сделки':'Выберите свою сделку'}/>
    <RequestState query={options} label="Загрузка валюты компании"/><RequestState query={currencies} label="Загрузка валют"/>
    {selectedDeal&&<RequestState query={deal} label="Загрузка валюты сделки"/>}
    <TextField select label="Валюта счёта" value={currency} disabled={mutation.isPending} onChange={e=>setValue('currency',e.target.value)}>
      {currency&&!currencies.data?.some(c=>c.code===currency)&&<MenuItem value={currency}>{currency}</MenuItem>}
      <MenuItem value="">Автоматически ({deal.data?.currency||options.data?.default_currency||'загрузка'})</MenuItem>{currencies.data?.map(c=><MenuItem key={c.code} value={c.code}>{c.code}</MenuItem>)}
    </TextField>
    <TextField type="date" label="Оплатить до" {...register('due_date')} slotProps={{inputLabel:{shrink:true}}} disabled={mutation.isPending}/>
    <TextField label="Примечание" multiline minRows={2} {...register('notes')} disabled={mutation.isPending} error={!!errors.notes} helperText={errors.notes?.message}/>
    <Typography component="h2" variant="h5">Позиции счёта</Typography>
    {fields.map((field,index)=><Paper key={field.id} variant="outlined" sx={{p:2}}><Stack spacing={2}>
      <TextField label={`Описание позиции ${index+1}`} multiline {...register(`items.${index}.description`)} disabled={mutation.isPending} error={!!errors.items?.[index]?.description} helperText={errors.items?.[index]?.description?.message}/>
      <Stack direction={{xs:'column',sm:'row'}} spacing={2}><TextField fullWidth label={`Количество ${index+1}`} {...register(`items.${index}.quantity`)} disabled={mutation.isPending} error={!!errors.items?.[index]?.quantity} helperText={errors.items?.[index]?.quantity?.message} slotProps={{htmlInput:{inputMode:'decimal'}}}/>
        <TextField fullWidth label={`Цена ${index+1}`} {...register(`items.${index}.unit_price`)} disabled={mutation.isPending} error={!!errors.items?.[index]?.unit_price} helperText={errors.items?.[index]?.unit_price?.message} slotProps={{htmlInput:{inputMode:'decimal'}}}/></Stack>
      <Button disabled={mutation.isPending} onClick={()=>remove(index)}>Удалить позицию {index+1}</Button>
    </Stack></Paper>)}
    {errors.items?.message&&<Alert severity="error">{errors.items.message}</Alert>}
    <Button disabled={mutation.isPending||fields.length>=200} onClick={()=>append({description:'',quantity:'1',unit_price:'0.00'})}>Добавить позицию</Button>
    <Button disabled={mutation.isPending||preview.isPending} onClick={async()=>{const values=getValues('items');if(z.array(itemSchema).max(200).safeParse(values).success)preview.mutate(values);else await trigger('items')}}>Рассчитать на сервере</Button>
    {preview.isPending&&<Typography role="status">Расчёт…</Typography>}{preview.error&&<Alert severity="error">{preview.error.message}</Alert>}
    {preview.data&&<Alert severity="info" role="status">Предварительный итог: {preview.data.total} {currentCurrency}. Итог сохраняет сервер.</Alert>}
    <Box><Button type="submit" variant="contained" disabled={mutation.isPending}>Сохранить черновик</Button><Button component={RouterLink} to={record?`/invoices/${record.id}`:'/invoices'} disabled={mutation.isPending}>Отмена</Button></Box>
  </Stack>
}
