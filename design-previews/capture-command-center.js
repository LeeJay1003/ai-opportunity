const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  });
  const page = await browser.newPage({
    viewport: { width: 1920, height: 1080 },
    deviceScaleFactor: 1,
  });
  await page.goto(
    'file:///Users/lee/Documents/Codex/2026-08-27/2026-ai-3-pdca/design-previews/homepage-command-center-v2.html',
    { waitUntil: 'networkidle' },
  );
  await page.screenshot({
    path: '/Users/lee/Documents/Codex/2026-08-27/2026-ai-3-pdca/design-previews/homepage-command-center-v2.png',
    fullPage: true,
  });
  await browser.close();
})();
