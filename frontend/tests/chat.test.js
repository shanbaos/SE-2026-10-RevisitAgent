import test from 'node:test'
import assert from 'node:assert/strict'
import { makeRequest, maskSensitive, sendChat } from '../src/chat.js'

test('confirmation id is sent exactly and ordinary requests use null', () => {
  assert.deepEqual(makeRequest('S001', ' 确认 ', 'C01'), { session_id: 'S001', message: '确认', confirmation_id: 'C01' })
  assert.equal(makeRequest(null, '复诊', null).confirmation_id, null)
})
test('mask personal phone numbers and labelled addresses', () => {
  assert.equal(maskSensitive('电话13812345678，地址：幸福路123号'), '电话138****5678，地址：[详细地址已隐藏]')
})
test('an unsuccessful request is not automatically retried', async () => {
  let calls = 0
  await assert.rejects(sendChat({}, async () => { calls++; throw new Error('断网') }))
  assert.equal(calls, 1)
})
test('invalid confirmation response fails closed', async () => {
  const result = {session_id:'S1', state:'CONFIRMING', reply:'确认吗', options:[], plan:[], card:null, need_confirmation:true, confirmation_id:null}
  await assert.rejects(sendChat({}, async () => ({ok:true,json:async()=>result})), /确认信息不完整/)
})
test('response must contain a card and a typed confirmation id', async () => {
  const base = {session_id:'S1', state:'COLLECTING', reply:'请说明', options:[], plan:[], need_confirmation:false, confirmation_id:null, card:null}
  for (const response of [{...base, card:[]}, {...base, confirmation_id:12}, Object.fromEntries(Object.entries(base).filter(([key]) => key !== 'card'))]) {
    await assert.rejects(sendChat({}, async () => ({ok:true,json:async()=>response})), /返回的数据不完整/)
  }
})
test('structured errors preserve HTTP status and code', async () => {
  await assert.rejects(sendChat({}, async () => ({ok:false,status:409,json:async()=>({code:'STALE_CONFIRMATION',reply:'计划已变化'})})), err => err.status === 409 && err.code === 'STALE_CONFIRMATION')
})
