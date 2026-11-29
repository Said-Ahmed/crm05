import {z} from 'zod'
import {amountSchema} from '../deals/forms.js'
export const statuses={draft:'Черновик',issued:'Выставлен',paid:'Оплачен',cancelled:'Отменён',overdue:'Просрочен'}
export const invoiceTitle=row=>row.invoice_number?`Счёт ${row.invoice_number}`:'Черновик счёта'
export const itemSchema=z.object({description:z.string().trim().min(1,'Введите описание').max(500,'Не более 500 символов'),
  quantity:z.string().regex(/^\d{1,12}(?:\.\d{1,3})?$/,'Количество: до 12 цифр и 3 знаков после точки').refine(v=>/[1-9]/.test(v),'Количество должно быть больше нуля'),unit_price:amountSchema})
export const draftSchema=z.object({client_id:z.string().min(1,'Выберите клиента'),deal_id:z.string(),currency:z.string(),
  due_date:z.string(),notes:z.string().max(10000,'Не более 10000 символов'),items:z.array(itemSchema).max(200,'Не более 200 позиций')})
export const draftValues=(row,client='',deal='')=>({client_id:row?.client_id||client,deal_id:row?.deal_id||deal,currency:row?.currency||'',due_date:row?.due_date||'',notes:row?.notes||'',
  items:row?.items?.map(({description,quantity,unit_price})=>({description,quantity,unit_price}))||[]})
export function payload(values,initial){
  const data={...values,deal_id:values.deal_id||null,due_date:values.due_date||null,notes:values.notes.trim()||null}
  if(!data.currency)delete data.currency
  if(!initial)return data
  const before=payload(initial)
  return Object.fromEntries(Object.entries(data).filter(([k,v])=>JSON.stringify(v)!==JSON.stringify(before[k])))
}
export async function refreshInvoices(client,actorId){
  await client.cancelQueries({predicate:q=>['invoices','invoice','invoice-contracts','contract-invoices','invoice-options','documents','invoice-history'].includes(q.queryKey[0])})
  if(client.getQueryData(['session'])?.id!==actorId)return false
  await Promise.all(['invoices','invoice','invoice-contracts','contract-invoices','invoice-options','documents','invoice-history','contracts'].map(k=>client.invalidateQueries({queryKey:[k]})))
  return client.getQueryData(['session'])?.id===actorId
}
export const businessTime=(value,zone)=>!value?'—':zone?new Intl.DateTimeFormat('ru-RU',{dateStyle:'medium',timeStyle:'short',timeZone:zone}).format(new Date(value))+` (${zone})`:value
