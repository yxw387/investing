const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url')
const path=require('node:path')
;(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true})
  try {
    for(const width of [1440,390]){
      const page=await browser.newPage({viewport:{width,height:900}})
      const errors=[]
      page.on('pageerror',e=>errors.push(e.message))
      page.setDefaultTimeout(5000)
      await page.goto(pathToFileURL(path.resolve(process.argv[2])).href)
      assert(await page.locator('#markets button').count()>=2)
      await page.locator('#watch-tabs button').last().click()
      const panel=page.locator('#watchlist-tab')
      const rows=panel.locator('tbody tr[data-i]')
      const total=await rows.count()
      assert(total>=12)
      for(const field of ['行业','研究状态','估值方法','触发状态']){
        const el=panel.getByLabel(field,{exact:true})
        await el.selectOption({index:1})
        assert(await rows.count()<total && await rows.count()>0)
        await el.selectOption({index:0})
      }
      for(const by of ['discount','upside','distance','date']){
        await panel.getByLabel('排序').selectOption(by)
        assert.equal(await rows.count(),total)
      }
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
      await page.screenshot({path:path.join(process.argv[3],width+'.png')})
      await panel.locator('input').fill('uber')
      assert.equal(await rows.count(),1)
      assert.match(await rows.innerText(),/46.96/)
      await rows.locator('button').click()
      const dialog=panel.locator('dialog')
      assert(await dialog.isVisible())
      assert.match(await dialog.innerText(),/2026-12-31/)
      assert.equal(await dialog.locator('svg').count(),2)
      await page.screenshot({path:path.join(process.argv[3],width+'-detail.png')})
      await dialog.locator('button').click()
      for(const ticker of ['MU','UBER','MRNA']){
        await panel.getByLabel('搜索').fill(ticker)
        await panel.getByRole('button',{name:ticker,exact:true}).click()
        assert.match(await dialog.innerText(),/历史回放/)
        await dialog.locator('#asof').fill('2000-01-01')
        assert.match(await dialog.innerText(),/当时没有可见证据/)
        await dialog.locator('#asof').fill('')
        assert.match(await dialog.innerText(),/历史回放/)
        await dialog.locator('button').click()
      }
      await page.locator('#watch-tabs button').first().click()
      await page.locator('#markets button').first().click()
      assert(await page.locator('main').isVisible())
      assert.deepEqual(errors,[])
      console.log(width,total,'PASS')
      await page.close()
    }
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
