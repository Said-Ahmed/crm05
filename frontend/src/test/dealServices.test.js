import { afterEach, expect, test, vi } from 'vitest'
import { changeDealStage, listDeals, listClientDeals, getStages } from '../services/deals.js'
const json=(body)=>new Response(JSON.stringify(body),{status:200,headers:{'Content-Type':'application/json'}})
afterEach(()=>vi.unstubAllGlobals())
test('deal read filters preserve decimal strings, credentials and signal',async()=>{
  const mock=vi.fn(async()=>json({items:[],total:0}));vi.stubGlobal('fetch',mock)
  const signal=new AbortController().signal
  await listDeals({amount_min:'1234567890.12',q:'%_ &',currency:'EUR',client_id:''},signal)
  const [input,options]=mock.mock.calls[0];const url=new URL(input)
  expect(url.searchParams.get('amount_min')).toBe('1234567890.12')
  expect(url.searchParams.get('q')).toBe('%_ &');expect(url.searchParams.has('client_id')).toBe(false)
  expect(options.signal).toBe(signal);expect(options.credentials).toBe('include')
})
test('stage mutation obtains a fresh CSRF token and encodes id',async()=>{
  const mock=vi.fn(async(url)=>json(url.endsWith('/auth/csrf')?{csrf_token:'fresh'}:{id:'deal'}));vi.stubGlobal('fetch',mock)
  await changeDealStage('a/b',{stage_id:'lost',lost_reason:'Нет бюджета'})
  expect(mock.mock.calls[0][0]).toMatch(/\/auth\/csrf$/)
  const [url,options]=mock.mock.calls[1]
  expect(url).toMatch(/\/deals\/a%2Fb\/stage$/);expect(options.method).toBe('PATCH')
  expect(options.headers['X-CSRF-Token']).toBe('fresh')
  expect(JSON.parse(options.body)).toEqual({stage_id:'lost',lost_reason:'Нет бюджета'})
})
test('catalog fetches all pages and client tab uses its protected endpoint',async()=>{
  const mock=vi.fn(async(url)=>json(new URL(url).searchParams.get('page')==='1'?{items:[{id:'a'}],total:2}:{items:[{id:'b'}],total:2}));vi.stubGlobal('fetch',mock)
  expect(await getStages()).toEqual([{id:'a'},{id:'b'}])
  await listClientDeals('a/b',2)
  expect(mock.mock.calls[2][0]).toMatch(/\/clients\/a%2Fb\/deals\?page=2&page_size=20$/)
})
