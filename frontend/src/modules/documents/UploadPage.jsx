import { useState } from 'react'
import { Link as RouterLink, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm, useWatch } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Alert, Button, Container, Stack, TextField } from '@mui/material'
import { PageHeading } from '../../components/PageHeading.jsx'
import { clientOptions, listDeals } from '../../services/deals.js'
import { createContract, uploadDocument, listContracts } from '../../services/documents.js'
import { Lookup } from '../deals/Lookup.jsx'
import { useActor, privileged } from '../deals/shared.js'
import { useSessionError } from '../auth/useSessionError.js'
import { contractSchema, contractPayload, documentReturnUrl, refreshDocuments } from './shared.js'

export function UploadPage() {
  const { type } = useParams(); const location = useLocation()
  return <UploadForm key={`${type}:${location.search}`} />
}
function UploadForm() {
  const { type } = useParams(); const [search] = useSearchParams(); const location=useLocation(); const navigate=useNavigate()
  const client=useQueryClient(); const actor=useActor(); const [uploaded,setUploaded]=useState(null)
  const validType=['contract','commercial_offer'].includes(type)
  const schema=z.object({ title:z.string().trim().min(1,'Введите название').max(250,'Не более 250 символов'), client_id:z.string().min(1,'Выберите клиента'),
    deal_id:z.string(), file:z.any().refine((v)=>uploaded || v instanceof File,'Выберите файл'), ...contractSchema.shape })
    .refine((v)=>privileged(actor) || v.deal_id, { path:['deal_id'],message:'Выберите свою сделку' })
    .refine((v)=>type!=='contract' || !v.contract_date || !v.valid_until || v.valid_until>=v.contract_date,{ path:['valid_until'],message:'Окончание раньше даты договора' })
  const { register,control,handleSubmit,setValue,formState:{ errors } }=useForm({ resolver:zodResolver(schema), defaultValues:{ title:'',client_id:search.get('client_id')||'',deal_id:search.get('deal_id')||'',file:null,contract_number:'',contract_date:'',valid_until:'' } })
  const clientId=useWatch({control,name:'client_id'})
  const back=documentReturnUrl(location.state)
  const mutation=useMutation({ mutationFn:async(values)=>{
    let doc=uploaded
    if (!doc) {
      const body=new FormData();body.set('document_type',type);body.set('title',values.title);body.set('client_id',values.client_id)
      if(values.deal_id)body.set('deal_id',values.deal_id)
      body.set('file',values.file)
      doc=await uploadDocument(body)
      if(client.getQueryData(['session'])?.id!==actor.id)return null
      setUploaded(doc)
    }
    if(type==='contract'){
      let record
      try { record=await createContract({document_id:doc.id,client_id:doc.client_id||values.client_id,deal_id:doc.deal_id,...contractPayload({contract_number:values.contract_number,contract_date:values.contract_date,valid_until:values.valid_until})}) }
      catch(error) {
        if(error.code!=='CONTRACT_EXISTS')throw error
        record=(await listContracts({document_id:doc.id})).items[0]
        if(!record)throw error
      }
      return {path:`/contracts/${record.id}`}
    }
    return {path:`/documents/${doc.id}`}
  },onSuccess:async(result)=>{ if(result && await refreshDocuments(client,actor.id))navigate(result.path,{replace:true,state:{documentReturnUrl:back,success:type==='contract'?'Договор создан.':'Коммерческое предложение загружено.'}}) } })
  useSessionError(mutation.error)
  if(!validType)return <Container component="main" id="main-content" sx={{py:4}}><PageHeading>Тип документа не найден</PageHeading><Button component={RouterLink} to="/documents">К документам</Button></Container>
  const locked=mutation.isPending||!!uploaded
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="md" sx={{py:4}}>
    <Button component={RouterLink} to={back} disabled={mutation.isPending}>← Назад</Button><PageHeading sx={{my:2}}>{type==='contract'?'Загрузка договора':'Загрузка коммерческого предложения'}</PageHeading>
    <Stack component="form" noValidate onSubmit={handleSubmit((v)=>mutation.mutate(v))} spacing={2}>
      {mutation.error && <Alert severity="error">{mutation.error.message}</Alert>}
      {uploaded && <Alert severity="info">Файл уже загружен. Повторите создание карточки договора; файл повторно загружаться не будет. <Button component={RouterLink} to={`/documents/${uploaded.id}`}>Открыть загруженный файл</Button></Alert>}
      {mutation.isPending && <Alert severity="info" role="status">Сохранение документа…</Alert>}
      <TextField label="Название документа" {...register('title')} disabled={locked} error={!!errors.title} helperText={errors.title?.message}/>
      <Lookup control={control} name="client_id" label="Клиент" load={clientOptions} disabled={locked} onChange={()=>setValue('deal_id','')}/>
      <Lookup key={clientId} control={control} name="deal_id" label="Сделка" scope={`documents-${clientId}`} disabled={locked||!clientId}
        load={(params,signal)=>listDeals({...params,client_id:clientId},signal)} emptyLabel={privileged(actor)?'Без сделки':'Выберите свою сделку'}/>
      <TextField type="file" label="Файл" slotProps={{inputLabel:{shrink:true},htmlInput:{accept:'.pdf,.docx,.xlsx'}}} disabled={locked}
        onChange={(e)=>setValue('file',e.target.files[0],{shouldValidate:true})} error={!!errors.file} helperText={errors.file?.message||'PDF, DOCX или XLSX. Формат и размер проверяются сервером.'}/>
      {type==='contract' && [['contract_number','Номер договора','text'],['contract_date','Дата договора','date'],['valid_until','Действует до','date']].map(([name,label,inputType])=><TextField key={name} label={label} type={inputType} {...register(name)} disabled={mutation.isPending} slotProps={inputType==='date'?{inputLabel:{shrink:true}}:undefined} error={!!errors[name]} helperText={errors[name]?.message}/>)}
      <Stack direction="row" spacing={1}><Button type="submit" variant="contained" disabled={mutation.isPending}>{uploaded?'Создать карточку договора':'Сохранить документ'}</Button><Button component={RouterLink} to={back} disabled={mutation.isPending}>Отмена</Button></Stack>
    </Stack>
  </Container>
}
