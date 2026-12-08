const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  });
  const consoleErrors = [];
  const desktop = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  desktop.on('console', (message) => {
    if (message.type() === 'error') consoleErrors.push(message.text());
  });
  await desktop.goto('http://127.0.0.1:18181/login', { waitUntil: 'networkidle' });
  await desktop.fill('input[name="username"]', 'admin');
  await desktop.fill('input[name="password"]', 'PreviewStrong123');
  await Promise.all([
    desktop.waitForURL('http://127.0.0.1:18181/'),
    desktop.click('button[type="submit"]'),
  ]);
  await desktop.waitForLoadState('networkidle');
  await desktop.screenshot({
    path: '/Users/lee/Documents/Codex/2026-08-27/2026-ai-3-pdca/design-previews/homepage-live-desktop.png',
    fullPage: true,
  });

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true });
  await mobile.goto('http://127.0.0.1:18181/login', { waitUntil: 'networkidle' });
  await mobile.fill('input[name="username"]', 'admin');
  await mobile.fill('input[name="password"]', 'PreviewStrong123');
  await Promise.all([
    mobile.waitForURL('http://127.0.0.1:18181/'),
    mobile.click('button[type="submit"]'),
  ]);
  await mobile.waitForLoadState('networkidle');
  await mobile.screenshot({
    path: '/Users/lee/Documents/Codex/2026-08-27/2026-ai-3-pdca/design-previews/homepage-live-mobile.png',
    fullPage: true,
  });
  process.stdout.write(JSON.stringify({ consoleErrors, desktopTitle: await desktop.title() }));
  await browser.close();
})();
