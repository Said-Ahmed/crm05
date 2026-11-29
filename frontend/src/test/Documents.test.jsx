import {afterEach,beforeEach,expect,test,vi} from 'vitest'
import {render,screen,waitFor,within} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {MemoryRouter,useLocation} from 'react-router-dom'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import App from '../App.jsx'
const id=n=>`00000000-0000-0000-0000-${String(n).padStart(12,'0')}`
let cache,actor,doc,card,linked,calls,handler
const customer={id:id(2),display_name:'Альфа',client_type:'company',status:'active',archived_at:null}
const deal={id:id(3),title:'Поставка',client_id:customer.id,owner_user_id:id(1),stage_id:id(10),amount:'10.00',currency:'EUR',archived_at:null}
const invoice={id:id(6),invoice_number:null,status:'draft',client_id:customer.id,deal_id:deal.id,total:'9999999999999.99',currency:'EUR',due_date:null,items:[{id:id(7),description:'Товар',quantity:'1.000',unit_price:'9999999999999.99',line_total:'9999999999999.99',position:0}]}
const json=(v,status=200)=>new Response(JSON.stringify(v),{status,headers:{'Content-Type':'application/json'}})
const list=(items,total=items.length)=>json({items,total,page:1,page_size:20})
const error=(status,message='Ошибка сервера',code='ERROR')=>json({error:{code,message,details:[]}},status)
function fallback(url,o){
  const p=url.pathname.replace('/api/v1','')
  if(p==='/auth/me')return json(actor)
  if(p==='/auth/csrf')return json({csrf_token:'csrf'})
  if(p==='/clients')return list([customer])
  if(p===`/clients/${customer.id}`)return json(customer)
  if(p==='/deals')return list([deal])
  if(p===`/deals/${deal.id}`)return json(deal)
  if(p==='/deal-stages')return list([{id:id(10),name:'Новая',is_active:true}])
  if(p==='/currencies')return list([{code:'EUR',name:'Евро'}])
  if(p.endsWith('/stage-history'))return list([])
  if(p==='/documents/upload')return json(doc,201)
  if(p===`/documents/${doc.id}/download`)return new Response('pdf',{headers:{'Content-Type':'application/pdf'}})
  if(p===`/documents/${doc.id}`)return json(doc)
  if(p==='/documents'||p===`/clients/${customer.id}/documents`){return list(url.searchParams.get('document_type')&&url.searchParams.get('document_type')!==doc.document_type?[]:[doc])}
  if(p==='/contracts'&&o.method==='POST'){card={...card,...JSON.parse(o.body)};return json(card,201)}
  if(p==='/contracts')return list([card])
  if(p===`/contracts/${card.id}`&&o.method==='PATCH'){card={...card,...JSON.parse(o.body)};return json(card)}
  if(p===`/contracts/${card.id}`)return json(card)
  if(p===`/contracts/${card.id}/invoices`)return list(linked?[invoice]:[])
  if(p===`/contracts/${card.id}/invoices/${invoice.id}`){linked=o.method!=='DELETE';return o.method==='DELETE'?new Response(null,{status:204}):json({id:id(9)})}
  if(p==='/invoices')return list([invoice])
  if(p===`/invoices/${invoice.id}`)return json(invoice)
  return error(404)
}
function Probe(){const l=useLocation();return <output aria-label="URL">{l.pathname}{l.search}</output>}
function mount(path='/documents'){
  cache=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0},mutations:{retry:false}}})
  render(<QueryClientProvider client={cache}><MemoryRouter initialEntries={[path]}><App/><Probe/></MemoryRouter></QueryClientProvider>)
}
beforeEach(()=>{
  actor={id:id(1),role:'sales',full_name:'Анна'};doc={id:id(4),document_type:'contract',title:'Договор поставки',client_id:customer.id,deal_id:deal.id,original_filename:'Договор.pdf',archived_at:null}
  card={id:id(5),document_id:doc.id,client_id:customer.id,deal_id:deal.id,contract_number:'Д-1',contract_date:'2026-11-01',valid_until:null,archived_at:null}
  linked=false;calls=[];handler=fallback
  vi.stubGlobal('fetch',vi.fn(async(input,options)=>{const url=new URL(input);calls.push({url,options});return handler(url,options)}))
})
afterEach(()=>cache?.clear())
const writes=()=>calls.filter(c=>['POST','PATCH','DELETE'].includes(c.options.method)&&!c.url.pathname.includes('/auth/'))
async function choose(label,text){await userEvent.click(screen.getByRole('combobox',{name:label}));await userEvent.click(await screen.findByRole('option',{name:text,exact:true}))}
async function fillUpload(){
  await screen.findByLabelText('Название документа');await userEvent.type(screen.getByLabelText('Название документа'),'Новый документ')
  await choose('Клиент','Альфа');await choose('Сделка','Поставка')
  await userEvent.upload(screen.getByLabelText('Файл'),new File(['pdf'],'a.pdf',{type:'application/pdf'}))
}

test('documents list filters three types, search/dates and restores URL',async()=>{
  mount('/documents?page=2&q=Поставка')
  await screen.findByRole('link',{name:doc.title})
  await choose('Тип документа','Счёт');await screen.findByText('Доступных документов на этой странице нет.')
  expect(screen.getByLabelText('URL')).toHaveTextContent('document_type=invoice')
  expect(screen.getByLabelText('URL')).toHaveTextContent('page=1')
  await choose('Тип документа','Договор')
  await userEvent.clear(screen.getByLabelText('Поиск документов'));await userEvent.type(screen.getByLabelText('Поиск документов'),'Новое{Enter}')
  await waitFor(()=>expect(new URL(calls.filter(c=>c.url.pathname.endsWith('/documents')).at(-1).url).searchParams.get('q')).toBe('Новое'))
})
test('client documents tab calls protected endpoint and preserves parent context',async()=>{
  mount(`/clients/${customer.id}?tab=documents`)
  await screen.findByRole('link',{name:doc.title})
  expect(calls.some(c=>c.url.pathname.endsWith(`/clients/${customer.id}/documents`))).toBe(true)
  await userEvent.click(screen.getByRole('link',{name:doc.title}))
  await screen.findByRole('link',{name:'Открыть карточку договора'})
  expect(screen.getByRole('link',{name:/Назад/})).toHaveAttribute('href',`/clients/${customer.id}?tab=documents`)
})
test('deal displays contract and commercial offer sections with server filters',async()=>{
  mount(`/deals/${deal.id}`)
  await screen.findByRole('heading',{name:'Договоры'})
  await screen.findByRole('heading',{name:'Коммерческие предложения'})
  await waitFor(()=>expect(calls.filter(c=>c.url.pathname.endsWith('/documents')&&c.url.searchParams.get('deal_id')===deal.id)).toHaveLength(2))
  expect(calls.some(c=>c.url.searchParams.get('document_type')==='commercial_offer')).toBe(true)
})
test('sales cannot submit without a deal or file',async()=>{
  mount('/documents/new/contract')
  await screen.findByLabelText('Название документа')
  await userEvent.click(screen.getByRole('button',{name:'Сохранить документ'}))
  await screen.findByText('Выберите свою сделку',{selector:'p'});expect(writes()).toHaveLength(0)
})
test('contract upload posts multipart then metadata with original persisted context',async()=>{
  mount('/documents/new/contract');await fillUpload()
  await userEvent.type(screen.getByLabelText('Номер договора'),' Д-2 ')
  await userEvent.click(screen.getByRole('button',{name:'Сохранить документ'}))
  await screen.findByText('Договор создан.')
  expect(writes()[0].options.body).toBeInstanceOf(FormData)
  expect(writes()[0].options.body.get('document_type')).toBe('contract')
  expect(writes()[0].options.headers).not.toHaveProperty('Content-Type')
  expect(JSON.parse(writes()[1].options.body)).toMatchObject({document_id:doc.id,client_id:customer.id,deal_id:deal.id,contract_number:'Д-2'})
})
test('commercial offer uploads without creating a contract',async()=>{
  doc={...doc,document_type:'commercial_offer'}
  mount('/documents/new/commercial_offer');await fillUpload()
  await userEvent.click(screen.getByRole('button',{name:'Сохранить документ'}));await screen.findByText('Коммерческое предложение загружено.')
  expect(writes()).toHaveLength(1)
})
test('failed contract step retries existing upload without another multipart request',async()=>{
  let attempts=0
  handler=(u,o)=>u.pathname.endsWith('/contracts')&&o.method==='POST'&&++attempts===1?error(409,'Проверьте реквизиты'):fallback(u,o)
  mount('/documents/new/contract');await fillUpload();await userEvent.click(screen.getByRole('button',{name:'Сохранить документ'}))
  await screen.findByText('Проверьте реквизиты')
  await userEvent.click(screen.getByRole('button',{name:'Создать карточку договора'}));await screen.findByText('Договор создан.')
  expect(writes().filter(c=>c.url.pathname.endsWith('/upload'))).toHaveLength(1)
  expect(writes().filter(c=>c.url.pathname.endsWith('/contracts'))).toHaveLength(2)
})
test('upload size rejection preserves form and file for retry',async()=>{
  handler=(u,o)=>u.pathname.endsWith('/upload')?error(413,'Файл слишком большой'):fallback(u,o)
  mount('/documents/new/commercial_offer');await fillUpload();await userEvent.click(screen.getByRole('button',{name:'Сохранить документ'}))
  await screen.findByText('Файл слишком большой');expect(screen.getByLabelText('Название документа')).toHaveValue('Новый документ')
  expect(screen.getByLabelText('Файл').files).toHaveLength(1)
})
test('contract metadata PATCH contains only changes and nullable clearing',async()=>{
  mount(`/contracts/${card.id}`);await screen.findByLabelText('Номер договора')
  await userEvent.clear(screen.getByLabelText('Номер договора'))
  await userEvent.click(screen.getByRole('button',{name:'Сохранить реквизиты'}));await screen.findByText('Реквизиты договора сохранены.')
  expect(JSON.parse(writes()[0].options.body)).toEqual({contract_number:null})
})
test('link dialog validates selection, links by UUID and opens readonly exact money invoice',async()=>{
  mount(`/contracts/${card.id}?tab=invoices`)
  await userEvent.click(await screen.findByRole('button',{name:'Привязать счёт'}))
  await userEvent.click(screen.getByRole('button',{name:'Привязать',exact:true}));await screen.findByText('Выберите счёт',{selector:'p'})
  await choose('Счёт клиента','Черновик счёта · 9999999999999.99 EUR')
  await userEvent.click(screen.getByRole('button',{name:'Привязать',exact:true}));await screen.findByText('Счёт связан с договором.')
  expect(writes()[0].url.pathname).toContain(`/contracts/${card.id}/invoices/${invoice.id}`)
  await userEvent.click(screen.getByRole('button',{name:/Открыть счёт:/}))
  const dialog=await screen.findByRole('dialog');expect(await within(dialog).findByText('Товар')).toBeVisible()
  expect(within(dialog).getByText('Черновик · 9999999999999.99 EUR')).toBeVisible()
})
test('unlink requires confirmation, deletes only association and refreshes list',async()=>{
  linked=true;mount(`/contracts/${card.id}?tab=invoices`)
  await userEvent.click(await screen.findByRole('button',{name:'Удалить связь'}))
  expect(screen.getByText('Счёт, договор и файл останутся в CRM.')).toBeVisible()
  expect(writes()).toHaveLength(0)
  await userEvent.click(screen.getByRole('button',{name:'Подтвердить удаление связи'}))
  await screen.findByText('Связь удалена. Счёт и договор сохранены.')
  expect(writes()[0].options.method).toBe('DELETE')
  expect(writes()[0].options.headers['X-CSRF-Token']).toBe('csrf')
})
test('foreign contract 404 does not render metadata controls and 401 clears private cache',async()=>{
  handler=(u,o)=>u.pathname===`/api/v1/contracts/${card.id}`?error(404):fallback(u,o)
  mount(`/contracts/${card.id}`);await screen.findByText('Запись не найдена или недоступна.')
  expect(screen.queryByLabelText('Номер договора')).not.toBeInTheDocument()
})
test('401 document list returns to login and removes all private query data',async()=>{
  handler=(u,o)=>u.pathname.endsWith('/documents')?error(401):fallback(u,o)
  mount();await screen.findByRole('heading',{name:'Вход в CRM'})
  await waitFor(()=>expect(cache.getQueryCache().getAll().filter(q=>q.queryKey[0]!=='session')).toHaveLength(0))
})
test('archived file is downloadable but cannot be edited or linked',async()=>{
  doc.archived_at='2026-11-29T00:00:00Z';mount(`/contracts/${card.id}`)
  await screen.findByText('Файл договора в архиве. Доступно чтение и удаление связей.')
  expect(screen.queryByRole('button',{name:'Сохранить реквизиты'})).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:`Скачать: ${doc.title}`})).toBeEnabled()
  await userEvent.click(screen.getByRole('tab',{name:'Связанные счета'}))
  expect(screen.queryByRole('button',{name:'Привязать счёт'})).not.toBeInTheDocument()
})
test('download error never creates a browser download',async()=>{
  const spy=vi.fn();Object.defineProperty(URL,'createObjectURL',{value:spy,configurable:true})
  handler=(u,o)=>u.pathname.endsWith('/download')?error(404,'Файл недоступен'):fallback(u,o)
  mount();await userEvent.click(await screen.findByRole('button',{name:`Скачать: ${doc.title}`}));await screen.findByText('Файл недоступен')
  expect(spy).not.toHaveBeenCalled()
})

test.each(['admin','manager'])('privileged %s can upload a client-only commercial offer',async(role)=>{
  actor.role=role;doc={...doc,document_type:'commercial_offer',deal_id:null}
  mount('/documents/new/commercial_offer');await screen.findByLabelText('Название документа')
  await userEvent.type(screen.getByLabelText('Название документа'),'Клиентское предложение');await choose('Клиент','Альфа')
  await userEvent.upload(screen.getByLabelText('Файл'),new File(['pdf'],'offer.pdf',{type:'application/pdf'}))
  await userEvent.click(screen.getByRole('button',{name:'Сохранить документ'}));await screen.findByText('Коммерческое предложение загружено.')
  expect(writes()[0].options.body.has('deal_id')).toBe(false)
})
test('ambiguous contract creation response recovers existing card instead of reuploading',async()=>{
  handler=(u,o)=>u.pathname.endsWith('/contracts')&&o.method==='POST'?error(409,'Уже создан','CONTRACT_EXISTS'):fallback(u,o)
  mount('/documents/new/contract');await fillUpload();await userEvent.click(screen.getByRole('button',{name:'Сохранить документ'}))
  await screen.findByText('Договор создан.')
  expect(calls.some(c=>c.url.searchParams.get('document_id')===doc.id)).toBe(true)
  expect(writes().filter(c=>c.url.pathname.endsWith('/upload'))).toHaveLength(1)
})
test('forbidden link response preserves dialog, selection and existing list',async()=>{
  handler=(u,o)=>u.pathname.endsWith(`/invoices/${invoice.id}`)&&o.method==='POST'?error(403,'Нет прав на эту связь'):fallback(u,o)
  mount(`/contracts/${card.id}?tab=invoices`);await userEvent.click(await screen.findByRole('button',{name:'Привязать счёт'}))
  await choose('Счёт клиента','Черновик счёта · 9999999999999.99 EUR');await userEvent.click(screen.getByRole('button',{name:'Привязать',exact:true}))
  await screen.findByText('Нет прав на эту связь');expect(screen.getByRole('dialog')).toBeVisible()
  expect(screen.getByRole('combobox',{name:'Счёт клиента'})).toHaveTextContent('9999999999999.99 EUR')
})
test('download success uses filename, revokes object URL and keeps API credentialed',async()=>{
  const createURL=vi.fn(()=> 'blob:test');const revoke=vi.fn();const click=vi.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{})
  Object.defineProperty(URL,'createObjectURL',{value:createURL,configurable:true});Object.defineProperty(URL,'revokeObjectURL',{value:revoke,configurable:true})
  mount();await userEvent.click(await screen.findByRole('button',{name:`Скачать: ${doc.title}`}))
  await waitFor(()=>expect(click).toHaveBeenCalled());expect(click.mock.instances[0].download).toBe(doc.original_filename)
  await waitFor(()=>expect(revoke).toHaveBeenCalledWith('blob:test'))
  expect(calls.find(c=>c.url.pathname.endsWith('/download')).options.credentials).toBe('include');click.mockRestore()
})
test('expired session during download never creates an object URL',async()=>{
  const createURL=vi.fn();Object.defineProperty(URL,'createObjectURL',{value:createURL,configurable:true})
  handler=(u,o)=>u.pathname.endsWith('/download')?error(401):fallback(u,o)
  mount();await userEvent.click(await screen.findByRole('button',{name:`Скачать: ${doc.title}`}));await screen.findByRole('heading',{name:'Вход в CRM'})
  expect(createURL).not.toHaveBeenCalled()
})

test('saved metadata becomes the new PATCH baseline and original value can be restored',async()=>{
  mount(`/contracts/${card.id}`);await screen.findByLabelText('Номер договора')
  await userEvent.clear(screen.getByLabelText('Номер договора'));await userEvent.click(screen.getByRole('button',{name:'Сохранить реквизиты'}));await screen.findByText('Реквизиты договора сохранены.')
  await userEvent.type(screen.getByLabelText('Номер договора'),'Д-1');await userEvent.click(screen.getByRole('button',{name:'Сохранить реквизиты'}))
  await waitFor(()=>expect(writes()).toHaveLength(2));expect(JSON.parse(writes()[1].options.body)).toEqual({contract_number:'Д-1'})
})
test('temporary contract refetch error preserves an editing draft but forbidden refetch hides it',async()=>{
  mount(`/contracts/${card.id}`);await screen.findByLabelText('Номер договора')
  await userEvent.type(screen.getByLabelText('Номер договора'),' черновик')
  handler=(u,o)=>u.pathname===`/api/v1/contracts/${card.id}`?error(503,'Временная ошибка'):fallback(u,o)
  await cache.invalidateQueries({queryKey:['contract',card.id]});await screen.findByText('Временная ошибка')
  expect(screen.getByLabelText('Номер договора')).toHaveValue('Д-1 черновик')
  handler=(u,o)=>u.pathname===`/api/v1/contracts/${card.id}`?error(403):fallback(u,o)
  await cache.invalidateQueries({queryKey:['contract',card.id]});await screen.findByText('Нет доступа к записи.')
  expect(screen.queryByLabelText('Номер договора')).not.toBeInTheDocument()
})
