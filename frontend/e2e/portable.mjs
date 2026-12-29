// Runs against the extracted ZIP in scripts/smoke_portable.py. Never target a live tenant.
import assert from 'node:assert/strict'
import path from 'node:path'
import axe from 'axe-core'
import puppeteer from 'puppeteer-core'

const origin = process.argv[2]
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/)
const browser = await puppeteer.launch({
  executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome',
  headless: true,
  defaultViewport: { width: 1440, height: 940 },
})
const page = await browser.newPage()
const errors = []
page.on('pageerror', (error) => errors.push(error.message))
page.on('response', (response) => {
  if (response.status() >= 500) errors.push(response.status() + ' ' + new URL(response.url()).pathname)
})

async function audit(name) {
  await page.evaluate(() => document.fonts.ready)
  const { width, content } = await page.evaluate(() => ({
    width: document.documentElement.clientWidth,
    content: document.documentElement.scrollWidth,
  }))
  assert.ok(content <= width, name + ' overflows at ' + width + 'px')
  // Evaluate the locked local axe build in Chrome without changing the app's CSP.
  if (!(await page.evaluate(() => !!window.axe))) await page.evaluate(axe.source)
  const violations = await page.evaluate(async () => {
    const report = await window.axe.run({
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
    })
    return report.violations.map(({ id, nodes }) => ({
      id,
      targets: nodes.map((node) => node.target),
    }))
  })
  assert.deepEqual(violations, [], name + ' failed accessibility checks')
  console.log('Checked', name, width + 'px')
}

async function click(selector) {
  await page.waitForSelector(selector, { visible: true })
  await page.click(selector)
}

try {
  await page.goto(origin + '/app/workbench')
  await page.waitForSelector('.identities')
  await audit('Sign in')
  await click('.login-actions button')
  await page.waitForSelector('a.workflow-link')
  await audit('Empty workspace')
  await click('a.workflow-link[href*="inspection_maintenance"]')
  await page.waitForSelector('#report-choice')
  assert.match(await page.$eval('#report-choice', (el) => el.selectedOptions[0].text), /INS-204/)
  await click('.check-field input[type=checkbox]:checked')
  assert.equal(await page.$$eval('.check-field input:checked', (list) => list.length), 0)
  await click('.intake button[type=submit]')
  await page.waitForSelector('.reading-grid .reading')
  const detail = page.url()
  assert.match(detail, /\/app\/tasks\/tsk_/)
  const readings = await page.$$eval('.reading-value', (list) => list.map((el) => el.innerText))
  assert.ok(readings.some((text) => /7\.2\s*mm\/s/.test(text)))
  assert.ok(readings.some((text) => /81\s*°C/.test(text)))
  await audit('Inspection findings')

  const trace = '.case-route a[href*="stage=verification"]'
  await click(trace)
  await page.waitForSelector('.graph-panel g[data-traced="true"]')
  assert.match(
    await page.$eval('.trace-tools select', (el) => el.selectedOptions[0].text),
    /Verification/,
  )
  const expand = 'button[aria-label="Expand route map"]'
  await click(expand)
  await page.waitForSelector('dialog[open] .trace-tools select')
  const alternate = await page.$eval('dialog option[value^="alternative-"]', (el) => el.value)
  await page.select('dialog .trace-tools select', alternate)
  await audit('Expanded route')
  await page.keyboard.press('Escape')
  await page.waitForFunction((selector) => document.activeElement.matches(selector), {}, expand)
  assert.equal(await page.$eval('.trace-tools select', (el) => el.value), alternate)

  await page.setViewport({ width: 320, height: 760 })
  await page.goto(detail)
  await page.waitForSelector('.reading-grid .reading')
  await audit('Mobile findings')
  await click(trace)
  await page.waitForSelector('.edge-list button')
  await audit('Mobile route list')
  assert.deepEqual(errors, [], 'Unexpected workbench or API errors')
} catch (error) {
  if (process.env.RUNNER_TEMP) {
    await page.screenshot({ path: path.join(process.env.RUNNER_TEMP, 'workbench-failure.png') })
  }
  throw error
} finally {
  await browser.close()
}
