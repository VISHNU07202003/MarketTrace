// Requires running Python API and Vite dev/preview. Optional host chromium path.
import { chromium } from 'playwright';
import assert from 'node:assert/strict';
const browser = await chromium.launch({
  ...(process.env.PLAYWRIGHT_CHROMIUM_PATH ? {executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH} : {}),
  args:['--no-sandbox'],
});
try {
  const page=await browser.newPage({viewport:{width:1280,height:900}});
  const errors=[];
  page.on('pageerror', error=>errors.push(error.message));
  const base=process.env.MARKETTRACE_REACT_URL || 'http://127.0.0.1:5173/react/';
  await page.goto(base);
  await page.getByText('run_incident_damaged_s303', {exact:false}).waitFor();
  assert.ok((await page.getByText('Arrivals',{exact:true}).locator('..').textContent()).includes('104'));
  await page.getByRole('button',{name:'Incident investigation'}).click();
  await page.getByText('SEQUENCE_GAP',{exact:true}).waitFor();
  assert.ok((await page.getByText('Receive timestamp',{exact:true}).locator('..').textContent()).includes('1700100061000000000'));
  await page.getByLabel('Find delivery').fill('inc_0061');
  assert.equal(await page.locator('.event-list button').count(),1);
  await page.getByLabel('Dataset').selectOption('clean');
  await page.getByText('105 of 105 deliveries').waitFor();
  await page.getByRole('button',{name:'Recovery comparison'}).click();
  await page.locator('tbody tr').first().waitFor();
  const total=await page.locator('tbody tr').count();
  await page.getByLabel('Show only affected windows').check();
  const affected=await page.locator('tbody tr').count();
  assert.ok(total>affected && affected>0);
  // Mobile layout should keep the page width bounded even when the data table scrolls.
  await page.setViewportSize({width:390,height:844});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
  assert.deepEqual(errors,[]);
  console.log(`Browser smoke PASS: overview + incident + branch switch + ${total} comparisons/${affected} affected + mobile`);
} finally { await browser.close(); }
