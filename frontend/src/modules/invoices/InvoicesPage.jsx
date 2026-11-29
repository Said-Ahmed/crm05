import {useEffect} from 'react'
import {Link as RouterLink,useSearchParams} from 'react-router-dom'
import {useQuery} from '@tanstack/react-query'
import {useForm} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {z} from 'zod'
import {Button,Container,MenuItem,Stack,TextField} from '@mui/material'
import {PageHeading} from '../../components/PageHeading.jsx'
import {RequestState} from '../clients/RequestState.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {Pager} from '../deals/DealTable.jsx'
import {Lookup} from '../deals/Lookup.jsx'
import {clientOptions,listDeals,getCurrencies} from '../../services/deals.js'
import {listInvoices} from '../../services/invoices.js'
import {parsePage} from '../deals/shared.js'
import {InvoiceTable} from './InvoiceTable.jsx'
import {statuses} from './shared.js'
const schema=z.object({client_id:z.string(),deal_id:z.string(),date_from:z.string(),date_to:z.string()}).refine(v=>!v.date_from||!v.date_to||v.date_from<=v.date_to,{path:['date_to'],message:'Конец периода раньше начала'})
export function InvoicesPage(){
  const [search,setSearch]=useSearchParams();const page=parsePage(search.get('page'));const currencyQuery=useQuery({queryKey:['currencies'],queryFn:({signal})=>getCurrencies(signal),retry:false});const currencies=currencyQuery.data||[];useSessionError(currencyQuery.error)
  const status=Object.hasOwn(statuses,search.get('status'))?search.get('status'):''
  const currency=currencies.some(c=>c.code===search.get('currency'))?search.get('currency'):''
  const params={page,page_size:20,status,currency,...Object.fromEntries(['client_id','deal_id','date_from','date_to'].map(k=>[k,search.get(k)||'']))}
  const {control,register,handleSubmit,reset,formState:{errors}}=useForm({resolver:zodResolver(schema),defaultValues:{client_id:'',deal_id:'',date_from:'',date_to:''}})
  const serialized=search.toString()
  useEffect(()=>{const p=new URLSearchParams(serialized);reset(Object.fromEntries(['client_id','deal_id','date_from','date_to'].map(k=>[k,p.get(k)||''])))},[serialized,reset])
  const query=useQuery({queryKey:['invoices','list',params],queryFn:({signal})=>listInvoices(params,signal),retry:false});useSessionError(query.error)
  const change=values=>{const next=new URLSearchParams(search);for(const[k,v]of Object.entries(values)){if(v)next.set(k,v);else next.delete(k)}next.set('page','1');setSearch(next)}
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="lg" sx={{py:4}}><PageHeading>Счета</PageHeading>
    <Button component={RouterLink} to="/invoices/new" variant="contained" sx={{my:2}}>Новый счёт</Button>
    <Stack component="form" noValidate onSubmit={handleSubmit(change)} spacing={2} sx={{mb:3}}>
      <Stack direction={{xs:'column',sm:'row'}} spacing={2}><TextField select fullWidth label="Статус счёта" value={status} onChange={e=>change({status:e.target.value})}><MenuItem value="">Все статусы</MenuItem>{Object.entries(statuses).map(([v,label])=><MenuItem key={v} value={v}>{label}</MenuItem>)}</TextField>
        <TextField select fullWidth label="Валюта счёта" value={currency} onChange={e=>change({currency:e.target.value})}><MenuItem value="">Все валюты</MenuItem>{currencies.map(c=><MenuItem key={c.code} value={c.code}>{c.code}</MenuItem>)}</TextField></Stack>
      <Lookup control={control} name="client_id" label="Клиент" load={clientOptions} emptyLabel="Все клиенты"/>
      <Lookup control={control} name="deal_id" label="Сделка" load={listDeals} scope="invoice-filter" emptyLabel="Все сделки"/>
      <Stack direction={{xs:'column',sm:'row'}} spacing={2}>{[['date_from','Создан с (UTC)'],['date_to','Создан по (UTC)']].map(([name,label])=><TextField key={name} type="date" label={label} slotProps={{inputLabel:{shrink:true}}} {...register(name)} error={!!errors[name]} helperText={errors[name]?.message}/>)}</Stack>
      <Stack direction="row" spacing={1}><Button type="submit" variant="outlined">Применить фильтры</Button><Button onClick={()=>setSearch({})}>Сбросить фильтры</Button></Stack>
    </Stack>{<RequestState query={currencyQuery} label="Загрузка валют"/>}<RequestState query={query} label="Загрузка счетов"/>
    {!query.isError&&query.data&&<><InvoiceTable rows={query.data.items}/><Pager page={page} total={query.data.total} busy={query.isFetching} label="счетов" onChange={v=>{const next=new URLSearchParams(search);next.set('page',v);setSearch(next)}}/></>}
  </Container>
}
