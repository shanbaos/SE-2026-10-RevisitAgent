// Local browser smoke test. API responses are test fixtures, not backend execution evidence.
// Set PLAYWRIGHT_MODULE to a Playwright installation available in the local test environment.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')

;(async () => {
  const launchOptions = { headless: true }
  if (process.env.BROWSER_EXECUTABLE) launchOptions.executablePath = process.env.BROWSER_EXECUTABLE
  const browser = await chromium.launch(launchOptions)
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
    const requests = []
    await page.route('**/api/chat', async route => {
      const payload = route.request().postDataJSON(); requests.push(payload)
      const first = requests.length === 1
      await route.fulfill({ json: first
        ? {session_id:'S1',state:'CONFIRMING',reply:'请确认是否提交模拟预约。',options:[],need_confirmation:true,confirmation_id:'C1',plan:[{name:'提交预约',status:'待确认'}],card:null}
        : {session_id:'S1',state:'COMPLETED',reply:'模拟办理已完成。',options:[],need_confirmation:false,confirmation_id:null,plan:[{name:'提交预约',status:'已完成'}],card:{hospital:'市第一人民医院',dept:'心血管内科',appoint_date:'2027-01-06',appoint_time:'09:30',materials:['医保卡'],depart_time:'08:10',remind:'已创建',notify_status:'已跳过'}} })
    })
    await page.goto('http://127.0.0.1:5173/')
    await page.getByRole('button', {name:'模拟语音输入'}).click()
    assert.ok(await page.locator('textarea').inputValue())
    assert.equal(requests.length, 0)
    await page.getByRole('button', {name:'发送',exact:true}).click()
    await page.getByText('请确认是否提交模拟预约。').waitFor()
    await page.locator('textarea').fill('确认')
    await page.getByRole('button', {name:'发送',exact:true}).click()
    await page.getByRole('heading', {name:'复诊事项卡'}).waitFor()
    assert.equal(requests[1].confirmation_id, 'C1')
    await page.getByRole('button', {name:'放大文字'}).click()
    assert.equal(await page.locator('.card.enlarged').count(),1)
    const output = path.resolve(__dirname, '../../docs/截图')
    fs.mkdirSync(output,{recursive:true})
    await page.screenshot({path:path.join(output,'前端模拟联调示例.png'),fullPage:true})
    await page.setViewportSize({width:1280,height:720})
    await page.getByRole('button', {name:'单独查看事项卡'}).click()
    assert.equal(await page.getByRole('heading', {name:'复诊事项卡'}).count(), 1)
    assert.equal(await page.locator('#focus-card-title').evaluate(el => document.activeElement === el), true)
    assert.equal(await page.locator('.focus-fields div').count(), 7)
    assert.equal(await page.getByText('市第一人民医院 心血管内科').count(), 1)
    assert.equal(await page.locator('.focus-fields.enlarged').count(), 1)
    assert.equal(requests.length, 2)
    await page.setViewportSize({width:390,height:844})
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),true)
    await page.getByRole('button', {name:'返回对话'}).click()
    assert.equal(await page.getByRole('button', {name:'单独查看事项卡'}).evaluate(el => document.activeElement === el), true)
    assert.equal(await page.getByText('模拟办理已完成。').count(), 1)
    assert.equal(requests.length, 2)
    await page.setViewportSize({width:390,height:844})
    await page.reload()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),true)
    console.log('UI smoke passed: voice, confirmation token, focused card view and return, zoom, mobile width; screenshot uses fixture data.')
  } finally { await browser.close() }
})().catch(err => { console.error(err); process.exit(1) })
