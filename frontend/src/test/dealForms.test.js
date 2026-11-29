import { expect, test } from 'vitest'
import { amountSchema, defaults, dealSchema, payload } from '../modules/deals/forms.js'
import { canMove, money, returnUrl, utcTime } from '../modules/deals/shared.js'

test.each(['0.00','9999999999999.99','1234567890.12','1'])('money remains an exact string: %s', (value) => {
  expect(amountSchema.parse(value)).toBe(value)
  expect(money(value,'EUR')).toBe(`${value} EUR`)
})
test.each(['1.001','-1','NaN','Infinity','1e5','10000000000000','1,25',''])('invalid amount rejected: %s',(value) => expect(amountSchema.safeParse(value).success).toBe(false))
test('create omits automatic currency and sales owner; PATCH sends only changed fields', () => {
  const values={...defaults(),title:'Deal',client_id:'c',amount:'1234567890.12'}
  expect(dealSchema.parse(values).amount).toBe('1234567890.12')
  expect(payload(values,null,false)).not.toHaveProperty('currency')
  expect(payload(values,null,false)).not.toHaveProperty('owner_user_id')
  const row={...values,contact_id:null,expected_close_date:null,description:null,currency:'EUR',owner_user_id:'u'}
  expect(payload({...defaults(row),description:''},row,true)).toEqual({})
  expect(payload({...defaults(row),amount:'0.01'},row,true)).toEqual({amount:'0.01'})
})
test('return URL only allows internal deal and client deal views',()=>{
  expect(returnUrl({dealReturnUrl:'https://example.com'})).toBe('/deals')
  expect(returnUrl({dealReturnUrl:'//example.com'})).toBe('/deals')
  expect(returnUrl({dealReturnUrl:'/deals?view=table&page=2'})).toBe('/deals?view=table&page=2')
  expect(utcTime('2026-11-29T12:00:00Z')).toBe('2026-11-29 12:00:00 UTC')
})
test('role hints prohibit archive moves and sales reopening',()=>{
  const actor={id:'a',role:'sales'}
  expect(canMove(actor,{owner_user_id:'a',closed_at:'date'},{is_active:true})).toBe(false)
  expect(canMove(actor,{owner_user_id:'a',archived_at:'date'},{is_active:true,is_lost:true})).toBe(false)
})
