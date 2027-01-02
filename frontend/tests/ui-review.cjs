// Exercise recovery behavior with fixture responses, not the real backend.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')

;(async () => {
  const opts = { headless: true }
  if (process.env.BROWSER_EXECUTABLE) opts.executablePath = process.env.BROWSER_EXECUTABLE
  const browser = await chromium.launch(opts)
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  const requests = []
  const full = {session_id:'S1',state:'CONFIRMING',reply:'请确认预约。',options:['选项一','选项二','选项三'],need_confirmation:true,confirmation_id:'OLD',plan:[{name:'预约',status:'待确认'}],card:null}
  try {
    await page.route('**/api/chat', async route => {
      const req = route.request().postDataJSON(); requests.push(req)
      if (requests.length === 1) return route.fulfill({json:full})
      if (requests.length === 2) return route.fulfill({status:409,json:{code:'STALE_CONFIRMATION',reply:'计划已变化，请重新核对。'}})
      if (requests.length === 3) return route.fulfill({json:{...full,reply:'请核对新的计划。',confirmation_id:'NEW',options:[]}})
      if (requests.length === 4) return route.fulfill({status:404,json:{code:'SESSION_NOT_FOUND',reply:'会话已结束。'}})
    })
    await page.goto('http://127.0.0.1:5173/')
    const input = page.locator('textarea')
    const send = page.getByRole('button', {name:'发送',exact:true})
    await input.fill('复诊'); await send.click()
    await page.getByText('请确认预约。').waitFor()
    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).fontSize), '32px')
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    assert.equal(await page.getByRole('button',{name:'选项三'}).count(),0)
    await page.getByRole('button',{name:'还有 1 个选项'}).click()
    assert.equal(await page.getByRole('button',{name:'选项三'}).count(),1)
    await input.fill('确认'); await send.click()
    await page.getByText('原计划可能已过期', {exact:false}).waitFor()
    assert.equal(requests[1].confirmation_id,'OLD')
    assert.equal(await input.isEnabled(),true)
    assert.equal(await page.getByRole('button',{name:'选项三'}).count(),0)
    await input.fill('确认'); await send.click()
    await page.getByText('不要直接确认或拒绝旧计划', {exact:false}).waitFor()
    assert.equal(requests.length, 2)
    await input.fill('重新核对计划'); await send.click()
    await page.getByText('请核对新的计划。').waitFor()
    assert.equal(requests[2].session_id,'S1')
    assert.equal(requests[2].confirmation_id,null)
    await input.fill('确认'); await send.click()
    await page.getByText('会话已结束', {exact:false}).waitFor()
    assert.equal(requests[3].confirmation_id,'NEW')
    assert.equal(await input.isDisabled(),true)
    const failurePage = await browser.newPage()
    let failures = 0
    await failurePage.route('**/api/chat', async route => { failures++; await route.abort() })
    await failurePage.goto('http://127.0.0.1:5173/')
    const failureInput = failurePage.locator('textarea')
    await failureInput.fill('复诊')
    await failurePage.getByRole('button', {name:'发送',exact:true}).click()
    await failurePage.getByText('操作结果可能未返回', {exact:false}).waitFor()
    assert.equal(await failureInput.isDisabled(), true)
    assert.equal(failures, 1)
    console.log('UI review passed: 409 recovery, stale token removal, 404 lock, network failure, 3 options, narrow-screen font and width.')
  } finally { await browser.close() }
})().catch(e => { console.error(e); process.exit(1) })
