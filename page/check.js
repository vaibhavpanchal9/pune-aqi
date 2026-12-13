// Looks at the live page in a real browser, in every state it can be in, and prints what it sees.
//
//     node page/check.js "$PWD/docs/index.html" /tmp/page-shots
//
// The first argument is the built page (a full path), the second a folder for the screenshots (make it first).
// Needs Node and Playwright, which the project does not otherwise use:
//     npm install playwright && npx playwright install chromium
// The service is never asked: its three answers are played back from the saved copy inside the page.
// States: the saved copy, live, slow to wake, no answer, a service that does not let pages read it,
// odd data (a gap, a smaller model, dirty and clean air, a late station), nothing on file, one answer
// of the three missing (five ways), dark, and a phone. It is a look, not a pass-or-fail test:
// read what it prints, look at the pictures, and the last line must say "errors: none".
// The pass-or-fail tests of the page are in tests/test_page.py.

const { chromium } = require('playwright');
const fs = require('fs');
const file = process.argv[2], out = process.argv[3];
const html = fs.readFileSync(file, 'utf8');
const saved = JSON.parse(/<script type="application\/json" id="saved-copy">([\s\S]*?)<\/script>/.exec(html)[1]);
const URL0 = 'file://' + file;

async function withPage(b, opts, fn) {
  const ctx = await b.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1, colorScheme: 'light', ...opts });
  const p = await ctx.newPage(); const errors = [];
  p.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  p.on('pageerror', e => errors.push('pageerror: ' + e.message));
  await fn(p); await ctx.close(); return errors;
}
// answer the page's three questions from memory, the way the real service would (with the header that lets a page read it)
// block: paths a content blocker stops (the browser never sends them); gone: paths the service does not know (404)
function serve(p, data, { delay = 0, fail = false, expose = true, block = [], gone = [] } = {}) {
  return p.route('https://pune-aqi-api.onrender.com/**', async route => {
    if (delay) await new Promise(r => setTimeout(r, delay));
    if (fail) return route.abort('failed');
    const path = new URL(route.request().url()).pathname;
    asked.push(path);
    if (block.includes(path)) return route.abort('blockedbyclient');
    if (gone.includes(path)) return route.fulfill({ status: 404, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: '{"detail":"Not Found"}' });
    const body = { '/health': data.health, '/status': data.health, '/stats': data.stats, '/forecast': data.forecast }[path];
    const headers = { 'access-control-allow-origin': '*', 'server-timing': 'app;dur=1.2' };
    if (expose) headers['access-control-expose-headers'] = 'Server-Timing';
    route.fulfill({ status: 200, contentType: 'application/json', headers, body: JSON.stringify(body) });
  });
}
const T = (p, s) => p.$eval(s, e => e.textContent.replace(/\s+/g, ' ').trim());
const asked = [];          // every path the page asked for, in order
const shown = (p, s) => p.$eval(s, e => !e.hidden && getComputedStyle(e).display !== 'none');

(async () => {
  const b = await chromium.launch(); let errs = [];

  // 1. the saved copy, light, desktop
  errs.push(...await withPage(b, {}, async p => {
    await p.goto(URL0 + '?saved'); await p.waitForTimeout(400);
    console.log('SAVED  banner :', await T(p, '#saved-text'));
    console.log('       pulse  :', await T(p, '#pulse'));
    console.log('       hero   :', await T(p, '#f-when'), '|', await T(p, '.about'), '|', await T(p, '#f-range'), '|', await T(p, '#f-written'));
    console.log('       haze   :', await p.$eval('#sky', e => e.style.getPropertyValue('--haze')), '| sky colour', await p.$eval('#sky', e => getComputedStyle(e).backgroundColor));
    console.log('       title  :', await T(p, '#plot-title'), '| rows in table', await p.$$eval('#hours tr', r => r.length));
    console.log('       record :', await T(p, '#rec-intro'));
    console.log('       miss   :', await T(p, '#miss'), '|| inside:', await T(p, '#inside'));
    console.log('       avail  :', await T(p, '#avail'));
    console.log('       tiers  :', await T(p, '#by-tier'));
    console.log('       facts  :', await T(p, '#facts'));
    console.log('       asked  :', await T(p, '.asked'));
    console.log('       fonts  :', await p.evaluate(() => [document.fonts.check('600 20px Khand'), document.fonts.check('400 16px Hind')].join(',')));
    await p.screenshot({ path: out + '/01_saved_desktop.png', fullPage: true });
    // keyboard: first hour, then two to the right
    await p.focus('#chart'); await p.keyboard.press('Home');
    console.log('KEYS   Home   :', await T(p, '#f-when'), '|', await T(p, '.about'), '|', await p.getAttribute('#chart', 'aria-valuetext'));
    await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight');
    console.log('       2 right:', await T(p, '#f-when'), '|', await T(p, '.about'), '| haze', await p.$eval('#sky', e => e.style.getPropertyValue('--haze')));
    await p.keyboard.press('End');
    // pointer: a third of the way along the plot
    const box = await (await p.$('#chart')).boundingBox();
    await p.mouse.move(box.x + box.width * 0.33, box.y + box.height / 2); await p.waitForTimeout(100);
    console.log('MOUSE  at 33% :', await T(p, '#f-when'), '|', await T(p, '.about'));
    await p.screenshot({ path: out + '/02_saved_hover.png', clip: { x: 0, y: 0, width: 1280, height: 900 } });
    await p.click('summary >> nth=0'); await p.waitForTimeout(100);
    await (await p.$('.plot details')).screenshot({ path: out + '/03_table.png' });
    await (await p.$('.record')).screenshot({ path: out + '/04_record.png' });
  }));

  // 2. live, answered at once
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, saved); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('LIVE   banner hidden:', await p.$eval('#saved', e => e.hidden), '| asked:', await T(p, '.asked'), '| body class "' + await p.evaluate(() => document.body.className) + '"');
    await p.click('#again'); await p.waitForTimeout(400);
    console.log('       after "Ask again":', await T(p, '#asked'));
  }));

  // 3. live, slow to wake: the waiting words, then the forecast
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, saved, { delay: 4600 }); await p.goto(URL0); await p.waitForTimeout(600);
    console.log('SLOW   at 0.6 s:', await T(p, '#waiting'));
    await p.waitForTimeout(3300);
    console.log('       at 3.9 s:', await T(p, '#waiting'));
    await p.screenshot({ path: out + '/05_waking.png', clip: { x: 0, y: 0, width: 1280, height: 620 } });
    await p.waitForTimeout(1600);
    console.log('       at 5.5 s:', await T(p, '#f-when'), '| waiting hidden', await p.$eval('#waiting', e => e.hidden));
  }));

  // 4. live, no answer: the failure words, then the saved copy by hand, then live again
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, saved, { fail: true }); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('FAIL   :', await T(p, '#waiting'), '| sections shown', await p.$$eval('main > section', s => s.filter(e => getComputedStyle(e).display !== 'none').length));
    await p.screenshot({ path: out + '/06_failed.png', clip: { x: 0, y: 0, width: 1280, height: 620 } });
    await p.click('#show-saved'); await p.waitForTimeout(200);
    console.log('       after "Show a saved copy":', await T(p, '#saved-text'), '|', await T(p, '#f-when'));
    await p.unroute('https://pune-aqi-api.onrender.com/**'); await serve(p, saved, { expose: false });
    await p.click('#go-live'); await p.waitForTimeout(400);
    console.log('       after "Try the live service": banner hidden', await p.$eval('#saved', e => e.hidden), '|', await T(p, '#asked'));
  }).then(e => e.filter(x => !/Failed to load resource/.test(x))));      // the three requests were stopped on purpose

  // 5. the real situation today: the service does not yet allow pages to read it
  errs.push(...await withPage(b, {}, async p => {
    await p.route('https://pune-aqi-api.onrender.com/**', r => r.fulfill({ status: 200, contentType: 'application/json', body: '{}' }));   // no allow header
    await p.goto(URL0); await p.waitForTimeout(600);
    console.log('NO-CORS:', await T(p, '#wait-1'));
  }).then(e => e.filter(x => !/CORS|Access-Control|Failed to load resource/.test(x))));

  // 6. odd data: a gap, a smaller model, dirty air, clean air, late station, stopped job, nothing on file
  const odd = JSON.parse(JSON.stringify(saved));
  odd.forecast.forecasts.splice(8, 3);                                   // three hours missing
  odd.forecast.forecasts[3].tier = 'day';
  odd.forecast.forecasts.slice(12).forEach((f, k) => { f.point = 150 + 12 * k; f.lower = f.point * 0.747; f.upper = f.point * 1.416; });
  odd.forecast.forecasts.slice(0, 3).forEach((f, k) => { f.point = 9 + k; f.lower = f.point * 0.747; f.upper = f.point * 1.416; });
  odd.health.status = 'upstream_lag';
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, odd); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('ODD    pulse:', await T(p, '#pulse'), '| hero:', await T(p, '#f-when'), '|', await T(p, '.about'), '|', await T(p, '#f-range'));
    await p.focus('#chart'); await p.keyboard.press('Home');
    console.log('       clean hour:', await T(p, '.about'), '|', await T(p, '#f-range'), '| haze', await p.$eval('#sky', e => e.style.getPropertyValue('--haze')));
    await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight');
    console.log('       day model :', await T(p, '#f-written'));
    await (await p.$('.forecast')).screenshot({ path: out + '/07_odd.png' });
    await p.keyboard.press('End');
    await (await p.$('.forecast')).screenshot({ path: out + '/08_odd_high.png' });
  }));
  const none = JSON.parse(JSON.stringify(saved)); none.forecast.forecasts = []; none.health.status = 'broken';
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, none); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('EMPTY  :', await T(p, '#waiting'), '| pulse:', await T(p, '#pulse'), '| record still shown:', await p.$eval('.record', e => getComputedStyle(e).display));
    await p.screenshot({ path: out + '/09_empty.png', clip: { x: 0, y: 0, width: 1280, height: 700 } });
  }));

  // 6b. one of the three answers does not arrive (28 Nov: Brave stopped /health on its first day)
  for (const [label, opts] of [
    ['a blocker stops /health (today\'s rule)', { block: ['/health'] }],
    ['a blocker stops /status              ', { block: ['/status'] }],
    ['the service has no /status yet (404) ', { gone: ['/status'] }],
    ['a blocker stops /stats               ', { block: ['/stats'] }],
    ['a blocker stops /forecast            ', { block: ['/forecast'] }],
  ]) {
    errs.push(...await withPage(b, {}, async p => {
      asked.length = 0;
      await serve(p, saved, opts); await p.goto(URL0); await p.waitForTimeout(500);
      const failed = await p.$eval('body', e => e.className === 'failed');
      console.log('PART   ' + label + ':', failed ? 'FAILURE SCREEN: ' + await T(p, '#wait-1')
        : 'forecast ' + await T(p, '.about') + ' | status line shown ' + await shown(p, '#pulse') + ' | record shown ' + await shown(p, '#rec-body') +
          ' | record note shown ' + await shown(p, '#rec-missing') + ' | ' + await T(p, '#asked'), '| asked:', asked.join(' '));
      if (label.includes('/stats')) await p.screenshot({ path: out + '/13_no_record.png', fullPage: true });
      if (label.includes('/status   ')) await p.screenshot({ path: out + '/14_no_status.png', fullPage: true });
    }).then(e => e.filter(x => !/Failed to load resource|ERR_BLOCKED_BY_CLIENT|404/.test(x))));
  }

  // 7. dark, and a phone
  errs.push(...await withPage(b, { colorScheme: 'dark' }, async p => {
    await serve(p, saved); await p.goto(URL0); await p.waitForTimeout(500);
    await p.screenshot({ path: out + '/10_dark_desktop.png', fullPage: true });
  }));
  errs.push(...await withPage(b, { viewport: { width: 390, height: 844 } }, async p => {
    await serve(p, saved); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('PHONE  sideways overflow px:', await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth));
    await p.screenshot({ path: out + '/11_phone.png', fullPage: true });
    await p.touchscreen?.tap(200, 600).catch(() => {});
  }));
  errs.push(...await withPage(b, { viewport: { width: 390, height: 844 }, colorScheme: 'dark' }, async p => {
    await p.goto(URL0 + '?saved'); await p.waitForTimeout(400);
    await p.screenshot({ path: out + '/12_phone_dark_saved.png', clip: { x: 0, y: 0, width: 390, height: 844 } });
  }));

  console.log('errors:', errs.length ? errs : 'none');
  await b.close();
})();
