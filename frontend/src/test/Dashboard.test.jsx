import {afterEach,beforeEach,expect,test,vi} from 'vitest'
import {render,screen,waitFor,within} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {MemoryRouter,useLocation,useNavigate} from 'react-router-dom'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import App from '../App.jsx'
import {barWidth,cents} from '../modules/dashboard/moneyGeometry.js'
import {getDashboard} from '../services/dashboard.js'
let actor,calls,handler,cache
const json=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}})
const error=(status,message='Ошибка аналитики',code='ERROR')=>json({error:{code,message}},status)
const stat=(amount='0.00',currency='RUB',count=0)=>({count,by_currency:count?[{amount,currency,count}]:[]})
const metrics={active:stat('9999999999999.99','RUB',2),won:stat('0.02','EUR',1),lost:stat()}
const invoices={issued:stat('100.01','RUB',1),paid:stat('0.03','EUR',1),overdue:stat('100.01','RUB',1)}
const filters={timezone:'Europe/Moscow',business_date:'2026-11-29',scope:'team'}
function fallback(url){
  const p=url.pathname.replace('/api/v1','')
  if(p==='/auth/me')return json(actor)
  if(p==='/currencies')return json({items:[{code:'RUB'},{code:'EUR'},{code:'USD'}],total:3})
  if(p==='/dashboard/summary')return json({filters,clients:{total:3,new:2},deals:metrics,invoices})
  if(p==='/dashboard/deals-by-stage')return json({filters,items:[{stage_id:'stage-1',stage_name:'Переговоры',...stat('9999999999999.99','RUB',2)},{stage_id:'stage-2',stage_name:'Выиграна',...stat('0.02','EUR',1)}]})
  if(p==='/dashboard/revenue')return json({filters,items:[{month:'2026-02-01',currency:'EUR',won:{count:1,amount:'0.02'},issued:{count:0,amount:'0.00'},paid:{count:1,amount:'0.03'}}]})
  if(p==='/dashboard/sales-by-users')return json({filters,items:[{user_id:'user-1',full_name:'Анна Продажи',...metrics}]})
  return error(404)
}
function Probe(){const l=useLocation();const nav=useNavigate();return <><output aria-label="URL">{l.pathname}{l.search}</output><button onClick={()=>nav(-1)}>История назад</button></>}
function mount(path='/dashboard'){
 cache=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0},mutations:{retry:false}}})
 render(<QueryClientProvider client={cache}><MemoryRouter initialEntries={[path]}><App/><Probe/></MemoryRouter></QueryClientProvider>)
}
beforeEach(()=>{actor={id:'actor-1',role:'manager',full_name:'Руководитель'};calls=[];handler=fallback;vi.stubGlobal('fetch',vi.fn(async(input,options)=>{const url=new URL(input);calls.push({url,options});return handler(url,options)}))})
afterEach(()=>cache?.clear())
const card=label=>within(screen.getByRole('region',{name:label,exact:true}))
const apiCalls=()=>calls.filter(c=>c.url.pathname.includes('/dashboard/'))
async function chooseCurrency(text){await userEvent.click(screen.getByRole('combobox',{name:'Валюта Dashboard'}));await userEvent.click(await screen.findByRole('option',{name:text,exact:true}))}
test.each(['admin','manager'])('privileged %s sees exact KPI, charts and manager stats',async role=>{
 actor.role=role;mount();await screen.findByText('Анна Продажи')
 expect(card('Всего клиентов').getByText('3')).toBeInTheDocument();expect(card('Новые клиенты').getByText('2')).toBeInTheDocument()
 expect(card('Активные сделки').getByText('9999999999999.99 RUB · 2 шт.')).toBeInTheDocument()
 expect(card('Выигранные сделки').getByText('0.02 EUR · 1 шт.')).toBeInTheDocument()
 expect(card('Оплаченные счета').getByText('0.03 EUR · 1 шт.')).toBeInTheDocument()
 expect(screen.getByRole('region',{name:'Этапы сделок — RUB'})).toHaveTextContent('9999999999999.99 RUB')
 expect(screen.getByRole('region',{name:'Продажи по месяцам — EUR'})).toHaveTextContent('2026-02')
 expect(apiCalls()).toHaveLength(4)
})
test('sales never requests team endpoint and shows personal scope',async()=>{
 actor.role='sales';mount();await screen.findByRole('region',{name:'Продажи по месяцам — EUR'})
 expect(screen.getByText(/Личные показатели/)).toBeInTheDocument();expect(screen.queryByRole('heading',{name:'Показатели по менеджерам'})).not.toBeInTheDocument()
 expect(apiCalls().some(c=>c.url.pathname.endsWith('/sales-by-users'))).toBe(false)
})
test('filters apply together to all endpoints, reset and browser history',async()=>{
 mount();await screen.findByText('Анна Продажи');await userEvent.type(screen.getByLabelText('Период с'),'2026-02-01');await userEvent.type(screen.getByLabelText('Период по'),'2026-02-28');await chooseCurrency('EUR')
 expect(screen.getByLabelText('URL')).toHaveTextContent('/dashboard');expect(apiCalls()).toHaveLength(4)
 await userEvent.click(screen.getByRole('button',{name:'Применить фильтры'}));await waitFor(()=>expect(apiCalls().filter(c=>c.url.searchParams.get('currency')==='EUR')).toHaveLength(4))
 for(const c of apiCalls().filter(c=>c.url.searchParams.has('currency'))){expect(c.url.searchParams.get('date_from')).toBe('2026-02-01');expect(c.url.searchParams.get('date_to')).toBe('2026-02-28')}
 await userEvent.click(screen.getByRole('button',{name:'Сбросить фильтры'}));await waitFor(()=>expect(screen.getByLabelText('Период с')).toHaveValue(''))
 await userEvent.click(screen.getByRole('button',{name:'История назад'}));await waitFor(()=>expect(screen.getByLabelText('Период с')).toHaveValue('2026-02-01'))
})
test('invalid interval in form does not send requests',async()=>{
 mount();await screen.findByText('Анна Продажи');await userEvent.type(screen.getByLabelText('Период с'),'2026-03-01');await userEvent.type(screen.getByLabelText('Период по'),'2026-02-01');await userEvent.click(screen.getByRole('button',{name:'Применить фильтры'}));await screen.findByText('Конец периода раньше начала');expect(apiCalls()).toHaveLength(4)
})
test.each(['date_from=bad','date_from=2026-02-30','date_from=2026-03-01&date_to=2026-02-01','currency=GBP'])('invalid URL %s is visible and recoverable',async query=>{
 mount(`/dashboard?${query}`);await screen.findByText(/Некорректные фильтры в адресе/);expect(apiCalls()).toHaveLength(0)
 await userEvent.click(screen.getByRole('button',{name:'Сбросить фильтры'}));await screen.findByText('Анна Продажи')
})
test('query filter URL ignores injected scope and preserves decimal display',async()=>{
 mount('/dashboard?currency=EUR&scope=team&owner_user_id=foreign');await screen.findByText('Анна Продажи')
 expect(apiCalls().every(c=>c.url.searchParams.get('currency')==='EUR'&&!c.url.searchParams.has('scope')&&!c.url.searchParams.has('owner_user_id'))).toBe(true)
})
test('zero and empty results have explicit states and no fake currency totals',async()=>{
 handler=url=>{
  if(url.pathname.endsWith('/summary'))return json({filters,clients:{total:0,new:0},deals:{active:stat(),won:stat(),lost:stat()},invoices:{issued:stat(),paid:stat(),overdue:stat()}})
  if(url.pathname.includes('/dashboard/'))return json({filters,items:[]})
  return fallback(url)
 };mount();await screen.findByText('Сделок за выбранный период нет.');expect(screen.getByText('Продаж и счетов за выбранный период нет.')).toBeInTheDocument();expect(card('Всего клиентов').getByText('0')).toBeInTheDocument();expect(screen.queryByText('0.00 RUB')).not.toBeInTheDocument()
})
test('summary failure retries and hides previous numbers on refetch failure',async()=>{
 let failed=true;handler=u=>u.pathname.endsWith('/summary')&&failed?error(500):fallback(u);mount();await screen.findByText('Ошибка аналитики');failed=false;await userEvent.click(screen.getByRole('button',{name:'Повторить'}));await screen.findByText('Анна Продажи');failed=true;await userEvent.click(screen.getByRole('button',{name:'Обновить показатели'}));await screen.findByText('Ошибка аналитики');expect(screen.queryByRole('region',{name:'Основные показатели'})).not.toBeInTheDocument()
})
test('one chart error does not hide other blocks and can retry',async()=>{
 let failed=true;handler=u=>u.pathname.endsWith('/deals-by-stage')&&failed?error(500,'Сбой этапов'):fallback(u);mount();await screen.findByText('Сбой этапов');expect(card('Активные сделки').getByText('2')).toBeInTheDocument();await screen.findByText('Анна Продажи');failed=false;await userEvent.click(screen.getByRole('button',{name:'Повторить'}));await screen.findByRole('region',{name:'Этапы сделок — RUB'})
})
test('company timezone failure points admin to settings',async()=>{
 actor.role='admin';handler=u=>u.pathname.endsWith('/summary')?error(409,'Укажите часовой пояс компании','COMPANY_NOT_CONFIGURED'):fallback(u);mount();await screen.findByText(/Для аналитики нужен часовой пояс компании/);expect(screen.getByRole('link',{name:'Настроить компанию'})).toHaveAttribute('href','/settings/company');expect(apiCalls()).toHaveLength(1)
})
test('401 clears all private data and shows login',async()=>{
 handler=u=>u.pathname.endsWith('/summary')?error(401):fallback(u);mount();await screen.findByRole('heading',{name:'Вход в CRM'});await waitFor(()=>expect(cache.getQueryCache().getAll().filter(q=>q.queryKey[0]!=='session')).toHaveLength(0));expect(screen.queryByRole('region',{name:'Основные показатели'})).not.toBeInTheDocument()
})
test('money chart geometry is exact for large sums and zero',()=>{
 expect(cents('9999999999999999.99')).toBe(999999999999999999n);expect(barWidth('9999999999999999.99',999999999999999999n)).toBe(100);expect(barWidth('0.01',3n)).toBe(33.33);expect(barWidth('0.00',0n)).toBe(0)
})
test('dashboard service uses credentials, filters and AbortSignal without mutations',async()=>{
 const controller=new AbortController();await getDashboard('summary',{date_from:'2026-02-01',currency:'EUR',scope:'team'},controller.signal)
 expect(calls[0].options).toMatchObject({method:'GET',credentials:'include',cache:'no-store',signal:controller.signal});expect(calls[0].url.searchParams.has('scope')).toBe(false)
})

test('chart table exposes exact amounts for keyboard and screen reader users',async()=>{
 mount();await screen.findByRole('region',{name:'Этапы сделок — RUB'});await userEvent.click(screen.getByText('Данные по этапам — RUB',{exact:true}));const table=screen.getByRole('region',{name:'Данные по этапам — RUB'});expect(within(table).getByRole('cell',{name:'9999999999999.99 RUB'})).toBeVisible();expect(table).toHaveAttribute('tabindex','0')
})
test('loading chart is cancelled when filters change',async()=>{
 handler=(u,o)=>u.pathname.endsWith('/revenue')&&!u.searchParams.has('currency')?new Promise((resolve,reject)=>o.signal.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')),{once:true})):fallback(u)
 mount();await screen.findByText('Загрузка: Продажи по месяцам…');const previous=calls.find(c=>c.url.pathname.endsWith('/revenue')).options.signal
 await chooseCurrency('EUR');await userEvent.click(screen.getByRole('button',{name:'Применить фильтры'}));await screen.findByRole('region',{name:'Продажи по месяцам — EUR'});expect(previous.aborted).toBe(true)
})
test('forbidden summary does not expose private cached statistics',async()=>{
 handler=u=>u.pathname.endsWith('/summary')?error(403):fallback(u);mount();await screen.findByText('Нет доступа к аналитике.');expect(screen.queryByRole('region',{name:'Основные показатели'})).not.toBeInTheDocument();expect(apiCalls()).toHaveLength(1)
})
