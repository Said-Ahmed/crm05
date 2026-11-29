import {afterEach,beforeEach,expect,test,vi} from 'vitest'
import {render,screen,waitFor} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {MemoryRouter} from 'react-router-dom'
import {QueryClient,QueryClientProvider} from '@tanstack/react-query'
import App from '../App.jsx'
let cache,handler,calls
const json=(v,status=200)=>new Response(JSON.stringify(v),{status,headers:{'Content-Type':'application/json'}})
const reply={answer:'Просроченный счёт: 100.01 RUB',sources:[{id:'invoice:1',title:'Счёт INV-1',url:'/invoices/1',locator:null,quote:null}],warnings:[],model:'openai/gpt-oss-120b'}
function fallback(url){
 if(url.pathname.endsWith('/auth/me'))return json({id:'actor',role:'sales',full_name:'Анна'})
 if(url.pathname.endsWith('/auth/csrf'))return json({csrf_token:'csrf'})
 if(url.pathname.endsWith('/assistant/ask'))return json(reply)
 if(url.pathname.endsWith('/assistant/index'))return json({items:[{document_id:'doc-1',status:'partial'}],remaining:2})
 return json({},404)
}
function mount(path='/assistant'){
 cache=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0},mutations:{retry:false}}})
 render(<QueryClientProvider client={cache}><MemoryRouter initialEntries={[path]}><App/></MemoryRouter></QueryClientProvider>)
}
beforeEach(()=>{calls=[];handler=fallback;vi.stubGlobal('fetch',vi.fn(async(input,o)=>{const url=new URL(input);calls.push({url,options:o});return handler(url,o)}))})
afterEach(()=>cache?.clear())
test('question CSRF, exact answer, sources and clear',async()=>{
 mount();await userEvent.type(await screen.findByLabelText('Вопрос помощнику'),'Какие счета просрочены?');await userEvent.click(screen.getByRole('button',{name:'Спросить'}));await screen.findByText(reply.answer);expect(screen.getByRole('link',{name:'Счёт INV-1'})).toHaveAttribute('href','/invoices/1')
 const write=calls.find(c=>c.url.pathname.endsWith('/assistant/ask'));expect(JSON.parse(write.options.body)).toEqual({message:'Какие счета просрочены?'});expect(write.options.headers['X-CSRF-Token']).toBe('csrf');expect(write.options.signal).toBeInstanceOf(AbortSignal)
 await userEvent.click(screen.getByRole('button',{name:'Очистить ответы'}));expect(screen.queryByText(reply.answer)).not.toBeInTheDocument()
})
test('card context is only submitted after click',async()=>{
 mount('/assistant?client_id=123&action=summary');await screen.findByLabelText('Вопрос помощнику');expect(screen.getByLabelText('Вопрос помощнику').value).toContain('справку по клиенту');expect(calls.some(c=>c.url.pathname.endsWith('/assistant/ask'))).toBe(false)
 await userEvent.click(screen.getByRole('button',{name:'Спросить'}));await screen.findByText(reply.answer);expect(JSON.parse(calls.find(c=>c.url.pathname.endsWith('/assistant/ask')).options.body).client_id).toBe('123')
})
test('validation and provider errors allow retry',async()=>{
 handler=(u,o)=>u.pathname.endsWith('/assistant/ask')?json({error:{message:'Groq временно недоступен',code:'AI_UNAVAILABLE'}},503):fallback(u,o)
 mount();await userEvent.click(await screen.findByRole('button',{name:'Спросить'}));await screen.findByText('Введите вопрос');await userEvent.type(screen.getByLabelText('Вопрос помощнику'),'Вопрос');await userEvent.click(screen.getByRole('button',{name:'Спросить'}));await screen.findByText('Groq временно недоступен');handler=fallback;await userEvent.click(screen.getByRole('button',{name:'Спросить'}));await screen.findByText(reply.answer)
})
test('index partial state and retry specific file',async()=>{
 mount();await userEvent.click(await screen.findByRole('button',{name:'Подготовить документы к поиску'}));await screen.findByText(/Обработано: 1. Осталось: 2/);await userEvent.click(screen.getByRole('button',{name:'Повторить подготовку'}));await waitFor(()=>expect(calls.some(c=>c.url.pathname.endsWith('/assistant/index')&&JSON.parse(c.options.body).document_id==='doc-1')).toBe(true))
})
test('401 removes private answers and shows login',async()=>{
 handler=(u,o)=>u.pathname.endsWith('/assistant/ask')?json({error:{code:'UNAUTHORIZED',message:'Войдите'}},401):fallback(u,o)
 mount();await userEvent.type(await screen.findByLabelText('Вопрос помощнику'),'Вопрос');await userEvent.click(screen.getByRole('button',{name:'Спросить'}));await screen.findByRole('heading',{name:'Вход в CRM'});await waitFor(()=>expect(cache.getQueryData(['session'])).toBeNull())
})
