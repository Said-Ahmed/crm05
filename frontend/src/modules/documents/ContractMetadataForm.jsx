import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation,useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Alert,Button,Stack,TextField,Typography } from '@mui/material'
import { createContract,updateContract } from '../../services/documents.js'
import { useActor } from '../deals/shared.js'
import { useSessionError } from '../auth/useSessionError.js'
import { contractSchema,contractValues,contractPayload,refreshDocuments } from './shared.js'
export function ContractMetadataForm({record,document,clientId,onSaved}){
  const [initial,setInitial]=useState(()=>contractValues(record));const client=useQueryClient();const actor=useActor();const navigate=useNavigate()
  const {register,handleSubmit,reset,formState:{errors}}=useForm({defaultValues:initial,resolver:zodResolver(contractSchema)})
  const mutation=useMutation({mutationFn:(values)=>{
    const payload=contractPayload(values)
    if(record)return updateContract(record.id,Object.fromEntries(Object.entries(payload).filter(([key])=>values[key]!==initial[key])))
    return createContract({...payload,document_id:document.id,client_id:clientId,deal_id:document.deal_id})
  },onSuccess:async(saved)=>{if(client.getQueryData(['session'])?.id!==actor.id)return;const next=contractValues(saved);setInitial(next);reset(next);if(await refreshDocuments(client,actor.id)){if(onSaved)onSaved();else navigate(`/contracts/${saved.id}`,{replace:true,state:{success:'Карточка договора создана.'}})}}})
  useSessionError(mutation.error)
  return <Stack component="form" noValidate onSubmit={handleSubmit(v=>mutation.mutate(v))} spacing={2} sx={{my:2}}>
    <Typography variant="h6" component="h2">{record?'Реквизиты договора':'Создать карточку договора'}</Typography>
    {mutation.error&&<Alert severity="error">{mutation.error.message}</Alert>}{mutation.isPending&&<Typography role="status">Сохранение договора…</Typography>}
    {[['contract_number','Номер договора','text'],['contract_date','Дата договора','date'],['valid_until','Действует до','date']].map(([name,label,type])=><TextField key={name} label={label} type={type} {...register(name)} disabled={mutation.isPending} slotProps={type==='date'?{inputLabel:{shrink:true}}:undefined} error={!!errors[name]} helperText={errors[name]?.message}/>)}
    <Button type="submit" variant="contained" disabled={mutation.isPending}>{record?'Сохранить реквизиты':'Создать карточку договора'}</Button>
  </Stack>
}
