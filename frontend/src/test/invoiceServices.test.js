import {expect,test,vi} from 'vitest'
import * as api from '../services/invoices.js'
import {payload,draftValues} from '../modules/invoices/shared.js'
const json=value=>new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}})
test('financial mutations encode IDs, refresh CSRF and preserve decimal strings',async()=>{
  let counter=0
  vi.stubGlobal('fetch',vi.fn(async url=>json(url.endsWith('/auth/csrf')?{csrf_token:`csrf-${++counter}`}:{id:'saved'})))
  const body={items:[{description:'A',quantity:'0.500',unit_price:'9999999999999.99'}],client_id:'c'}
  await api.createInvoice(body);await api.createFromDeal('d/e',body);await api.updateInvoice('i/j',{due_date:null});await api.issueInvoice('i/j');await api.markPaid('i/j');await api.cancelInvoice('i/j','Причина');await api.updateCompany({timezone:'Europe/Moscow'});await api.previewInvoice(body.items)
  const calls=fetch.mock.calls.filter(([url])=>!url.endsWith('/auth/csrf'))
  expect(calls).toHaveLength(8)
  expect(JSON.parse(calls[0][1].body)).toEqual(body)
  expect(calls[1][0]).toContain('/from-deal/d%2Fe');expect(calls[2][0]).toContain('/invoices/i%2Fj')
  expect(calls[2][1].method).toBe('PATCH');expect(calls[6][1].method).toBe('PATCH')
  expect(JSON.parse(calls[5][1].body)).toEqual({reason:'Причина'})
  calls.forEach(([,o],i)=>{expect(o.credentials).toBe('include');expect(o.headers['X-CSRF-Token']).toBe(`csrf-${i+1}`)})
})
test('reads and private PDF downloads pass cookies and AbortSignal',async()=>{
  vi.stubGlobal('fetch',vi.fn(async url=>url.endsWith('/pdf')?new Response('pdf',{headers:{'Content-Type':'application/pdf'}}):json({items:[],total:0})))
  const signal=new AbortController().signal
  await api.listInvoices({status:'overdue',currency:'EUR',page:2,date_from:'2026-11-29'},signal)
  await api.getInvoice('i/j',signal);await api.invoiceContracts('i/j',2,signal);await api.clientInvoices('c/d',3,signal);await api.invoiceHistory('i/j',4,signal);await api.getCompany(signal);await api.downloadPdf('i/j',signal)
  for(const [,o] of fetch.mock.calls)expect(o).toMatchObject({credentials:'include',signal})
  expect(new URL(fetch.mock.calls[0][0]).searchParams.get('status')).toBe('overdue')
  expect(fetch.mock.calls.at(-1)[0]).toContain('/invoices/i%2Fj/pdf')
})
test('draft PATCH excludes server fields and clears nullable input without numeric conversion',()=>{
  const row={client_id:'c',deal_id:'d',currency:'EUR',due_date:'2026-11-29',notes:'A',items:[{id:'item',description:'A',quantity:'1.000',unit_price:'9999999999999.99',line_total:'9999999999999.99'}]}
  const initial=draftValues(row)
  expect(payload({...initial,notes:'',due_date:''},initial)).toEqual({notes:null,due_date:null})
  expect(payload(initial)).not.toHaveProperty('total')
  expect(payload(initial).items[0]).not.toHaveProperty('line_total')
  expect(payload(initial).items[0].unit_price).toBe('9999999999999.99')
})
