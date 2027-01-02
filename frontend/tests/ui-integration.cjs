// Real local HTTP integration against the team's simulated backend, not production services.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')
const path = require('node:path')

;(async () => {
  const launch = {headless:true}
  if (process.env.BROWSER_EXECUTABLE) launch.executablePath = process.env.BROWSER_EXECUTABLE
  const browser = await chromium.launch(launch)
  try {
    const page = await browser.newPage({viewport:{width:1280,height:720}})
    await page.goto(process.env.FRONTEND_TEST_URL || 'http://127.0.0.1:5173/')
    let session = null
    let confirmations = 0
    async function answer(message, previous = null, useOption = false) {
      if (!useOption) await page.locator('textarea').fill(message)
      const responsePromise = page.waitForResponse(r => r.url().includes('/api/chat') && r.request().method() === 'POST')
      if (useOption) await page.getByRole('button',{name:message,exact:true}).click()
      else await page.getByRole('button',{name:'发送',exact:true}).click()
      const response = await responsePromise
      assert.equal(response.status(),200)
      const request = response.request().postDataJSON()
      const data = await response.json()
      assert.equal(request.session_id,session)
      assert.equal(request.confirmation_id,previous?.need_confirmation ? previous.confirmation_id : null)
      if (previous?.need_confirmation) confirmations++
      session = data.session_id
      await page.getByText(data.reply,{exact:true}).last().waitFor()
      return data
    }
    let result = await answer('我想复诊',null,true)
    for (const text of ['市第一人民医院','心血管内科','下周三','可以换日子','不用','不用告诉','行']) result = await answer(text,result)
    assert.ok(result.options.length > 0, '应提供可选的预约时段')
    if (result.options.length > 2) {
      await page.getByRole('button',{name:`还有 ${result.options.length - 2} 个选项`}).click()
      assert.equal(await page.getByRole('button',{name:result.options[2],exact:true}).count(),1)
      await page.getByRole('button',{name:'返回前面选择'}).click()
    }
    result = await answer(result.options[0],result)
    for (let i=0; i<3 && result.need_confirmation; i++) result = await answer('确认',result)
    assert.equal(result.state,'COMPLETED')
    assert.ok(result.card)
    assert.ok(confirmations >= 1)
    await page.getByRole('button',{name:'单独查看事项卡'}).click()
    assert.equal(await page.locator('.focus-fields div').count(),7)
    assert.ok(await page.getByText('市第一人民医院 心血管内科').count())
    await page.screenshot({path:path.resolve(__dirname,'../../docs/截图/事项卡本地接口联调.png'),fullPage:true})
    console.log(`Local integration passed: multi-turn session, ${confirmations} confirmations, result card. Uses simulated backend.`)
  } finally { await browser.close() }
})().catch(e => {console.error(e); process.exit(1)})
