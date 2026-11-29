import {expect,test,vi} from 'vitest'
import * as api from '../services/documents.js'
import {request} from '../services/api.js'
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}})
test('multipart keeps browser boundary and obtains a fresh CSRF token for each write',async()=>{
  let n=0
  vi.stubGlobal('fetch',vi.fn(async url=>json(url.endsWith('/auth/csrf')?{csrf_token:`token-${++n}`}:{id:'saved'})))
  const form=new FormData();form.set('file',new File(['file'],'a.pdf',{type:'application/pdf'}));form.set('document_type','contract')
  await api.uploadDocument(form);await api.createContract({document_id:'d'});await api.updateContract('a/b',{contract_number:null});await api.linkInvoice('a/b','i/j');await api.unlinkInvoice('a/b','i/j')
  const writes=fetch.mock.calls.filter(([url])=>!url.endsWith('/auth/csrf'))
  expect(writes[0][1].body).toBe(form);expect(writes[0][1].headers).not.toHaveProperty('Content-Type')
  expect(writes.map(([,o])=>o.headers['X-CSRF-Token'])).toEqual(['token-1','token-2','token-3','token-4','token-5'])
  expect(writes[2][0]).toContain('/contracts/a%2Fb');expect(writes[2][1].method).toBe('PATCH')
  expect(writes[4][0]).toContain('/contracts/a%2Fb/invoices/i%2Fj');expect(writes[4][1].method).toBe('DELETE')
  expect(writes.every(([,o])=>o.credentials==='include')).toBe(true)
})
test('reads encode context IDs/filters, use cookies and support cancellation',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>json({items:[],total:0})));const controller=new AbortController()
  await api.listDocuments({q:'A & B',document_type:'invoice',page:2},controller.signal)
  await api.getDocument('a/b',controller.signal);await api.clientDocuments('a/b',2,controller.signal)
  await api.listContracts({document_id:'a/b'},controller.signal);await api.getContract('a/b',controller.signal)
  await api.contractInvoices('a/b',2,controller.signal);await api.invoiceOptions('a/b',3,controller.signal);await api.getInvoice('a/b',controller.signal)
  expect(new URL(fetch.mock.calls[0][0]).searchParams.get('q')).toBe('A & B')
  for(const [,o] of fetch.mock.calls)expect(o).toMatchObject({credentials:'include',signal:controller.signal})
})
test('download returns private binary only after successful HTTP response',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>new Response('pdf',{headers:{'Content-Type':'application/pdf'}})))
  expect(await (await api.downloadDocument('d')).text()).toBe('pdf')
  fetch.mockImplementation(async()=>json({error:{code:'NOT_FOUND',message:'Нет доступа'}},404))
  await expect(api.downloadDocument('d')).rejects.toMatchObject({status:404})
  fetch.mockImplementation(async()=>new Response('<html>error</html>',{headers:{'Content-Type':'text/html'}}))
  await expect(api.downloadDocument('d')).rejects.toMatchObject({message:'Сервер вернул неожиданный формат файла.'})
})
test('multipart and downloads propagate CSRF/session/size errors and aborts',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>json({error:{code:'FILE_TOO_LARGE',message:'Слишком большой файл'}},413)))
  await expect(api.uploadDocument(new FormData())).rejects.toMatchObject({status:413})
  expect(fetch).toHaveBeenCalledTimes(1)
  fetch.mockImplementation(async()=>{throw new DOMException('Aborted','AbortError')})
  await expect(request('/documents',{responseType:'blob'})).rejects.toMatchObject({name:'AbortError'})
})
