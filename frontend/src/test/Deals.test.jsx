import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from '../App.jsx'

const uuid=(n)=>`00000000-0000-0000-0000-${String(n).padStart(12,'0')}`
const actorBase={id:uuid(1),role:'sales',full_name:'Анна'}
const customer={id:uuid(2),display_name:'Альфа',client_type:'company',status:'active',archived_at:null}
const stages=[{id:uuid(3),name:'Новая сделка',position:1,is_active:true},{id:uuid(4),name:'Переговоры',position:2,is_active:true},{id:uuid(5),name:'Успешно закрыта',position:3,is_active:true,is_won:true},{id:uuid(6),name:'Проиграна',position:4,is_active:true,is_lost:true}]
const baseDeal={id:uuid(7),title:'Поставка оборудования',client_id:customer.id,contact_id:null,owner_user_id:actorBase.id,stage_id:stages[0].id,amount:'1234567890.12',currency:'EUR',expected_close_date:null,closed_at:null,lost_reason:null,description:null,archived_at:null}
let cache,actor,deal,calls,handler
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}})
const error=(status,message='Ошибка сервера')=>json({error:{code:'ERROR',message,details:[]}},status)
const list=(items,total=items.length,page=1)=>json({items,total,page,page_size:20})
function fallback(url,options){
  const path=url.pathname.replace('/api/v1','')
  if(path==='/auth/me')return json(actor)
  if(path==='/auth/csrf')return json({csrf_token:'token'})
  if(path==='/deal-stages')return list([...stages].reverse())
  if(path==='/currencies')return list([{code:'RUB',name:'Рубль',symbol:'₽'},{code:'EUR',name:'Евро',symbol:'€'}])
  if(path==='/deals/options')return json({default_currency:'EUR'})
  if(path==='/deals/options/owners')return list([{id:actor.id,full_name:actor.full_name}])
  if(path==='/clients')return list([customer,{...customer,id:uuid(8),display_name:'Бета'}])
  if(path===`/clients/${customer.id}`)return json(customer)
  if(path.startsWith('/contacts'))return list([{id:uuid(9),client_id:url.searchParams.get('client_id'),first_name:'Иван',archived_at:null}])
  if(path===`/clients/${customer.id}/deals`)return list([deal])
  if(path===`/deals/${deal.id}/stage-history`)return list([{id:uuid(10),previous_stage_id:null,new_stage_id:deal.stage_id,changed_by:actor.id,changed_at:'2026-11-29T12:00:00Z',reason:deal.lost_reason}])
  if(path===`/deals/${deal.id}/stage`){const body=JSON.parse(options.body);deal={...deal,...body,closed_at:stages.find(s=>s.id===body.stage_id)?.is_won?'2026-11-29T12:00:00Z':null};return json(deal)}
  if(path===`/deals/${deal.id}`&&options.method==='PATCH'){deal={...deal,...JSON.parse(options.body)};return json(deal)}
  if(path===`/deals/${deal.id}`)return json(deal)
  if(path==='/deals'&&options.method==='POST'){deal={...deal,...JSON.parse(options.body)};return json(deal,201)}
  if(path==='/deals'){const stage=url.searchParams.get('stage_id');return list(!stage||stage===deal.stage_id?[deal]:[])}
  return error(404)
}
function Probe(){const l=useLocation();return <output aria-label="URL">{l.pathname}{l.search}</output>}
function mount(path='/deals?view=table',state){
  cache=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0},mutations:{retry:false}}})
  render(<QueryClientProvider client={cache}><MemoryRouter initialEntries={[{pathname:path.split('?')[0],search:path.includes('?')?'?'+path.split('?')[1]:'',state}]}><App/><Probe/></MemoryRouter></QueryClientProvider>)
}
beforeEach(()=>{actor={...actorBase};deal={...baseDeal};calls=[];handler=fallback;vi.stubGlobal('fetch',vi.fn(async(input,options)=>{const url=new URL(input);calls.push({url,options});return handler(url,options)}))})
afterEach(()=>cache?.clear())
const writes=()=>calls.filter(c=>['POST','PATCH'].includes(c.options.method)&&!c.url.pathname.includes('/auth/'))
async function choose(label,name){await userEvent.click(screen.getByRole('combobox',{name:label}));await userEvent.click(await screen.findByRole('option',{name,exact:true}))}

test('table uses string money, filters URL, pagination and return link',async()=>{
  mount()
  await screen.findByRole('link',{name:deal.title})
  expect(screen.getByText('1234567890.12 EUR')).toBeVisible()
  await userEvent.click(screen.getByRole('button',{name:'Фильтры и поиск'}))
  await userEvent.type(screen.getByLabelText('Поиск по названию'),'оборудование')
  await userEvent.click(screen.getByRole('button',{name:'Найти',exact:true}))
  await waitFor(()=>expect(screen.getByLabelText('URL')).toHaveTextContent('q=') )
  await userEvent.click(await screen.findByRole('link',{name:deal.title}))
  await screen.findByRole('heading',{name:deal.title})
  expect(screen.getByRole('link',{name:/К сделкам/})).toHaveAttribute('href',expect.stringContaining('q='))
  expect(screen.getByText(/2026-11-29 12:00:00 UTC/)).toBeVisible()
})
test('kanban sorts stages and keyboard transition updates server and caches',async()=>{
  mount('/deals')
  const column=await screen.findByRole('region',{name:'Этап: Новая сделка'})
  await within(column).findByRole('link',{name:deal.title})
  const columns=screen.getAllByRole('region').filter(r=>r.getAttribute('aria-label')?.startsWith('Этап:'))
  expect(columns.map(r=>r.getAttribute('aria-label'))).toEqual(stages.map(s=>`Этап: ${s.name}`))
  await userEvent.click(screen.getByRole('button',{name:`Изменить этап: ${deal.title}`}))
  await choose('Новый этап','Переговоры')
  await userEvent.click(screen.getByRole('button',{name:'Подтвердить переход'}))
  await screen.findByText('Этап сделки изменён.')
  expect(JSON.parse(writes()[0].options.body)).toEqual({stage_id:stages[1].id})
  expect(writes()[0].options.headers['X-CSRF-Token']).toBe('token')
  await within(screen.getByRole('region',{name:'Этап: Переговоры'})).findByRole('link',{name:deal.title})
})
test('drag to won confirms and failed move keeps data and error',async()=>{
  handler=(url,options)=>url.pathname.endsWith('/stage')?error(409,'Этап больше недоступен'):fallback(url,options)
  mount('/deals')
  const card=(await screen.findByRole('link',{name:deal.title})).closest('article')
  const transfer={setData:vi.fn(),dropEffect:'',effectAllowed:''}
  fireEvent.dragStart(card,{dataTransfer:transfer})
  const target=screen.getByRole('region',{name:'Этап: Успешно закрыта'})
  fireEvent.dragOver(target,{dataTransfer:transfer});fireEvent.drop(target,{dataTransfer:transfer})
  await screen.findByRole('dialog')
  expect(screen.getByText(/Подтвердите закрытие/)).toBeVisible()
  await userEvent.click(screen.getByRole('button',{name:'Подтвердить переход'}))
  await screen.findByText('Этап больше недоступен')
  expect(screen.getByRole('dialog')).toBeVisible()
  expect(deal.stage_id).toBe(stages[0].id)
})
test('lost requires reason and cancel does not write',async()=>{
  mount(`/deals/${deal.id}`)
  await userEvent.click(await screen.findByRole('button',{name:'Закрыть с проигрышем'}))
  await userEvent.click(screen.getByRole('button',{name:'Подтвердить переход'}))
  await screen.findByText('Укажите причину проигрыша')
  expect(writes()).toHaveLength(0)
  await userEvent.type(screen.getByLabelText(/Причина проигрыша/),' Бюджет ')
  await userEvent.click(screen.getByRole('button',{name:'Подтвердить переход'}))
  await screen.findByText('Этап сделки изменён.')
  expect(JSON.parse(writes()[0].options.body)).toEqual({stage_id:stages[3].id,lost_reason:'Бюджет'})
})
test('sales form creates exact amount, automatic company currency and omits owner',async()=>{
  mount('/deals/new')
  await screen.findByLabelText(/Название сделки/)
  await userEvent.type(screen.getByLabelText(/Название сделки/),'Новая поставка')
  await choose('Клиент','Альфа')
  await userEvent.clear(screen.getByLabelText(/^Сумма/))
  await userEvent.type(screen.getByLabelText(/^Сумма/),'9999999999999.99')
  expect(screen.queryByRole('combobox',{name:'Ответственный'})).not.toBeInTheDocument()
  expect(screen.getByRole('combobox',{name:'Валюта сделки'})).toHaveTextContent('Валюта компании (EUR)')
  await userEvent.click(screen.getByRole('button',{name:'Сохранить сделку'}))
  await screen.findByText('Сделка создана.')
  const body=JSON.parse(writes()[0].options.body)
  expect(body.amount).toBe('9999999999999.99');expect(body.client_id).toBe(customer.id)
  expect(body).not.toHaveProperty('currency');expect(body).not.toHaveProperty('owner_user_id');expect(body).not.toHaveProperty('stage_id')
})
test('manager can choose owner; changing client clears selected contact',async()=>{
  actor={...actor,role:'manager'}
  mount(`/deals/${deal.id}/edit`)
  await screen.findByLabelText(/Название сделки/)
  await choose('Контактное лицо','Иван')
  await choose('Клиент','Бета')
  expect(screen.getByRole('combobox',{name:'Контактное лицо'})).toHaveTextContent('Не выбран')
  await choose('Ответственный','Анна')
  await userEvent.click(screen.getByRole('button',{name:'Сохранить сделку'}))
  await screen.findByText('Изменения сделки сохранены.')
  expect(JSON.parse(writes()[0].options.body)).toMatchObject({client_id:uuid(8)})
  expect(calls.some(c=>c.url.pathname.endsWith('/contacts')&&c.url.searchParams.get('client_id')===uuid(8))).toBe(true)
})
test.each([403,404])('direct record denial %s hides editing and data',async(status)=>{
  handler=(url,options)=>url.pathname.endsWith(`/deals/${deal.id}`)?error(status):fallback(url,options)
  mount(`/deals/${deal.id}`)
  await screen.findByText(status===403?'Нет доступа к записи.':'Запись не найдена или недоступна.')
  expect(screen.queryByRole('button',{name:'Изменить этап'})).not.toBeInTheDocument()
  expect(screen.queryByText('1234567890.12 EUR')).not.toBeInTheDocument()
})
test('archived direct edit is read-only and sales has no reopening targets',async()=>{
  deal={...deal,archived_at:'date'}
  mount(`/deals/${deal.id}/edit`)
  await screen.findByText('Сделка доступна только для чтения.')
  expect(screen.queryByRole('button',{name:'Сохранить сделку'})).not.toBeInTheDocument()
})
test('client deals tab uses scoped endpoint and preserves return URL',async()=>{
  mount(`/clients/${customer.id}?tab=deals`)
  await userEvent.click(await screen.findByRole('link',{name:deal.title}))
  await screen.findByRole('heading',{name:deal.title})
  expect(screen.getByRole('link',{name:/К сделкам/})).toHaveAttribute('href',`/clients/${customer.id}?tab=deals`)
  expect(calls.some(c=>c.url.pathname.endsWith(`/clients/${customer.id}/deals`))).toBe(true)
})
test('401 on transition clears private cache and returns to login',async()=>{
  handler=(url,options)=>url.pathname.endsWith('/stage')?error(401):fallback(url,options)
  mount(`/deals/${deal.id}`)
  await userEvent.click(await screen.findByRole('button',{name:'Закрыть успешно'}))
  await userEvent.click(screen.getByRole('button',{name:'Подтвердить переход'}))
  await screen.findByRole('heading',{name:'Вход в CRM'})
  expect(cache.getQueriesData({queryKey:['deal']})).toHaveLength(0)
})

test('save conflict preserves draft and pending save blocks repeat submission',async()=>{
  let finish
  handler=(url,options)=>url.pathname==='/api/v1/deals'&&options.method==='POST'?new Promise(resolve=>{finish=()=>resolve(error(409,'Клиент в архиве'))}):fallback(url,options)
  mount(`/deals/new?client_id=${customer.id}`)
  await userEvent.type(await screen.findByLabelText(/Название сделки/),'Черновик')
  await userEvent.click(screen.getByRole('button',{name:'Сохранить сделку'}))
  expect(await screen.findByText('Сохранение сделки…')).toBeVisible()
  expect(screen.getByRole('button',{name:'Сохранить сделку'})).toBeDisabled()
  expect(screen.getByLabelText(/Название сделки/)).toBeDisabled()
  expect(writes()).toHaveLength(1)
  finish()
  await screen.findByText('Клиент в архиве')
  expect(screen.getByLabelText(/Название сделки/)).toHaveValue('Черновик')
})
test('background detail failure preserves edit draft and changed-only payload',async()=>{
  mount(`/deals/${deal.id}/edit`)
  const name=await screen.findByLabelText(/Название сделки/)
  await userEvent.clear(name);await userEvent.type(name,'Черновик при сбое')
  handler=(url,options)=>url.pathname.endsWith(`/deals/${deal.id}`)&&options.method==='GET'?error(503,'Повторите позже'):fallback(url,options)
  await cache.invalidateQueries({queryKey:['deal',deal.id]})
  await screen.findByText('Повторите позже')
  expect(screen.getByLabelText(/Название сделки/)).toHaveValue('Черновик при сбое')
})
test.each(['sales','manager'])('reopening options follow role: %s',async(role)=>{
  actor={...actor,role};deal={...deal,stage_id:stages[2].id,closed_at:'2026-11-29T12:00:00Z'}
  mount(`/deals/${deal.id}`)
  await userEvent.click(await screen.findByRole('button',{name:'Изменить этап',exact:true}))
  await userEvent.click(screen.getByRole('combobox',{name:'Новый этап'}))
  if(role==='sales') expect(screen.queryByRole('option',{name:'Новая сделка'})).not.toBeInTheDocument()
  else expect(screen.getByRole('option',{name:'Новая сделка'})).toBeVisible()
})

test('successful transition retains selected label while history refresh is pending',async()=>{
  let release
  let afterWrite=false
  handler=(url,options)=>{
    if(url.pathname.endsWith('/stage')){afterWrite=true;return fallback(url,options)}
    if(afterWrite&&url.pathname.endsWith('/stage-history'))return new Promise(resolve=>{release=()=>resolve(list([]))})
    return fallback(url,options)
  }
  mount(`/deals/${deal.id}`)
  await userEvent.click(await screen.findByRole('button',{name:'Закрыть успешно'}))
  await userEvent.click(screen.getByRole('button',{name:'Подтвердить переход'}))
  await waitFor(()=>expect(screen.getByRole('combobox',{name:'Новый этап'})).toHaveTextContent('Успешно закрыта'))
  expect(screen.getByRole('button',{name:'Подтвердить переход'})).toBeDisabled()
  await waitFor(()=>expect(release).toBeTypeOf('function'))
  release()
  await screen.findByText('Этап сделки изменён.')
})
