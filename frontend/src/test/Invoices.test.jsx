import {afterEach,beforeEach,expect,test,vi} from 'vitest'
import {render,screen,waitFor} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {MemoryRouter,useLocation} from 'react-router-dom'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import App from '../App.jsx'
const id=n=>`00000000-0000-0000-0000-${String(n).padStart(12,'0')}`
let actor,row,calls,handler,cache,hasLink
const customer={id:id(2),display_name:'Альфа',client_type:'company',status:'active',archived_at:null}
const deal={id:id(3),title:'Поставка',client_id:customer.id,currency:'EUR',owner_user_id:id(1),archived_at:null}
const card={id:id(6),client_id:customer.id,deal_id:deal.id,contract_number:'Д-1',contract_date:'2026-11-01',archived_at:null}
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}})
const list=(items,total=items.length)=>json({items,total,page:1,page_size:20})
const error=(status,message='Ошибка сервера')=>json({error:{code:'ERROR',message,details:[]}},status)
function fallback(url,o){
  const p=url.pathname.replace('/api/v1','')
  if(p==='/auth/me')return json(actor)
  if(p==='/auth/csrf')return json({csrf_token:'csrf'})
  if(p==='/currencies')return list([{code:'RUB',name:'Рубль'},{code:'EUR',name:'Евро'}])
  if(p==='/deals/options')return json({default_currency:'RUB'})
  if(p==='/clients')return list([customer])
  if(p===`/clients/${customer.id}`)return json(customer)
  if(p==='/deals')return list([deal])
  if(p===`/deals/${deal.id}`)return json(deal)
  if(p==='/settings/company'&&o.method==='PATCH')return json({id:1,default_currency:'RUB',...JSON.parse(o.body)})
  if(p==='/settings/company')return actor.role==='admin'?json({id:1,company_name:'ООО Продавец',timezone:'Europe/Moscow',invoice_prefix:'INV',default_currency:'RUB',bank_details:null}):error(403)
  if(p==='/invoices/preview')return json({total:'0.02',items:[]})
  if(p==='/invoices'&&o.method==='POST'){row={...row,...JSON.parse(o.body)};return json(row,201)}
  if(p===`/invoices/from-deal/${deal.id}`){row={...row,...JSON.parse(o.body),client_id:customer.id,deal_id:deal.id};row.items=row.items.map((item,i)=>({...item,id:id(30+i),line_total:'0.01',position:i}));return json(row,201)}
  if(p==='/invoices'||p===`/clients/${customer.id}/invoices`)return list([row])
  if(p===`/invoices/${row.id}`&&o.method==='PATCH'){row={...row,...JSON.parse(o.body)};return json(row)}
  if(p===`/invoices/${row.id}`)return json(row)
  if(p===`/invoices/${row.id}/history`)return list([{id:id(8),action:'invoice.created',changed_at:'2026-11-29T00:00:00Z',actor_name:'Анна'}])
  if(p===`/invoices/${row.id}/contracts`)return list(hasLink?[card]:[])
  if(p==='/contracts')return list([card])
  if(p===`/contracts/${card.id}/invoices/${row.id}`){hasLink=o.method!=='DELETE';return o.method==='DELETE'?new Response(null,{status:204}):json({id:id(9)})}
  if(p===`/invoices/${row.id}/issue`){row={...row,status:'issued',invoice_number:'INV-2026-000001',issue_date:'2026-11-29',billing_snapshot:{display_name:'Альфа'},company_snapshot:{company_name:'Продавец'}};return json(row)}
  if(p===`/invoices/${row.id}/mark-paid`){row={...row,status:'paid',paid_at:'2026-11-29T12:00:00Z'};return json(row)}
  if(p===`/invoices/${row.id}/cancel`){row={...row,status:'cancelled',cancel_reason:JSON.parse(o.body).reason};return json(row)}
  if(p===`/invoices/${row.id}/pdf`)return new Response('pdf',{headers:{'Content-Type':'application/pdf'}})
  return error(404)
}
function Probe(){const l=useLocation();return <output aria-label="URL">{l.pathname}{l.search}</output>}
function mount(path='/invoices'){
  cache=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0},mutations:{retry:false}}})
  render(<QueryClientProvider client={cache}><MemoryRouter initialEntries={[path]}><App/><Probe/></MemoryRouter></QueryClientProvider>)
}
beforeEach(()=>{
  actor={id:id(1),role:'manager',full_name:'Анна'};hasLink=false;calls=[]
  row={id:id(4),status:'draft',invoice_number:null,client_id:customer.id,deal_id:deal.id,currency:'EUR',total:'9999999999999.99',notes:'',due_date:null,business_timezone:'Europe/Moscow',overdue:false,items:[{id:id(5),description:'Точный товар',quantity:'1.000',unit_price:'9999999999999.99',line_total:'9999999999999.99',position:0}]}
  handler=fallback;vi.stubGlobal('fetch',vi.fn(async(input,options)=>{const url=new URL(input);calls.push({url,options});return handler(url,options)}))
})
afterEach(()=>cache?.clear())
const writes=()=>calls.filter(c=>['POST','PATCH','DELETE'].includes(c.options.method)&&!c.url.pathname.includes('/auth/'))
async function choose(label,text){await userEvent.click(screen.getByRole('combobox',{name:label}));await userEvent.click(await screen.findByRole('option',{name:text,exact:true}))}
test('list exact amounts, server filters and page reset',async()=>{
  mount('/invoices?page=2');await screen.findByText('9999999999999.99 EUR');await choose('Статус счёта','Просрочен');await choose('Валюта счёта','EUR')
  await waitFor(()=>expect(calls.some(c=>c.url.searchParams.get('status')==='overdue'&&c.url.searchParams.get('currency')==='EUR'&&c.url.searchParams.get('page')==='1')).toBe(true))
})
test('client invoice tab uses protected endpoint',async()=>{
  mount(`/clients/${customer.id}?tab=invoices`);await screen.findByText('9999999999999.99 EUR');expect(calls.some(c=>c.url.pathname.endsWith(`/clients/${customer.id}/invoices`))).toBe(true)
})
test('create from deal uses persisted context and server preview',async()=>{
  mount(`/invoices/new?deal_id=${deal.id}`);await userEvent.click(await screen.findByRole('button',{name:'Добавить позицию'}))
  await userEvent.type(screen.getByLabelText('Описание позиции 1'),'Строка');await userEvent.clear(screen.getByLabelText('Количество 1'));await userEvent.type(screen.getByLabelText('Количество 1'),'0.500')
  await userEvent.clear(screen.getByLabelText('Цена 1'));await userEvent.type(screen.getByLabelText('Цена 1'),'0.01')
  await userEvent.click(screen.getByRole('button',{name:'Рассчитать на сервере'}));await screen.findByText(/Предварительный итог: 0.02 EUR/)
  await userEvent.click(screen.getByRole('button',{name:'Сохранить черновик'}));await screen.findByText('Черновик создан.')
  const saved=writes().find(c=>c.url.pathname.includes('/from-deal/'));const body=JSON.parse(saved.options.body)
  expect(body).not.toHaveProperty('client_id');expect(body).not.toHaveProperty('deal_id');expect(body).not.toHaveProperty('currency');expect(body.items[0]).toEqual({description:'Строка',quantity:'0.500',unit_price:'0.01'})
},15000)
test('edit sends only differences',async()=>{
  mount(`/invoices/${row.id}/edit`);await screen.findByLabelText('Примечание');await userEvent.type(screen.getByLabelText('Примечание'),' Новое ')
  await userEvent.click(screen.getByRole('button',{name:'Сохранить черновик'}));await screen.findByText('Черновик сохранён.');expect(JSON.parse(writes()[0].options.body)).toEqual({notes:'Новое'})
})
test('sales must choose own deal',async()=>{
  actor.role='sales';mount('/invoices/new');await userEvent.click(await screen.findByRole('button',{name:'Сохранить черновик'}));await screen.findByText('Выберите свою сделку',{selector:'p'});expect(writes()).toHaveLength(0)
})
test.each(['sales','manager','admin'])('financial controls for %s',async(role)=>{
  actor.role=role;row.status='issued';row.invoice_number='INV-2026-000001';mount(`/invoices/${row.id}`);await screen.findByRole('button',{name:'Скачать PDF'})
  if(role==='sales')expect(screen.queryByRole('button',{name:'Отметить оплаченным'})).not.toBeInTheDocument();else expect(screen.getByRole('button',{name:'Отметить оплаченным'})).toBeVisible()
  expect(screen.queryByRole('link',{name:'Редактировать черновик'})).not.toBeInTheDocument()
})
test('issue confirms before mutation and updates state',async()=>{
  mount(`/invoices/${row.id}`);await userEvent.click(await screen.findByRole('button',{name:'Выставить счёт'}));expect(writes()).toHaveLength(0)
  await userEvent.click(screen.getByRole('button',{name:'Подтвердить действие'}));await screen.findByText('Счёт выставлен.');expect(screen.getByRole('button',{name:'Скачать PDF'})).toBeVisible()
})
test('issue error retains confirmation',async()=>{
  handler=(u,o)=>u.pathname.endsWith('/issue')?error(409,'Заполните реквизиты компании'):fallback(u,o)
  mount(`/invoices/${row.id}`);await userEvent.click(await screen.findByRole('button',{name:'Выставить счёт'}));await userEvent.click(screen.getByRole('button',{name:'Подтвердить действие'}));await screen.findByText('Заполните реквизиты компании');expect(screen.getByRole('dialog')).toBeVisible()
})
test('mark paid removes cancel action',async()=>{
  row.status='issued';row.invoice_number='INV-2026-000001';mount(`/invoices/${row.id}`);await userEvent.click(await screen.findByRole('button',{name:'Отметить оплаченным'}));await userEvent.click(screen.getByRole('button',{name:'Подтвердить действие'}));await screen.findByText('Счёт отмечен оплаченным.');expect(screen.queryByRole('button',{name:'Отменить счёт'})).not.toBeInTheDocument()
})
test('cancel requires trimmed reason',async()=>{
  row.status='issued';row.invoice_number='INV-2026-000001';mount(`/invoices/${row.id}`);await userEvent.click(await screen.findByRole('button',{name:'Отменить счёт'}));await userEvent.click(screen.getByRole('button',{name:'Подтвердить действие'}));await screen.findByText('Укажите причину отмены');expect(writes()).toHaveLength(0)
  await userEvent.type(screen.getByLabelText('Причина отмены'),' Реквизиты неверны ');await userEvent.click(screen.getByRole('button',{name:'Подтвердить действие'}));await screen.findByText('Счёт отменён.');expect(JSON.parse(writes()[0].options.body)).toEqual({reason:'Реквизиты неверны'})
})
test('link and unlink only association',async()=>{
  mount(`/invoices/${row.id}`);await userEvent.click(await screen.findByRole('button',{name:'Привязать договор'}));await choose('Договор клиента','Д-1 от 2026-11-01');await userEvent.click(screen.getByRole('button',{name:'Привязать договор к счёту'}));await screen.findByText('Договор связан со счётом.')
  await userEvent.click(screen.getByRole('button',{name:'Удалить связь с договором'}));await userEvent.click(screen.getByRole('button',{name:'Подтвердить удаление связи'}));await screen.findByText('Связь удалена. Договор и счёт сохранены.');expect(writes().map(c=>c.options.method)).toEqual(['POST','DELETE'])
})
test('PDF preview uses private blob and revokes it',async()=>{
  const createURL=vi.fn(()=> 'blob:invoice');const revoke=vi.fn();Object.defineProperty(URL,'createObjectURL',{value:createURL,configurable:true});Object.defineProperty(URL,'revokeObjectURL',{value:revoke,configurable:true})
  row.status='issued';row.invoice_number='INV-2026-000001';mount(`/invoices/${row.id}`);await userEvent.click(await screen.findByRole('button',{name:'Просмотреть PDF'}));await screen.findByTitle('PDF счёта');expect(screen.getByTitle('PDF счёта')).toHaveAttribute('src','blob:invoice');expect(screen.getByRole('link',{name:'Скачать открытый PDF'})).toHaveAttribute('download','INV-2026-000001.pdf')
  await userEvent.click(screen.getByRole('button',{name:'Закрыть PDF'}));await waitFor(()=>expect(revoke).toHaveBeenCalledWith('blob:invoice'))
})
test('401 removes private query data',async()=>{
  handler=(u,o)=>u.pathname===`/api/v1/invoices/${row.id}`?error(401):fallback(u,o);mount(`/invoices/${row.id}`);await screen.findByRole('heading',{name:'Вход в CRM'});await waitFor(()=>expect(cache.getQueryCache().getAll().filter(q=>q.queryKey[0]!=='session')).toHaveLength(0))
})
test('admin edits structured bank configuration',async()=>{
  actor.role='admin';mount('/settings/company');await screen.findByLabelText('Название компании');await userEvent.type(screen.getByLabelText('БИК'),'044525225');await userEvent.click(screen.getByRole('button',{name:'Сохранить настройки компании'}));await screen.findByText('Настройки компании сохранены.');expect(JSON.parse(writes()[0].options.body).bank_details.bic).toBe('044525225')
})
test('manager cannot view company editor',async()=>{
  mount('/settings/company');await screen.findByText('Нет доступа к записи.');expect(screen.queryByLabelText('Название компании')).not.toBeInTheDocument()
})
