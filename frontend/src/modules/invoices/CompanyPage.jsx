import {useState} from 'react'
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query'
import {useForm,Controller} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {z} from 'zod'
import {Alert,Button,Container,MenuItem,Stack,TextField} from '@mui/material'
import {PageHeading} from '../../components/PageHeading.jsx'
import {RequestState} from '../clients/RequestState.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {getCompany,updateCompany} from '../../services/invoices.js'
import {getCurrencies} from '../../services/deals.js'
import {useActor} from '../deals/shared.js'
const fields=[['company_name','Название компании'],['legal_name','Юридическое название'],['tax_id','Налоговый номер'],['address','Адрес'],['phone','Телефон'],['email','Email'],['timezone','Часовой пояс IANA'],['invoice_prefix','Префикс счёта'],['bank_name','Название банка'],['bic','БИК'],['settlement_account','Расчётный счёт'],['correspondent_account','Корреспондентский счёт']]
const bankKeys=['bank_name','bic','settlement_account','correspondent_account']
function fieldSchema(key){
  if(key==='company_name')return z.string().trim().min(1,'Введите название').max(200)
  if(key==='timezone')return z.string().trim().min(1,'Укажите IANA timezone')
  if(key==='invoice_prefix')return z.string().regex(/^[A-Za-z0-9][A-Za-z0-9_-]{0,29}$/,'Буквы, цифры, дефис; до 30 символов')
  if(key==='bic')return z.string().regex(/^$|^\d{9}$/,'БИК: 9 цифр')
  if(['settlement_account','correspondent_account'].includes(key))return z.string().regex(/^$|^\d{20}$/,'Счёт: 20 цифр')
  return z.string().trim().max(key==='address'?4000:320,'Слишком длинное значение')
}
const schema=z.object({default_currency:z.string().min(1),...Object.fromEntries(fields.map(([key])=>[key,fieldSchema(key)]))})
export function CompanyPage(){
  const query=useQuery({queryKey:['company'],queryFn:({signal})=>getCompany(signal),retry:false});useSessionError(query.error)
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="md" sx={{py:4}}><PageHeading>Реквизиты компании</PageHeading><RequestState query={query} label="Загрузка настроек компании"/>{!query.isError&&query.data&&<CompanyForm key={query.data.id} record={query.data}/>}</Container>
}
function CompanyForm({record}){
  const cache=useQueryClient();const actor=useActor();const [success,setSuccess]=useState('')
  const currencies=useQuery({queryKey:['currencies'],queryFn:({signal})=>getCurrencies(signal),retry:false});useSessionError(currencies.error)
  const defaults=Object.fromEntries(fields.map(([key])=>[key,(bankKeys.includes(key)?record.bank_details?.[key]:record[key])||'']))
  const {register,control,handleSubmit,formState:{errors}}=useForm({defaultValues:{...defaults,default_currency:record.default_currency},resolver:zodResolver(schema)})
  const mutation=useMutation({mutationFn:values=>{
    const payload=Object.fromEntries(fields.filter(([key])=>!bankKeys.includes(key)).map(([key])=>[key,values[key]||null]))
    payload.default_currency=values.default_currency
    const bank=Object.fromEntries(bankKeys.map(key=>[key,values[key]||null]));payload.bank_details=bankKeys.some(k=>values[k])?bank:null
    return updateCompany(payload)
  },onSuccess:async()=>{if(cache.getQueryData(['session'])?.id!==actor.id)return;await Promise.all([cache.invalidateQueries({queryKey:['company']}),cache.invalidateQueries({queryKey:['invoices']}),cache.invalidateQueries({queryKey:['invoice']})]);setSuccess('Настройки компании сохранены.')}})
  useSessionError(mutation.error)
  return <Stack component="form" noValidate onSubmit={handleSubmit(values=>mutation.mutate(values))} spacing={2} sx={{my:3}}>
    <Alert severity="info">Часовой пояс задаётся именем IANA, например Europe/Moscow. До заполнения названия, часового пояса и префикса выставление счетов недоступно.</Alert>
    {success&&<Alert severity="success" role="status">{success}</Alert>}{mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}
    <RequestState query={currencies} label="Загрузка валют"/>
    <Controller name="default_currency" control={control} render={({field:{ref,...field}})=><TextField {...field} inputRef={ref} select label="Валюта компании" disabled={mutation.isPending}>
      {!currencies.data?.some(c=>c.code===field.value)&&<MenuItem value={field.value}>{field.value}</MenuItem>}{currencies.data?.map(c=><MenuItem key={c.code} value={c.code}>{c.code}</MenuItem>)}</TextField>}/>
    {fields.map(([key,label])=><TextField key={key} label={label} {...register(key)} disabled={mutation.isPending} error={!!errors[key]} helperText={errors[key]?.message}/>)}
    {mutation.isPending&&<Alert severity="info" role="status">Сохранение настроек…</Alert>}
    <Button type="submit" variant="contained" disabled={mutation.isPending}>Сохранить настройки компании</Button>
  </Stack>
}
