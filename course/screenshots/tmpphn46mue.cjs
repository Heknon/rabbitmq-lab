
const { chromium } = require('playwright');
const jobs = JSON.parse(process.argv[2]);
(async () => {
  const opts = { args: jobs.args, ...(jobs.chrome ? { executablePath: jobs.chrome } : {}) };
  const browser = await chromium.launch(opts);
  const results = [];
  for (const j of jobs.shots) {
    const ctx = await browser.newContext({ viewport: { width: j.width, height: j.height }, colorScheme: j.theme, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    await page.goto(j.url, { waitUntil: 'networkidle' }).catch(() => page.goto(j.url));
    await page.waitForTimeout(j.wait);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await page.screenshot({ path: j.path, fullPage: true });
    results.push({ ...j, overflow });
    await ctx.close();
  }
  await browser.close();
  console.log(JSON.stringify(results));
})().catch(e => { console.error(e.message); process.exit(1); });
